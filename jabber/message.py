"""Incoming message routing (help, outbound email, password replies)."""

import asyncio
import logging
import re

from jabber.disco import GATEWAY_NS, REGISTER_NS
from jabber.gateway import gateway_address
from model import account as model
from model.account import (get_accounts, get_account_by_jid, is_valid_email,
                           TYPE_SMTP)
from jabber.dialog import ChatDialog, HELP_COMMANDS
from jabber.quick_response import quick_label

log = logging.getLogger("jmt.jabber.message")

PASSWORD_SUBJECT = "JMC: request for password"

_HEADER_RE = re.compile(
    r"^\s*(To|Cc|Bcc|Subject)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)


class MessageRouter:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang
        self.password_handler = PasswordHandler(component)
        self.help_handler = HelpHandler(component)
        self.dialog = ChatDialog(component)

    def handle(self, msg):
        try:
            self._route(msg)
        except Exception as e:
            log.exception("Error processing message: %s", e)

    # ------------------------------------------------------------------
    def _route(self, msg):
        body = msg["body"] or ""
        subject = msg["subject"] or ""
        to_jid = msg["to"]
        from_jid = msg["from"]
        bare_from = str(from_jid.bare)
        lang_class = self.component.get_lang_class_for(bare_from)
        markers = self.component.config.get_boolean(
            "component", "chat_markers", fallback=True)

        # Acknowledge delivery-receipt requests from the addressed JID.
        if markers and msg["request_receipt"] \
                and msg["type"] in ("normal", "chat") and body:
            self.component.send_receipt(
                from_jid, to_jid, msg["id"], msg["type"])

        # Password reply.
        if subject == PASSWORD_SUBJECT:
            self.password_handler.handle_password(msg, lang_class)
            return

        # Message to the service itself.
        if str(to_jid.bare) == str(self.component.boundjid.bare):
            if markers:
                self.component.send_chat_state(bare_from, "composing")
                try:
                    self.dialog.handle(msg, lang_class)
                finally:
                    self.component.send_chat_state(bare_from, "active")
            else:
                self.dialog.handle(msg, lang_class)
            return

        # Message to an account of the sender.
        account = get_account_by_jid(to_jid, bare_from)
        if account is not None:
            if account.type == TYPE_SMTP:
                self._send_email_from_account(msg, account, lang_class)
            else:
                    self._send_error(
                    msg, account, lang_class,
                    lang_class.mail_account_no_send)
            return

        # Message to an email address: user@domain@transport
        address = gateway_address(to_jid)
        if address is not None:
            self._send_email_to_address(msg, bare_from, lang_class, address)
            return

        self.help_handler.send_help(msg, lang_class)

    # ------------------------------------------------------------------
    # Outbound email
    # ------------------------------------------------------------------
    def _get_outgoing_account(self, bare_from):
        smtp_accounts = get_accounts(bare_from, account_type=TYPE_SMTP)
        if not smtp_accounts:
            return None
        for acc in smtp_accounts:
            if getattr(acc, "default_account", False):
                return acc
        return smtp_accounts[0]

    def _send_email_from_account(self, msg, account, lang_class):
        to_jid = msg["to"]
        from_jid = msg["from"]
        body = msg["body"] or ""
        subject, headers, clean_body = extract_headers(body)

        addr = to_jid.node if to_jid.node else ""
        if "@" not in addr:
            # SMTP account is the destination; plain body = message text
            to_list = [addr] if addr and addr.count("@") == 1 else None
            if to_list is None and not headers.get("to"):
                self._send_error(
                    msg, account, lang_class,
                    lang_class.email_config_error % "No recipient found")
                return
            addresses = to_list or headers["to"]
        else:
            addresses = [addr] + headers.get("to", [])

        asyncio.ensure_future(self._async_send(
            msg, account, addresses, subject, clean_body,
            from_override=headers.get("from"), lang_class=lang_class))

    def _send_email_to_address(self, msg, bare_from, lang_class, address=None):
        to_jid = msg["to"]
        account = self._get_outgoing_account(bare_from)
        if account is None:
            self.help_handler.send_no_account(msg, lang_class)
            return
        body = msg["body"] or ""
        subject, headers, clean_body = extract_headers(body)
        addresses = [address or to_jid.node]
        addresses += headers.get("to", [])
        asyncio.ensure_future(self._async_send(
            msg, account, addresses, subject, clean_body,
            from_override=headers.get("from"), lang_class=lang_class))

    async def _async_send(self, msg, account, addresses, subject, body,
                          from_override=None, lang_class=None):
        loop = asyncio.get_event_loop()
        markers = self.component.config.get_boolean(
            "component", "chat_markers", fallback=True)
        contact = str(msg["to"].bare)
        user = str(msg["from"].bare)
        if markers:
            self.component.send_chat_state(user, "composing",
                                           from_jid=contact)
        try:
            configured_from = getattr(account, "default_from", None)
            if not configured_from or configured_from == "nobody@localhost":
                configured_from = getattr(account, "login", "")
            from_addr = from_override or configured_from
            if not is_valid_email(from_addr):
                log.error(
                    "Rejecting email with invalid From address %r for %s",
                    from_addr, account.name)
                self._send_error(msg, account, lang_class,
                                 lang_class.invalid_sender)
                return
            unique = []
            for addr in addresses:
                if addr and addr not in unique:
                    unique.append(addr)
            if not unique:
                self._send_error(msg, account, lang_class,
                                 lang_class.email_config_error %
                                 "No valid recipient")
                return
            from mail.smtp import SMTPAccountDriver
            driver = SMTPAccountDriver(account)
            try:
                ok = await loop.run_in_executor(
                    None, driver.send_mail, from_addr, unique,
                    subject or "Jabber message", body or "")
            except Exception as e:
                log.error("SMTP send failure: %s", e)
                self._send_error(msg, account, lang_class,
                                 lang_class.send_mail_error %
                                 "SMTP server rejected the message")
                return
            if lang_class is not None:
                self.component.send_message(from_jid=contact, to_jid=user,
                                            body=lang_class.send_mail_ok)
        finally:
            if markers:
                self.component.send_chat_state(user, "active",
                                               from_jid=contact)

    # ------------------------------------------------------------------
    def _send_error(self, msg, account, lang_class, text):
        self.component.send_message(
            from_jid=str(msg["to"].bare) if msg else
            self.component.get_service_jid(),
            to_jid=str(msg["from"].bare), body=text)


def extract_headers(body):
    """Pull To:/Cc:/Bcc:/Subject: lines off the message body."""
    subject = None
    headers = {}
    found = {}
    clean_lines = []
    for line in body.splitlines():
        m = _HEADER_RE.match(line)
        if m and m.group(1).lower() in ("to", "cc", "bcc", "subject"):
            key = m.group(1).lower()
            value = m.group(2).strip()
            if key == "subject":
                found.setdefault("subject", value)
            else:
                found.setdefault("to", []).append(value)
            continue
        clean_lines.append(line)
    subject = found.get("subject")
    to_list = []
    for raw in found.get("to", []):
        for part in re.split(r"[;,]", raw):
            part = part.strip()
            if part and "@" in part:
                to_list.append(part)
    headers["to"] = to_list
    return subject, headers, "\n".join(clean_lines)


class PasswordHandler:

    def __init__(self, component):
        self.component = component

    def handle_password(self, msg, lang_class):
        to_jid = msg["to"]
        bare_from = str(msg["from"].bare)
        account = get_account_by_jid(to_jid, bare_from)
        if account is None:
            account = self._pending_password_account(bare_from, to_jid)
        if account is None:
            return
        password = msg["body"] or ""
        # Trim the password if the client just echoed the prompt.
        prompt_prefix = lang_class.ask_password % account.name + ":"
        if password.startswith(prompt_prefix):
            password = password[len(prompt_prefix):].strip()
        manager = self.component.account_manager
        manager.set_account_password(account, password)
        self.component.send_message(
            from_jid=self.component.get_service_jid(), to_jid=bare_from,
            body="Password for '%s' saved." % account.name)

    def _pending_password_account(self, bare_from, to_jid):
        """Find the account a password prompt reply belongs to.

        The prompt is sent from the transport's service JID, so a plain
        reply to it arrives addressed to the service rather than to a
        specific account JID.
        """
        to_bare = str(getattr(to_jid, "bare", to_jid))
        if to_bare != str(self.component.boundjid.bare):
            return None
        pending = [acc for acc in get_accounts(bare_from, enabled=True)
                   if acc.waiting_password_reply and not acc.password]
        if len(pending) == 1:
            return pending[0]
        return None


class HelpHandler:

    def __init__(self, component):
        self.component = component

    def send_help(self, msg, lang_class, header_out=None):
        to_jid = str(msg["from"].bare)
        service_jid = self.component.get_service_jid()
        body = "%s\n\n%s" % (lang_class.help_message_1,
                             lang_class.dialog_commands)
        notice = self.component.account_manager.missing_password_notice(
            to_jid, lang_class)
        if notice:
            body += "\n\n%s" % notice
        self.component.send_message(from_jid=service_jid, to_jid=to_jid,
                                    body=body,
                                    responses=[(command,
                                                quick_label(lang_class,
                                                            command, command))
                                               for command in HELP_COMMANDS])

    def send_no_account(self, msg, lang_class):
        self.component.send_message(
            from_jid=self.component.get_service_jid(),
            to_jid=str(msg["from"].bare),
            body=lang_class.no_account)
