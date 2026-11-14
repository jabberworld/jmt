"""Ad-hoc commands (XEP-0050) exposed by the transport on its service JID."""

import asyncio
import logging

from slixmpp.exceptions import XMPPError
from slixmpp.plugins.xep_0004.stanza import Form
from slixmpp.plugins.xep_0030 import DiscoItems
from slixmpp.stanza import Iq

from model import account as model
from model.account import (
    accounts_needing_session_password, get_accounts, TYPE_IMAP, TYPE_POP3,
    TYPE_SMTP, FieldError,
)
from lang import LANG_CLASSES

log = logging.getLogger("jmt.jabber.commands")


class CommandManager:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang
        self._command_defs = []

    # ------------------------------------------------------------------
    def setup(self):
        xep = self.component.plugin["xep_0050"]
        self._add(xep, "new-account", "cmd_new_account",
                  self._new_account, admin_only=False)
        self._add(xep, "manage-accounts", "cmd_manage_accounts",
                  self._manage_accounts, admin_only=False)
        self._add(xep, "remove-account", "cmd_remove_account",
                  self._remove_account, admin_only=False)
        self._add(xep, "check-mail", "cmd_check_mail",
                  self._force_check, admin_only=False)
        self._add(xep, "select-smtp", "cmd_select_smtp",
                  self._select_smtp, admin_only=False)
        self._add(xep, "get-last-error", "cmd_get_last_error",
                  self._get_last_error, admin_only=False)
        self._add(xep, "select-language", "cmd_select_language",
                  self._select_language, admin_only=False)
        self._add(xep, "set-session-password", "cmd_set_session_password",
                  self._set_session_password, admin_only=False)

        self._add(xep, "administration", "cmd_administration",
                  self._administration, admin_only=True)

    def _add(self, xep, node, name_attr, impl, admin_only):
        default_name = getattr(self._lang(), name_attr, node)
        if not any(item[0] == node for item in self._command_defs):
            self._command_defs.append((node, name_attr, admin_only))

        def wrapper(arg, session):
            if isinstance(arg, Iq):
                return impl(arg, session, None, admin_only)
            submitted = {}
            if isinstance(arg, Form):
                values = arg["values"]
                if isinstance(values, dict):
                    submitted = values
            return impl(None, session, submitted, admin_only)
        xep.add_command(jid=self.component.boundjid.full,
                         node=node, name=default_name, handler=wrapper)

    def command_items(self, ifrom):
        """Return the command list visible to a requester."""
        items = DiscoItems()
        is_admin = self.component.is_admin(str(ifrom.bare))
        lang_class = self.component.get_lang_class_for(str(ifrom.bare))
        for node, name_attr, admin_only in self._command_defs:
            if admin_only and not is_admin:
                continue
            name = getattr(lang_class, name_attr, node)
            items.add_item(self.component.boundjid, node=node, name=name)
        return items

    # ------------------------------------------------------------------
    def _lang(self, user_jid=None):
        return self.component.get_lang_class_for(user_jid)

    def _val(self, values, key, default=None):
        """Scalar value of a posted form field (values are lists in slixmpp)."""
        if values is None:
            return default
        v = values.get(key, default)
        if isinstance(v, list):
            return v[0] if v else default
        return v

    def _from(self, session, iq=None):
        """Bare JID of the command requester (any workflow step)."""
        if iq is not None:
            return str(iq["from"].bare)
        source = session.get("from") or session.get("jid")
        if source is not None:
            if hasattr(source, "bare"):
                return str(source.bare)
            from slixmpp import JID as _jid
            return str(_jid(source).bare)
        return ""

    def _check_admin(self, session, iq, admin_only):
        requester = self._from(session, iq)
        if admin_only and not self.component.is_admin(requester):
            raise XMPPError(condition="forbidden",
                            text=self._lang(requester).admin_only)

    def _complete(self, session, text, note_type="complete"):
        form = Form()
        form["type"] = "result"
        form.add_field(ftype="fixed", value=text)
        session["payload"] = form
        session["next"] = None
        session["has_next"] = False
        session["allow_complete"] = True
        session["notes"] = [(note_type, text)]
        session["form_answers"] = {}
        return session

    def _form_reply(self, session, form, next_handler=None):
        session["payload"] = form
        session["next"] = self._continuation(next_handler) \
            if next_handler is not None else None
        session["has_next"] = next_handler is not None
        session["allow_complete"] = next_handler is None
        session["allow_prev"] = False
        session["notes"] = None
        session["form_answers"] = {}
        return session

    def _continuation(self, handler):
        """Adapt an internal command handler to XEP-0050's next signature."""
        def continue_command(payload, session):
            values = {}
            if isinstance(payload, Form):
                submitted = payload["values"]
                if isinstance(submitted, dict):
                    values = submitted
            return handler(None, session, values)
        return continue_command

    def _form(self, title):
        form = Form()
        form["type"] = "form"
        form["title"] = title
        return form

    # ------------------------------------------------------------------
    # User commands
    # ------------------------------------------------------------------
    def _new_account(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if "account_type" not in session:
            if values is None:
                form = self._form(lang_class.cmd_new_account)
                form.add_field(
                    var="account_type", ftype="list-single",
                    label=lang_class.select_account_type, required=True,
                    options=[{"label": "POP3", "value": TYPE_POP3},
                             {"label": "IMAP", "value": TYPE_IMAP},
                             {"label": "SMTP", "value": TYPE_SMTP}])
                return self._form_reply(session, form, self._new_account)
            account_type = str(self._val(values, "account_type") or "")
            if account_type not in (TYPE_POP3, TYPE_IMAP, TYPE_SMTP):
                return self._complete(session, lang_class.command_error,
                                      "error")
            session["account_type"] = account_type
            form = self.component.account_manager.generate_registration_form(
                lang_class, account_type, user_jid)
            form["title"] = lang_class.cmd_new_account
            return self._form_reply(session, form, self._new_account)

        if values is None:
            return self._complete(session, lang_class.command_error, "error")
        account_type = session["account_type"]
        name = self._val(values, "name")
        if not name:
            return self._complete(session, lang_class.mandatory_field, "error")
        try:
            account = self.component.account_manager.apply_registration_values(
                account_type, name, user_jid, values, lang_class)
        except FieldError as error:
            return self._complete(session, str(error), "error")
        self._publish_account_contact(account, user_jid)
        session.pop("account_type", None)
        return self._complete(session, lang_class.account_created % name)

    def _manage_accounts(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        selected = session.get("manage_account")
        if selected is None:
            if values is None:
                return self._form_reply(
                    session, self._select_account_form(
                        lang_class, user_jid, title=lang_class.cmd_manage_accounts),
                    self._manage_accounts)
            selected = self._val(values, "account")
            account = model.get_account(user_jid, selected) if selected else None
            if account is None:
                return self._complete(session, lang_class.no_accounts, "warn")
            session["manage_account"] = account.name
            form = self.component.account_manager.generate_registration_form(
                lang_class, account.type, user_jid, existing=account)
            form["title"] = lang_class.cmd_manage_accounts
            return self._form_reply(session, form, self._manage_accounts)

        account = model.get_account(user_jid, selected)
        if account is None:
            session.pop("manage_account", None)
            return self._complete(session, lang_class.no_accounts, "warn")
        try:
            self.component.account_manager.apply_registration_values(
                account.type, account.name, user_jid, values, lang_class,
                existing=account)
        except FieldError as error:
            return self._complete(session, str(error), "error")
        session.pop("manage_account", None)
        return self._complete(session,
                              lang_class.account_updated % account.name)

    def _set_default_language(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            form = self._form(lang_class.cmd_set_default_language)
            form.add_field(var="language", ftype="list-single",
                           label=lang_class.language, required=True,
                           options=self._language_options(lang_class))
            return self._form_reply(session, form,
                                    self._set_default_language)
        language = self._val(values, "language") or ""
        if language.lower() in LANG_CLASSES:
            self.component.config.set("jabber", "language",
                                      language.lower())
            self.lang.default_lang = language.lower()
            return self._complete(
                session, lang_class.default_language_set
                % getattr(lang_class, "lang_%s" % language.lower(),
                          language.upper()))
        return self._complete(session, lang_class.command_error, "error")

    @staticmethod
    def _language_options(lang_class):
        return [{"label": getattr(lang_class, "lang_%s" % code,
                                  code.upper()),
                 "value": code} for code in LANG_CLASSES]

    def _select_language(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        current = None
        user = model.get_user(user_jid)
        if user is not None and user.language:
            current = user.language
        if current is None:
            current = self.component.config.get(
                "jabber", "language", fallback="en")
        if values is None:
            form = self._form(lang_class.cmd_select_language)
            form.add_field(var="language", ftype="list-single",
                           label=lang_class.language, required=True,
                           value=current,
                           options=self._language_options(lang_class))
            return self._form_reply(session, form, self._select_language)
        language = self._val(values, "language") or ""
        if language.lower() not in LANG_CLASSES:
            return self._complete(session, lang_class.command_error, "error")
        user = model.get_or_create_user(user_jid)
        user.set_language(language.lower())
        chosen_class = self.lang.get_lang_class(language.lower())
        return self._complete(
            session, chosen_class.language_set
            % getattr(chosen_class, "lang_%s" % language.lower(),
                      language.upper()))

    def _remove_account(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            return self._form_reply(
                session, self._select_account_form(lang_class, user_jid),
                self._remove_account)
        name = self._val(values, "account")
        acc = model.get_account(user_jid, name) if name else None
        if acc is None:
            return self._complete(session, lang_class.no_accounts, "warn")
        acc.destroy()
        return self._complete(session, lang_class.account_removed % name)

    def _force_check(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            return self._form_reply(
                session, self._select_account_form(
                    lang_class, user_jid, title=lang_class.cmd_check_mail,
                    mail_only=True),
                self._force_check)
        name = self._val(values, "account")
        acc = model.get_account(user_jid, name) if name else None
        if acc is None or acc.type not in (TYPE_IMAP, TYPE_POP3):
            return self._complete(session, lang_class.no_accounts, "warn")
        asyncio.ensure_future(
            self.component.feeder.check_account(acc, user_jid, manual=True))
        return self._complete(session, lang_class.command_completed)

    def _select_smtp(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        accounts = get_accounts(user_jid, account_type=TYPE_SMTP)
        if values is None:
            return self._form_reply(
                session, self._select_account_form(
                    lang_class, user_jid, title=lang_class.cmd_select_smtp,
                    accounts=accounts, mark_default=True),
                self._select_smtp)
        name = self._val(values, "account")
        selected = model.get_account(user_jid, name) if name else None
        if selected is None or selected.type != TYPE_SMTP:
            return self._complete(session, lang_class.no_accounts, "warn")
        for account in accounts:
            account.default_account = account.id == selected.id
            account.save()
        return self._complete(session, lang_class.command_completed)

    def _get_last_error(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            return self._form_reply(
                session, self._select_account_form(lang_class, user_jid),
                self._get_last_error)
        name = self._val(values, "account")
        acc = model.get_account(user_jid, name) if name else None
        if acc is None:
            return self._complete(session, lang_class.no_accounts, "warn")
        text = acc.error or ""
        if not text:
            return self._complete(
                session, "%s: %s" % (lang_class.last_error,
                                     lang_class.last_error_none))
        return self._complete(session,
                              "%s: %s" % (lang_class.last_error, text))

    def _set_session_password(self, iq, session, values, admin_only=False):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if session.get("pass_account") is None:
            if values is None:
                accounts = accounts_needing_session_password(user_jid)
                if not accounts:
                    return self._complete(
                        session, lang_class.no_session_password_none, "warn")
                form = self._form(lang_class.cmd_set_session_password)
                form.add_field(
                    var="account", ftype="list-single",
                    label=lang_class.select_account, required=True,
                    options=[{"label": acc.get_label(), "value": acc.name}
                             for acc in accounts])
                return self._form_reply(session, form,
                                        self._set_session_password)
            name = self._val(values, "account")
            acc = model.get_account(user_jid, name) if name else None
            if acc is None:
                return self._complete(session, lang_class.no_accounts, "warn")
            session["pass_account"] = acc.name
            form = self._form(lang_class.cmd_set_session_password)
            form.add_field(var="password", ftype="text-private",
                           label=lang_class.field_password,
                           required=True)
            return self._form_reply(session, form,
                                    self._set_session_password)
        name = session.pop("pass_account")
        acc = model.get_account(user_jid, name)
        if acc is None:
            return self._complete(session, lang_class.no_accounts, "warn")
        password = self._val(values, "password") or ""
        if not password:
            return self._complete(session, lang_class.dialog_invalid,
                                  "error")
        self.component.account_manager.set_account_password(acc, password)
        if acc.store_password:
            return self._complete(
                session, lang_class.password_saved_server % acc.name)
        return self._complete(
            session, lang_class.password_saved_session % acc.name)

    # ------------------------------------------------------------------
    # Admin commands
    # ------------------------------------------------------------------
    def _administration(self, iq, session, values, admin_only=True):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            form = self._form(lang_class.cmd_administration)
            form.add_field(
                var="admin_action", ftype="list-single",
                label=lang_class.select_action, required=True,
                options=[
                    {"label": lang_class.cmd_set_default_language,
                     "value": "set-language"},
                    {"label": lang_class.cmd_restart,
                     "value": "restart"},
                    {"label": lang_class.cmd_shutdown,
                     "value": "shutdown"},
                    {"label": lang_class.cmd_set_welcome,
                     "value": "set-welcome"},
                    {"label": lang_class.cmd_announce,
                     "value": "announce"},
                ])
            return self._form_reply(session, form, self._administration)

        actions = {
            "set-language": self._set_default_language,
            "restart": self._restart,
            "shutdown": self._shutdown,
            "set-welcome": self._set_welcome,
            "announce": self._announce,
        }
        action = str(self._val(values, "admin_action") or "")
        handler = actions.get(action)
        if handler is None:
            return self._complete(session, lang_class.command_error, "error")
        session["admin_action"] = action
        return handler(None, session, None, True)

    def _restart(self, iq, session, values, admin_only=True):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            return self._form_reply(
                session, self._yes_no_form(lang_class, lang_class.restart_confirm),
                self._restart)
        if str(self._val(values, "choice")) == "1":
            asyncio.ensure_future(self._do_restart())
            return self._complete(session, lang_class.restarting)
        return self._complete(session, lang_class.command_canceled)

    async def _do_restart(self):
        await asyncio.sleep(1)
        self.component.shutdown(restart=True)

    def _shutdown(self, iq, session, values, admin_only=True):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            return self._form_reply(
                session, self._yes_no_form(lang_class, lang_class.shutdown_confirm),
                self._shutdown)
        if str(self._val(values, "choice")) == "1":
            asyncio.ensure_future(self._do_shutdown())
            return self._complete(session, lang_class.shutting_down)
        return self._complete(session, lang_class.command_canceled)

    async def _do_shutdown(self):
        await asyncio.sleep(1)
        self.component.shutdown(restart=False)

    def _set_welcome(self, iq, session, values, admin_only=True):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            form = self._form(lang_class.cmd_set_welcome)
            form.add_field(var="welcome", ftype="text-multi",
                           label=lang_class.welcome_message, required=False,
                           value=self.component.get_welcome() or "")
            return self._form_reply(session, form, self._set_welcome)
        self.component.set_welcome(str(self._val(values, "welcome") or ""))
        return self._complete(session, lang_class.welcome_set)

    def _announce(self, iq, session, values, admin_only=True):
        self._check_admin(session, iq, admin_only)
        user_jid = self._from(session, iq)
        lang_class = self._lang(user_jid)
        if values is None:
            form = self._form(lang_class.cmd_announce)
            form.add_field(var="announcement", ftype="text-multi",
                           label=lang_class.message_announce, required=True)
            return self._form_reply(session, form, self._announce)
        text = str(self._val(values, "announcement") or "")
        if not text:
            return self._complete(session, lang_class.command_error, "error")
        count = 0
        for user in model.get_all_users():
            if not get_accounts(user.jid):
                continue
            self.component.send_message(
                from_jid=self.component.get_service_jid(), to_jid=user.jid,
                body=lang_class.announce_message % text)
            count += 1
        return self._complete(session, lang_class.announced % count)

    # ------------------------------------------------------------------
    def _publish_account_contact(self, account, user_jid):
        """Announce a new account through the service JID.

        The service contact is shared by all account types.  Mail account
        notifications may use virtual contacts, but the transport itself
        must still be present in the user's roster.
        """
        for stanza in self.component.account_manager.service_contact_stanzas(
                user_jid):
            stanza.send()

    def _select_account_form(self, lang_class, user_jid, title=None,
                             accounts=None, mail_only=False,
                             mark_default=False):
        form = self._form(title or lang_class.select_account)
        accounts = get_accounts(user_jid) if accounts is None else accounts
        if mail_only:
            accounts = [acc for acc in accounts
                        if acc.type in (TYPE_IMAP, TYPE_POP3)]
        options = [
            {"label": model.with_smtp_marker(acc, accounts)
             if mark_default else acc.get_label(),
             "value": acc.name} for acc in accounts]
        if not options:
            options = [{"label": lang_class.no_accounts, "value": ""}]
        form.add_field(var="account", ftype="list-single",
                       label=lang_class.select_account, required=True,
                       options=options)
        return form

    def _yes_no_form(self, lang_class, title):
        form = self._form(title)
        form.add_field(var="choice", ftype="list-single",
                       label=lang_class.confirm, required=True,
                       options=[{"label": lang_class.yes, "value": "1"},
                                {"label": lang_class.no, "value": "0"}])
        return form
