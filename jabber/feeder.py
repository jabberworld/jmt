"""Periodic mailbox checking and message generation."""

import asyncio
import logging
import time
from email import policy
from email.parser import BytesParser

from model import account as model
from model.account import (
    TYPE_IMAP, TYPE_POP3, TYPE_SMTP, DO_NOTHING, DIGEST, RETRIEVE,
)
from jabber.gateway import gateway_contact_jid
from mail.imap import IMAPAccountDriver
from mail.pop3 import POP3AccountDriver

log = logging.getLogger("jmt.jabber.feeder")

MAX_RETRIEVE_BODY = 15000


class Feeder:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang
        self.presence_router = component.presence_router
        self.task = None
        self.idle_supervisor_task = None
        self.idle_tasks = {}
        self.idle_drivers = {}
        self.idle_unsupported = set()
        self.idle_status_logged = set()
        self._checking = set()
        self._scheduled_checks = set()

    # ------------------------------------------------------------------
    def start(self):
        self._reconcile_idle_tasks()
        if self.task is None:
            self.task = asyncio.ensure_future(self._run())
        if self.idle_supervisor_task is None:
            self.idle_supervisor_task = asyncio.ensure_future(
                self._idle_supervisor())

    def stop(self):
        """Stop periodic and IMAP IDLE tasks before disconnecting XMPP."""
        if self.task is not None:
            self.task.cancel()
            self.task = None
        if self.idle_supervisor_task is not None:
            self.idle_supervisor_task.cancel()
            self.idle_supervisor_task = None
        for task in self.idle_tasks.values():
            task.cancel()
        self.idle_tasks.clear()
        for driver in self.idle_drivers.values():
            driver.abort()
        self.idle_drivers.clear()
        self._scheduled_checks.clear()

    async def _run(self):
        try:
            await self.tick(force=True)
        except asyncio.CancelledError:
            return
        except Exception as e:
            log.exception("Initial feeder tick failed: %s", e)
        while True:
            try:
                await asyncio.sleep(self.component.time_unit)
                await self.tick()
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.exception("Feeder tick failed: %s", e)

    async def tick(self, force=False):
        now = time.time()
        for user in model.get_all_users():
            user_jid = user.jid
            for acc in model.get_accounts(user_jid, enabled=True):
                if acc.type not in (TYPE_IMAP, TYPE_POP3):
                    continue
                if not acc.password:
                    log.debug("Skipping mailbox %s: no password set",
                              acc.get_label())
                    continue
                action = acc.get_action()
                if action == DO_NOTHING:
                    log.debug("Skipping mailbox %s: action is Do nothing",
                              acc.get_label())
                    continue
                interval = int(getattr(acc, "interval", 5) or 5)
                lastcheck = int(getattr(acc, "lastcheck", 0) or 0)
                if not force and now - lastcheck < interval * 60:
                    continue
                if self._schedule_check(acc, user_jid):
                    log.debug(
                        "Scheduling mailbox check %s for %s "
                        "(type=%s, host=%s, port=%s, action=%s)",
                        acc.get_label(), user_jid, acc.type, acc.host,
                        acc.port, action)

    def _schedule_check(self, account, user_jid):
        """Schedule one check per account, including pending tasks."""
        if account.id in self._checking or account.id in self._scheduled_checks:
            return False
        self._scheduled_checks.add(account.id)

        async def run_check():
            try:
                await self.check_account(account, user_jid)
            finally:
                self._scheduled_checks.discard(account.id)

        asyncio.ensure_future(run_check())
        return True

    async def _idle_supervisor(self):
        """Keep one IDLE watcher per eligible IMAP account."""
        while True:
            try:
                self._reconcile_idle_tasks()
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                for task in self.idle_tasks.values():
                    task.cancel()
                self.idle_tasks.clear()
                break
            except Exception as e:
                log.exception("IMAP IDLE supervisor failed: %s", e)

    def refresh_idle_watchers(self):
        """Reconcile IDLE tasks after presence or account state changes."""
        self._reconcile_idle_tasks()

    def _reconcile_idle_tasks(self):
        if not self._idle_enabled():
            for task in self.idle_tasks.values():
                task.cancel()
            self.idle_tasks.clear()
            self.idle_unsupported.clear()
            return

        targets = {}
        for user in model.get_all_users():
            for account in model.get_accounts(user.jid, enabled=True):
                if account.type != TYPE_IMAP or not account.password:
                    continue
                if account.live_email_only and not \
                        self.presence_router.is_online(user.jid):
                    continue
                targets[account.id] = (account, user.jid)

        for account_id, task in list(self.idle_tasks.items()):
            if account_id not in targets:
                task.cancel()
                del self.idle_tasks[account_id]
                self.idle_unsupported.discard(account_id)

        for account_id, (account, user_jid) in targets.items():
            if account_id in self.idle_unsupported:
                continue
            task = self.idle_tasks.get(account_id)
            if task is None or task.done():
                self.idle_tasks[account_id] = asyncio.ensure_future(
                    self._watch_idle(account, user_jid))

    def _idle_enabled(self):
        config = self.component.config
        try:
            return config.get_boolean("imap", "imap_idle", fallback=True)
        except (AttributeError, ValueError):
            value = config.get("imap", "imap_idle", fallback="1")
            return str(value).lower() in ("1", "true", "yes", "on")

    async def _watch_idle(self, account, user_jid):
        backoff = 1
        while True:
            current = model.get_account_by_id(account.id)
            if current is None or not current.enabled or not current.password:
                return
            if current.live_email_only and not \
                    self.presence_router.is_online(user_jid):
                return

            driver = IMAPAccountDriver(current)
            self.idle_drivers[current.id] = driver
            try:
                log.debug("[IDLE WAIT] account=%s mailbox=%s",
                          current.get_label(), current.mailbox or "INBOX")
                result = await asyncio.get_event_loop().run_in_executor(
                    None, driver.idle_wait, 1740,
                    lambda supported: self._log_idle_status(
                        current, supported))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("IMAP IDLE for %s failed: %s",
                            current.get_label(), e)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 300)
                continue
            finally:
                self.idle_drivers.pop(current.id, None)

            backoff = 1
            if result == "unsupported":
                self.idle_unsupported.add(current.id)
                return
            if result == "mail":
                log.debug("[IDLE EVENT] account=%s mailbox=%s",
                          current.get_label(), current.mailbox or "INBOX")
                await self.check_account(current, user_jid)
                await asyncio.sleep(1)
            else:
                # A timeout is only a heartbeat; reconnect the IDLE session.
                await asyncio.sleep(0)

    def _log_idle_status(self, account, supported):
        if account.id in self.idle_status_logged:
            return
        status = "supported" if supported else "not supported; using timer"
        log.info("IMAP account '%s' (%s:%s/%s): IDLE %s",
                 account.name, account.host, account.port,
                 account.mailbox or "INBOX", status)
        self.idle_status_logged.add(account.id)

    def check_user_now(self, user_jid):
        """Schedule an immediate check after the user becomes online."""
        for account in model.get_accounts(user_jid, enabled=True):
            if account.type not in (TYPE_IMAP, TYPE_POP3):
                continue
            if not account.password:
                continue
            if account.get_action() == DO_NOTHING:
                continue
            if self._schedule_check(account, user_jid):
                log.debug("Scheduling immediate mailbox check %s for %s",
                          account.get_label(), user_jid)

    # ------------------------------------------------------------------
    async def check_account(self, account, user_jid, manual=False):
        if account.type not in (TYPE_IMAP, TYPE_POP3):
            return
        if not account.enabled and not manual:
            log.debug("Skipping disabled mailbox %s", account.get_label())
            return
        if account.id in self._checking:
            return
        lang_class = self.component.get_lang_class_for(user_jid)
        action = account.get_action()
        log.debug("[MAIL CHECK START] mailbox=%s type=%s host=%s port=%s",
                  account.get_label(), account.type, account.host,
                  account.port)

        # No usable password: skip the check and tell the user once.
        if not account.password:
            self.component.account_manager.notify_missing_passwords(
                user_jid, lang_class)
            return

        self._checking.add(account.id)
        try:
            try:
                entries = await asyncio.get_event_loop().run_in_executor(
                    None, _check_account_sync, account, action, manual)
            except Exception as e:
                log.warning("Mailbox check for %s failed: %s",
                            account.get_label(), e)
                acc = model.get_account_by_id(account.id)
                if acc is not None:
                    if acc.error != str(e):
                        # Only report a new error; repeated failures are not
                        # spammed to the user again (one-shot semantics).
                        self._notify_error(account, user_jid, lang_class,
                                           str(e))
                    acc.error = str(e)
                    acc.save()
                return
            log.debug("Mailbox %s: found %d new message(s)",
                      account.get_label(), len(entries))

            acc = model.get_account_by_id(account.id)
            if acc is None:
                return
            acc.lastcheck = int(time.time())
            acc.first_check = 0
            acc.error = None
            if account.type == TYPE_POP3 and entries:
                acc.nb_mail = len(entries)
                acc.lastmail = max(int(entry["id_num"]) for entry in entries)
            acc.save()

            if entries:
                log.debug("[MAIL NOTIFY START] mailbox=%s entries=%d "
                          "processing=%s",
                          account.get_label(), len(entries),
                          acc.mail_processing)
                self._notify_new_mail(account, user_jid, lang_class, entries)
                if account.type == TYPE_POP3:
                    model.add_pop3_seen_uidls(
                        acc.id, [entry.get("uidl") for entry in entries])
                log.debug("[MAIL NOTIFY DONE] mailbox=%s entries=%d",
                          account.get_label(), len(entries))
        finally:
            self._checking.discard(account.id)

    # ------------------------------------------------------------------
    def _notify_error(self, account, user_jid, lang_class, text):
        self.component.send_message(
            from_jid=self.component.get_service_jid(), to_jid=user_jid,
            body=lang_class.error_message % text)

    def _notify_new_mail(self, account, user_jid, lang_class, entries):
        # A mailbox check may have started before the user changed the
        # processing mode.  Use the current database value for notification
        # routing while preserving the account's legacy contacts.
        current = model.get_account_by_id(account.id)
        if current is None:
            return
        account = current
        log.debug("Mailbox %s: processing=%s", account.get_label(),
                  account.mail_processing)
        if account.type in (TYPE_IMAP, TYPE_POP3) and \
                account.mail_processing == "per_email":
            for entry in entries:
                sender = entry.get("sender", "")
                if "@" not in sender:
                    self.component.send_message(
                        from_jid=self.component.get_service_jid(),
                        to_jid=user_jid,
                        subject=lang_class.new_email_subject % sender,
                        body=_format_one(entry))
                    continue
                contact_jid = gateway_contact_jid(
                    sender, self.component.boundjid.bare,
                    resource=None)
                if model.get_legacy_jid(account.id, sender) is None:
                    model.add_legacy_jid(account.id, sender, contact_jid)
                    self.component.send_presence(
                        contact_jid, user_jid, ptype="subscribe")
                self.component.send_presence(
                    contact_jid, user_jid, ptype="available")
                self.component.send_message(
                    from_jid=contact_jid, to_jid=user_jid,
                    subject=lang_class.new_email_subject % sender,
                    body=_format_one(entry),
                    addresses=[contact_jid])
            return

        if len(entries) == 1:
            entry = entries[0]
            subject = lang_class.new_email_subject % (
                entry.get("sender", "unknown"))
            addresses = self._replyto_addresses(entry.get("sender", ""))
            body = _format_one(entry)
        else:
            addresses = None
            subject = lang_class.new_email_summary_subject
            lines = [lang_class.new_email_count % len(entries)]
            lines.append("")
            for entry in entries:
                lines.extend(_format_one(entry).splitlines())
                lines.append("--")
            body = "\n".join(lines)
        self.component.send_message(
            from_jid=self.component.get_service_jid(), to_jid=user_jid,
            subject=subject, body=body, addresses=addresses)

    def _replyto_addresses(self, sender):
        """XEP-0033 reply-to addresses for a single-email notification."""
        if "@" not in sender:
            return None
        return [gateway_contact_jid(
            sender, self.component.boundjid.bare, resource=None)]


# ---------------------------------------------------------------------------
# Blocking helpers (run in the executor)
# ---------------------------------------------------------------------------
def _check_account_sync(account, action, allow_disabled=False):
    """Return a list of new-mail entries for ``account``."""
    if account.type not in (TYPE_IMAP, TYPE_POP3) or \
            (not account.enabled and not allow_disabled):
        return []
    driver = IMAPAccountDriver(account) if account.type == TYPE_IMAP \
        else POP3AccountDriver(account)
    driver.connect()
    entries = []
    try:
        is_first = bool(getattr(account, "first_check", 1))
        live_only = bool(getattr(account, "live_email_only", False))

        if is_first and live_only:
            if account.type == TYPE_POP3:
                initial = driver.get_new_mail_list()
                model.add_pop3_seen_uidls(
                    account.id, [mail.get("uidl") for mail in initial])
            else:
                driver.mark_all_as_read()
            return []

        mails = driver.get_new_mail_list()
        if account.type == TYPE_POP3:
            lastmail = int(getattr(account, "lastmail", 0) or 0)
            seen_uidls = model.get_pop3_seen_uidls(account.id)
            if not seen_uidls and lastmail:
                old_uidls = [
                    mail.get("uidl") for mail in mails
                    if mail.get("uidl") and
                    int(mail["id"]) <= lastmail
                ]
                model.add_pop3_seen_uidls(account.id, old_uidls)
                seen_uidls.update(old_uidls)
            if any(mail.get("uidl") for mail in mails):
                mails = [
                    mail for mail in mails
                    if (mail.get("uidl") and mail["uidl"] not in seen_uidls)
                    or (not mail.get("uidl") and
                        int(mail["id"]) > lastmail)
                ]
            else:
                # Fallback for POP3 servers which do not implement UIDL.
                mails = [m for m in mails if int(m["id"]) > lastmail]
        mails = mails[:20]

        for mail in mails:
            summary_raw = driver.get_mail_summary(mail["id"])
            entry = _parse_mail(summary_raw)
            entry["id"] = mail["id"]
            entry["uidl"] = mail.get("uidl")
            try:
                entry["id_num"] = int(mail["id"])
            except ValueError:
                entry["id_num"] = 0
            if action == RETRIEVE or (account.type == TYPE_IMAP and
                                      action != DIGEST):
                try:
                    full_raw = driver.get_mail(mail["id"])
                    entry["body"] = _parse_body(full_raw)
                except Exception as e:
                    log.warning("Cannot retrieve mail %s: %s", mail["id"], e)
                    entry["body"] = ""
            else:
                entry["body"] = ""
            if not live_only:
                driver.mark_as_read(mail["id"])
            entries.append(entry)
    finally:
        driver.disconnect()
    return entries


def _parse_mail(raw_bytes):
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    except Exception:
        msg = None
    result = {
        "sender": _header(msg, "from"),
        "subject": _header(msg, "subject"),
        "date": _header(msg, "date"),
    }
    if result["sender"]:
        m = result["sender"].rsplit("<", 1)
        result["sender"] = m[-1].rstrip(">") if len(m) > 1 else result["sender"]
    return result


def _parse_body(raw_bytes):
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    except Exception:
        return ""
    parts = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.is_multipart():
                try:
                    parts.append(part.get_content())
                except Exception:
                    pass
    else:
        try:
            parts.append(msg.get_content())
        except Exception:
            pass
    text = "\n".join(parts)
    if len(text) > MAX_RETRIEVE_BODY:
        text = text[:MAX_RETRIEVE_BODY] + "\n..."
    return text.strip()


def _header(msg, name):
    if msg is None:
        return ""
    value = msg.get(name, "").strip()
    return " ".join(value.split()) if value else ""


def _format_one(entry):
    lines = []
    if entry.get("subject"):
        lines.append(entry["subject"])
    for key, label in (("sender", "From"), ("date", "Date")):
        if entry.get(key):
            lines.append("%s: %s" % (label, entry[key]))
    if entry.get("body"):
        lines.append("")
        lines.append(entry["body"])
    return "\n".join(lines) or "(empty)"
