"""Account manager: registration forms, account CRUD, error handling."""

import logging

import crypto
from slixmpp.plugins.xep_0004.stanza import Form

from model import account as model
from model.account import (
    Account, FieldError,
    TYPE_IMAP, TYPE_POP3, TYPE_SMTP,
    DO_NOTHING, DIGEST, RETRIEVE,
    get_account, get_accounts, get_register_fields,
    validate_account_name,
)

log = logging.getLogger("jmt.jabber.account_manager")

ACCOUNT_TYPES = (TYPE_IMAP, TYPE_POP3, TYPE_SMTP)

TYPE_BY_NODE = {"IMAP": TYPE_IMAP, "POP3": TYPE_POP3, "SMTP": TYPE_SMTP}


class MailAccountManager:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang

    def _val(self, values, key, default=None):
        if values is None:
            return default
        v = values.get(key, default)
        if isinstance(v, list):
            return v[0] if v else default
        return v

    def _make_message(self, from_jid, to_jid, body, mtype="chat",
                      subject=None):
        message = self.component.Message(sfrom=str(from_jid), sto=str(to_jid),
                                         stype=mtype)
        if subject:
            message["subject"] = subject
        if body:
            message["body"] = body
        return message

    def _make_presence(self, from_jid, to_jid, ptype="available"):
        return self.component.Presence(sfrom=str(from_jid), sto=str(to_jid),
                                       stype=ptype)

    def service_contact_stanzas(self, user_jid):
        """Return the subscription exchange for the transport contact.

        subscribe / subscribed are sent from the bare JID so the roster
        entry is a single bare contact.  The available-presence is sent
        from the full JID (with the contact resource) so that clients
        can address ad-hoc commands to it.
        """
        bare = str(self.component.boundjid.bare)
        return [
            self._make_presence(bare, user_jid, ptype="subscribe"),
            self._make_presence(bare, user_jid, ptype="subscribed"),
            self._make_presence(self.component.get_service_jid(), user_jid),
        ]

    # ------------------------------------------------------------------
    # Account-type helpers
    # ------------------------------------------------------------------
    def get_account_type(self, stanza):
        """Return the account type from the to-resource or to-node.

        Supports both a bare type node (``service/IMAP``) and a
        multi-segment one (``service/IMAP/myaccount``).
        """
        to_jid = stanza["to"]
        resource = to_jid.resource
        if resource is not None:
            first = resource.split("/", 1)[0].upper()
            account_type = TYPE_BY_NODE.get(first)
            if account_type is not None:
                return account_type
        node = to_jid.node
        if node is not None and node.upper() in TYPE_BY_NODE:
            return TYPE_BY_NODE[node.upper()]
        return None

    def get_account_type_name(self, account_type):
        return Account.TYPE_NAME.get(account_type, account_type)

    def get_existing_account_types(self, bare_from_jid):
        types = []
        for acc in get_accounts(bare_from_jid):
            if acc.type in ACCOUNT_TYPES and acc.type not in types:
                types.append(acc.type)
        return types

    def get_registration_account(self, bare_from_jid, name):
        return get_account(bare_from_jid, name)

    # ------------------------------------------------------------------
    # Registration form
    # ------------------------------------------------------------------
    def _register_defaults(self, account_type):
        cfg = self.component.config
        defaults = {}
        keys = ("login", "password", "host", "port", "ssl",
                "store_password", "interval", "mailbox")
        if account_type in (TYPE_IMAP, TYPE_POP3):
            keys += ("mail_processing",)
        if account_type == TYPE_SMTP:
            keys += ("encryption", "default_from")
        for key in keys:
            config_key = "from" if key == "default_from" else key
            opt = "%s_default_%s" % (account_type, config_key)
            if cfg.has_option("smtp", opt):
                value = cfg.get("smtp", opt)
            elif cfg.has_option(account_type, opt):
                value = cfg.get(account_type, opt)
            else:
                continue
            if key in ("ssl", "store_password"):
                value = str(value).lower() in ("true", "1", "on", "yes", "y")
            defaults[key] = value
        return defaults

    def _smtp_encryption(self, existing, defaults):
        """Return the form value for the SMTP encryption selector."""
        if existing is not None:
            if existing.ssl:
                return "tls"
            if existing.tls:
                return "starttls"
            return "off"

        def as_bool(value, default=False):
            if value is None:
                return default
            return str(value).lower() in ("true", "1", "on", "yes", "y")

        encryption = str(defaults.get("encryption", "starttls")).lower()
        if encryption in ("off", "tls", "starttls"):
            return encryption
        if as_bool(defaults.get("ssl")):
            return "tls"
        if as_bool(defaults.get("tls"), default=True):
            return "starttls"
        return "off"

    def generate_registration_form(self, lang_class, account_type,
                                   bare_from_jid, existing=None):
        form = Form()
        form["type"] = "form"
        form["title"] = lang_class.register_title

        # Name / type fields.
        if existing is None:
            form.add_field(var="type", ftype="hidden",
                           label="", value=account_type)
        else:
            form.add_field(var="name", ftype="hidden",
                           label="", value=existing.name)

        labels = {
            "enabled": lang_class.enabled,
            "login": lang_class.field_login,
            "password": lang_class.field_password,
            "host": lang_class.field_host,
            "port": lang_class.field_port,
            "ssl": lang_class.field_ssl,
            "tls": lang_class.field_tls,
            "encryption": lang_class.field_encryption,
            "store_password": lang_class.field_store_password,
            "live_email_only": lang_class.field_live_email_only,
            "interval": lang_class.field_interval,
            "mailbox": lang_class.field_mailbox,
            "default_from": lang_class.field_default_from,
            "default_account": lang_class.field_default_account,
            "mail_processing": lang_class.field_mail_processing,
            "chat_action": lang_class.field_chat_action,
            "online_action": lang_class.field_online_action,
            "away_action": lang_class.field_away_action,
            "xa_action": lang_class.field_xa_action,
            "dnd_action": lang_class.field_dnd_action,
            "offline_action": lang_class.field_offline_action,
        }
        if account_type in (TYPE_IMAP, TYPE_POP3):
            enabled = existing.enabled if existing is not None else True
            form.add_field(var="enabled", ftype="boolean",
                           label=labels["enabled"], required=False,
                           value=formatted(enabled))
        if existing is None:
            form.add_field(var="name", ftype="text-single",
                           label=getattr(lang_class, "account_name",
                                         "Account name"),
                           required=True, value="")
        action_options = [
            {"label": lang_class.action_0, "value": str(DO_NOTHING)},
            {"label": lang_class.action_1, "value": str(DIGEST)},
            {"label": lang_class.action_2, "value": str(RETRIEVE)},
        ]

        defaults = self._register_defaults(account_type)
        fields = get_register_fields(account_type, defaults)
        if account_type in (TYPE_IMAP, TYPE_POP3):
            fields.sort(key=lambda item: item[0] != "enabled")
        actions_header_added = False
        for (field, field_type, field_options, post_func, default_func) in fields:
            if field == "enabled":
                continue
            if account_type == TYPE_SMTP and field == "tls":
                encryption_options = [
                    {"label": lang_class.encryption_none, "value": "off"},
                    {"label": lang_class.encryption_ssl_tls,
                     "value": "tls"},
                    {"label": lang_class.encryption_starttls,
                     "value": "starttls"},
                ]
                form.add_field(
                    var="encryption", ftype="list-single",
                    label=labels["encryption"], required=False,
                    options=encryption_options,
                    value=self._smtp_encryption(existing, defaults))
                continue
            if account_type == TYPE_SMTP and field == "ssl":
                continue

            label = labels.get(field, getattr(lang_class, "account_name",
                                              field))
            if field == "mail_processing":
                processing_options = [
                    {"label": lang_class.mail_processing_all,
                     "value": "all"},
                    {"label": lang_class.mail_processing_per_email,
                     "value": "per_email"},
                ]
                value = existing.mail_processing if existing is not None \
                    else default_func(bare_from_jid)
                form.add_field(var=field, ftype="list-single",
                               label=label, required=False,
                               options=processing_options,
                               value=value)
                continue
            if field.endswith("_action"):
                if not actions_header_added:
                    form.add_field(ftype="fixed",
                                   value=lang_class.presence_actions_title)
                    actions_header_added = True
                required = False
                if existing is not None:
                    value = getattr(existing, field, None)
                    if value is None:
                        value = default_func(bare_from_jid)
                    value = str(value)
                else:
                    value = str(default_func(bare_from_jid))
                form.add_field(var=field, ftype="list-single",
                               label=label, required=False,
                               options=action_options, value=value)
                continue

            required = field in ("login", "host") and existing is None
            desc = None
            if existing is not None:
                value = getattr(existing, field, None)
                if value is None:
                    value = default_func(bare_from_jid)
                if field == "password":
                    value = None
                    desc = getattr(lang_class, "password_hint",
                                   "Leave empty to keep the current password")
            else:
                value = None if field == "password" \
                    else default_func(bare_from_jid)
            form.add_field(var=field, ftype=field_type,
                           label=label, required=required,
                           value=formatted(value), desc=desc)

        return form

    def apply_registration_values(self, account_type, name, bare_from,
                                  values, lang_class, existing=None):
        """Apply registration or ad-hoc account form values."""
        values = dict(values or {})
        if account_type == TYPE_SMTP and "encryption" in values:
            encryption = self._val(values, "encryption")
            if encryption not in ("off", "tls", "starttls"):
                raise FieldError("encryption", lang_class=lang_class,
                                 message=getattr(lang_class, "error"))
            values["ssl"] = ["1" if encryption == "tls" else "0"]
            values["tls"] = ["1" if encryption == "starttls" else "0"]
        return model.apply_form_to_account(
            account_type, name, bare_from, values,
            lang_class=lang_class,
            defaults=self._register_defaults(account_type),
            account=existing)

    # ------------------------------------------------------------------
    # Account CRUD
    # ------------------------------------------------------------------
    def handle_set_register(self, iq, lang_class, values):
        """Apply a submitted registration form.

        Returns a list of stanzas to send.  Raises ``FieldError`` when a
        field is invalid.
        """
        to_jid = iq["to"]
        node = to_jid.node
        resource = to_jid.resource
        bare_from = str(iq["from"].bare)

        def single(name):
            val = self._val(values, name)
            if isinstance(val, (list, tuple)):
                return val[0] if val else None
            return val

        existing = None
        account_type = None

        # Existing account addressed as service/TYPE/name.
        if resource is not None and "/" in resource:
            rtype, _, rname = resource.partition("/")
            if rname and rtype.upper() in TYPE_BY_NODE:
                existing = get_account(bare_from, rname)
                if existing is not None:
                    account_type = existing.type

        if node is not None and node.upper() in TYPE_BY_NODE:
            account_type = TYPE_BY_NODE[node.upper()]
        elif node is not None and node.upper().startswith("IMAP/"):
            account_type = TYPE_IMAP
        elif node is not None and existing is None:
            existing = get_account(bare_from, node)
            if existing is not None:
                account_type = existing.type

        if account_type is None:
            account_type = self.get_account_type(iq)
        if account_type is None:
            types = self.get_existing_account_types(bare_from)
            if len(types) == 1:
                account_type = types[0]
        if account_type is None:
            raise FieldError("type", lang_class=lang_class,
                             message=getattr(lang_class, "error"))

        name = single("name")
        if existing is not None and name in (None, ""):
            name = existing.name
        if name in (None, ""):
            raise FieldError("name", lang_class=lang_class,
                             message=lang_class.mandatory_field)
        if existing is None:
            validate_account_name(str(name), lang_class)

        acc = self.apply_registration_values(
            account_type, name, bare_from, values, lang_class,
            existing=existing)

        stanzas = []
        if existing is None:
            acc.save()
            contact_jid = self.component.get_service_jid()
            stanzas.append(self._make_message(
                contact_jid, bare_from,
                lang_class.account_created % name))
            user = model.get_user(bare_from)
            if user is not None and not user.has_received_motd:
                user.set_has_received_motd(True)
                if self.component.get_welcome():
                    stanzas.append(self._make_message(
                        contact_jid, bare_from,
                        self.component.get_welcome()))
            stanzas.extend(self.service_contact_stanzas(bare_from))
        else:
            stanzas.append(self._make_message(
                self.component.get_service_jid(), bare_from,
                lang_class.account_updated % name))
        return stanzas

    def remove_all_accounts(self, bare_from_jid, lang_class):
        """Remove a user and all their accounts; return stanzas to send."""
        stanzas = []
        for acc in get_accounts(bare_from_jid):
            acc.destroy()
        model.delete_user(bare_from_jid)
        stanzas.append(self._make_message(
            self.component.get_service_jid(), bare_from_jid,
            lang_class.cmd_remove_all_accounts))
        return stanzas

    # ------------------------------------------------------------------
    # Password / errors
    # ------------------------------------------------------------------
    def ask_password(self, account):
        from jabber.message import PASSWORD_SUBJECT
        lang_class = self.component.get_lang_class_for(account.user_jid)
        self.component.send_message(
            from_jid=self.component.get_service_jid(),
            to_jid=account.user_jid,
            subject=PASSWORD_SUBJECT,
            body=lang_class.ask_password % account.name)
        acc = get_account(account.user_jid, account.name)
        if acc is not None:
            acc.waiting_password_reply = True
            acc.save()

    def set_account_password(self, account, password):
        """Apply a password supplied through the 'pass' flow.

        The password always becomes the active (session) password for this
        process; when the account is configured to store passwords on the
        server it is additionally encrypted into the database.
        """
        acc = get_account(account.user_jid, account.name)
        target = acc if acc is not None else account
        model.set_session_password(target.id, password)
        if target.store_password:
            target._data["password"] = crypto.encrypt(password)
        else:
            target._data["password"] = None
        target.waiting_password_reply = False
        target.save()

    def missing_password_notice(self, user_jid, lang_class=None):
        """Warning text for accounts without a usable password, or None."""
        accounts = model.accounts_without_password(user_jid)
        if not accounts:
            return None
        lang_class = lang_class or self.component.get_lang_class_for(user_jid)
        if len(accounts) == 1:
            return lang_class.no_session_password % accounts[0].get_label()
        return lang_class.no_session_passwords % ", ".join(
            acc.get_label() for acc in accounts)

    def notify_missing_passwords(self, user_jid, lang_class=None):
        """Send the missing-password warning for a user (startup/online)."""
        text = self.missing_password_notice(user_jid, lang_class)
        if text:
            self.component.send_message(
                from_jid=self.component.get_service_jid(),
                to_jid=str(user_jid), body=text)

    def get_account_error_stanzas(self, account):
        if not account.error:
            return []
        lang_class = self.component.get_lang_class_for(account.user_jid)
        return [self._make_message(
            self.component.get_service_jid(), account.user_jid,
            lang_class.error_message % account.error)]

    def cancel_account_error(self, account):
        acc = get_account(account.user_jid, account.name)
        if acc is not None and acc.error:
            acc.error = None
            acc.save()
            return True
        return False


def formatted(value):
    """Turn a plain value into something the XEP-0004 Field accepts."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)
