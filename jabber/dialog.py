"""Small stateful text interface for commands sent to the service JID."""

import asyncio

from jabber.quick_response import quick_label
from lang import LANG_CLASSES
from model import account as model
from model.account import (FieldError, TYPE_IMAP, TYPE_POP3, TYPE_SMTP,
                           accounts_needing_session_password, get_accounts,
                           get_register_fields, validate_account_name)


# Order must stay in sync with the numbered ``dialog_commands`` menu text;
# the number a user types maps to the command at that position.
COMMANDS = ("reg", "mod", "del", "smtp", "lang", "get", "pass", "help", "?")
# Short command forms offered as XEP-0439 quick responses in the help text.
HELP_COMMANDS = tuple(command for command in COMMANDS if command != "?")
MAIL_TYPES = (TYPE_POP3, TYPE_IMAP, TYPE_SMTP)


class ChatDialog:
    """Keep one active menu or form per bare Jabber user."""

    def __init__(self, component):
        self.component = component
        self.states = {}

    def handle(self, msg, lang_class):
        user = str(msg["from"].bare)
        body = msg["body"] or ""
        state = self.states.get(user)
        if state is not None and state.get("prompt") is not None:
            return self._prompt_value(user, body, state, lang_class)
        command = body.strip().lower()
        if state is None and command.isdigit():
            number = int(command)
            if 1 <= number <= len(COMMANDS):
                command = COMMANDS[number - 1]
        if command in ("help", "?"):
            self._help(msg, lang_class)
        elif command in COMMANDS:
            self.states.pop(user, None)
            getattr(self, "_start_" + command.replace("?", "help"))(
                msg, user, lang_class)
        elif state is not None:
            self._menu(msg, user, state, lang_class, body.strip())
        else:
            self._help(msg, lang_class)

    def _send(self, user, text, responses=None):
        self.component.send_message(from_jid=self.component.get_service_jid(),
                                    to_jid=user, body=text,
                                    responses=responses)

    @staticmethod
    def _numbered_responses(count, lang):
        """Quick-response options for a numbered menu (items plus exit)."""
        options = [(str(i), str(i)) for i in range(1, count + 1)]
        options.append(("0", quick_label(lang, "exit", "0")))
        return options

    @staticmethod
    def _protocol_responses(lang):
        options = [(str(i), quick_label(lang, "proto." + account_type,
                                       account_type.upper()))
                   for i, account_type in enumerate(MAIL_TYPES, 1)]
        options.append(("0", quick_label(lang, "exit", "0")))
        return options

    @staticmethod
    def _language_responses(lang):
        options = [(str(i), quick_label(lang, "lang." + code, code.upper()))
                   for i, code in enumerate(LANG_CLASSES, 1)]
        options.append(("0", quick_label(lang, "exit", "0")))
        return options

    @staticmethod
    def _yes_no_responses(lang):
        return [("1", quick_label(lang, "yes", "1")),
                ("2", quick_label(lang, "no", "2")),
                ("0", quick_label(lang, "exit", "0"))]

    def _option_responses(self, name, options, lang):
        responses = []
        for index, (_label, value) in enumerate(options, 1):
            if name.endswith("_action"):
                key = "opt.action.%s" % value
            else:
                key = "opt.%s.%s" % (name, value)
            responses.append((str(index), quick_label(lang, key, str(index))))
        responses.append(("0", quick_label(lang, "exit", "0")))
        return responses

    def _field_button_label(self, name, lang):
        return quick_label(lang, "field." + name, self._label(name, lang))

    def _send_numbered(self, user, title, labels, lang, responses=None):
        self._send(user, self._numbered(title, labels, lang),
                   responses if responses is not None
                   else self._numbered_responses(len(labels), lang))

    def _help(self, msg, lang_class):
        self.component.message_router.help_handler.send_help(msg, lang_class)

    def _start_reg(self, msg, user, lang):
        self.states[user] = {"kind": "protocol", "mode": "reg"}
        self._protocol_menu(user, lang)

    def _protocol_menu(self, user, lang):
        self.states[user]["choices"] = list(MAIL_TYPES)
        self._send_numbered(user, lang.dialog_protocol,
                            [x.upper() for x in MAIL_TYPES], lang,
                            self._protocol_responses(lang))

    def _start_mod(self, msg, user, lang):
        accounts = get_accounts(user)
        if not accounts:
            self._send(user, lang.no_accounts)
            return
        self.states[user] = {"kind": "account", "mode": "mod",
                             "choices": accounts}
        self._send_numbered(user, lang.dialog_account,
                            [a.get_label() for a in accounts], lang)

    def _start_del(self, msg, user, lang):
        accounts = get_accounts(user)
        if not accounts:
            self._send(user, lang.no_accounts)
            return
        self.states[user] = {"kind": "delete", "choices": accounts}
        self._send_numbered(user, lang.dialog_account,
                            [a.get_label() for a in accounts], lang)

    def _start_smtp(self, msg, user, lang):
        accounts = get_accounts(user, account_type=TYPE_SMTP)
        if not accounts:
            self._send(user, lang.no_accounts)
            return
        self.states[user] = {"kind": "smtp", "choices": accounts}
        self._send_numbered(user, lang.dialog_smtp,
                            [model.with_smtp_marker(a, accounts)
                             for a in accounts], lang)

    def _start_lang(self, msg, user, lang):
        self.states[user] = {"kind": "lang", "choices": list(LANG_CLASSES)}
        labels = [getattr(lang, "lang_" + code) for code in LANG_CLASSES]
        self._send_numbered(user, lang.dialog_language, labels, lang,
                            self._language_responses(lang))

    def _start_get(self, msg, user, lang):
        accounts = [a for a in get_accounts(user)
                    if a.type in (TYPE_IMAP, TYPE_POP3)]
        if not accounts:
            self._send(user, lang.no_accounts)
            return
        self.states[user] = {"kind": "get", "choices": accounts}
        self._send_numbered(user, lang.dialog_get,
                            [account.get_label() for account in accounts], lang)

    def _start_pass(self, msg, user, lang):
        accounts = accounts_needing_session_password(user)
        if not accounts:
            self._send(user, lang.no_session_password_none)
            return
        self.states[user] = {"kind": "pass", "choices": accounts}
        self._send_numbered(user, lang.dialog_pass,
                            [account.get_label() for account in accounts], lang)

    def _set_pass_prompt(self, user, state, lang, value):
        account = state.get("account")
        if not value:
            self._send(user, lang.pass_password_prompt % account.name)
            return
        self.component.account_manager.set_account_password(account, value)
        self.states.pop(user, None)
        if account.store_password:
            self._send(user, lang.password_saved_server % account.name)
        else:
            self._send(user, lang.password_saved_session % account.name)

    def _numbered(self, title, choices, lang):
        lines = [title]
        lines.extend("%d. %s" % (i, value)
                     for i, value in enumerate(choices, 1))
        lines.append("")
        lines.append("0. " + lang.dialog_exit)
        return "\n".join(lines)

    def _menu(self, msg, user, state, lang, choice):
        if state.get("kind") == "pass_prompt":
            self._set_pass_prompt(user, state, lang, choice)
            return
        try:
            number = int(choice)
        except ValueError:
            self._send(user, lang.dialog_invalid)
            return self._render_form(user, state, lang)
        if number == 0:
            self.states.pop(user, None)
            self._send(user, lang.dialog_exited)
            return
        kind = state["kind"]
        if kind in ("protocol", "account", "delete", "delete_confirm",
                    "smtp", "lang", "get", "pass"):
            self._choose_simple(user, state, lang, number)
            return
        if number == len(state["fields"]) + 1:
            self._apply_form(user, state, lang)
            return
        if number < 1 or number > len(state["fields"]):
            self._send(user, lang.dialog_invalid)
            self._render_form(user, state, lang)
            return
        field = state["fields"][number - 1]
        name, ftype, options = field[:3]
        if ftype == "boolean":
            current = state["values"].get(name)
            if isinstance(current, str):
                current = current.lower() in ("true", "1", "yes", "on")
            state["values"][name] = not bool(current)
            self._render_form(user, state, lang)
        elif ftype == "list-single":
            state["prompt"] = (name, options)
            self._send(user, self._options_prompt(name, options, lang),
                       self._option_responses(name, options, lang))
        else:
            state["prompt"] = (name, None)
            self._send(user, "%s: " % self._label(name, lang))

    def _choose_simple(self, user, state, lang, number):
        choices = state["choices"]
        if number < 1 or number > len(choices):
            self._send(user, lang.dialog_invalid)
            self._render_simple(user, state, lang)
            return
        selected = choices[number - 1]
        kind = state["kind"]
        if kind == "protocol":
            self._begin_form(user, lang, selected, None, "reg")
        elif kind in ("account", "delete"):
            if kind == "account" and state["mode"] == "mod":
                self._begin_form(user, lang, selected.type, selected, "mod")
            else:
                state.update(kind="delete_confirm", account=selected,
                             choices=[lang.yes, lang.no])
                self._send_numbered(user, lang.dialog_delete_confirm,
                                    [lang.yes, lang.no], lang,
                                    self._yes_no_responses(lang))
        elif kind == "delete_confirm":
            if number == 1:
                account = state["account"]
                account.destroy()
                self.states.pop(user, None)
                self._send(user, lang.account_removed % account.name)
            else:
                self.states.pop(user, None)
                self._send(user, lang.dialog_canceled)
        elif kind == "smtp":
            for account in choices:
                account.default_account = account.id == selected.id
                account.save()
            self.states.pop(user, None)
            self._send(user, lang.command_completed)
        elif kind == "lang":
            chosen = choices[number - 1]
            model.get_or_create_user(user).set_language(chosen)
            self.states.pop(user, None)
            chosen_lang = self.component.lang.get_lang_class(chosen)
            self._send(user, chosen_lang.language_set %
                       getattr(chosen_lang, "lang_" + chosen))
        elif kind == "get":
            self.states.pop(user, None)
            asyncio.ensure_future(
                self.component.feeder.check_account(selected, user,
                                                    manual=True))
            self._send(user, lang.command_completed)
        elif kind == "pass":
            self.states[user] = {"kind": "pass_prompt", "account": selected}
            self._send(user, lang.pass_password_prompt % selected.name)

    def _render_simple(self, user, state, lang):
        if state["kind"] == "delete_confirm":
            self._send_numbered(user, lang.dialog_delete_confirm,
                                [lang.yes, lang.no], lang,
                                self._yes_no_responses(lang))
        elif state["kind"] == "protocol":
            self._protocol_menu(user, lang)
        elif state["kind"] == "account":
            self._send_numbered(user, lang.dialog_account,
                                [a.get_label() for a in state["choices"]], lang)
        elif state["kind"] == "delete":
            self._send_numbered(user, lang.dialog_account,
                                [a.get_label() for a in state["choices"]], lang)
        elif state["kind"] == "smtp":
            self._send_numbered(user, lang.dialog_smtp,
                                [model.with_smtp_marker(a, state["choices"])
                                 for a in state["choices"]], lang)
        elif state["kind"] == "lang":
            self._send_numbered(
                user, lang.dialog_language,
                [getattr(lang, "lang_" + code) for code in state["choices"]],
                lang, self._language_responses(lang))
        elif state["kind"] == "get":
            self._send_numbered(user, lang.dialog_get,
                                [a.get_label() for a in state["choices"]], lang)
        elif state["kind"] == "pass":
            self._send_numbered(user, lang.dialog_pass,
                                [a.get_label() for a in state["choices"]], lang)

    def _begin_form(self, user, lang, account_type, existing, mode):
        manager = self.component.account_manager
        defaults = manager._register_defaults(account_type)
        register_fields = get_register_fields(account_type, defaults)
        values = {}
        fields = []
        for name, ftype, options, post, default in register_fields:
            if account_type == TYPE_SMTP and name == "tls":
                encryption_options = ["off", "tls", "starttls"]
                current = manager._smtp_encryption(existing, defaults)
                options = [(self._option_label("encryption", option, lang),
                            option) for option in encryption_options]
                fields.append(("encryption", "list-single", options,
                               None, None))
                values["encryption"] = current
                continue
            if account_type == TYPE_SMTP and name == "ssl":
                continue
            value = getattr(existing, name, None) if existing is not None else default(user)
            if name == "password" and existing is not None:
                value = None
            if options is not None and options and \
                    not isinstance(options[0], tuple):
                options = [(self._option_label(name, option, lang),
                            str(option)) for option in options]
            fields.append((name, ftype, options, post, default))
            values[name] = value
        if mode == "reg":
            fields = [("name", "text-single", None, None, None)] + fields
            values["name"] = ""
        fields.sort(key=lambda field: field[0] != "enabled")
        self.states[user] = {"kind": "form", "mode": mode,
                             "account_type": account_type, "account": existing,
                             "fields": fields, "values": values, "prompt": None}
        self._render_form(user, self.states[user], lang)

    def _label(self, name, lang):
        if name == "name":
            return lang.account_name
        return getattr(lang, "field_" + name, getattr(lang, name, name))

    def _option_label(self, name, option, lang):
        value = str(option)
        if name == "encryption":
            return {"off": lang.encryption_none,
                    "tls": lang.encryption_ssl_tls,
                    "starttls": lang.encryption_starttls}.get(
                        value, value)
        if name == "mail_processing":
            return {"all": lang.mail_processing_all,
                    "per_email": lang.mail_processing_per_email}.get(
                        value, value)
        if name.endswith("_action"):
            return {"0": lang.action_0, "1": lang.action_1,
                    "2": lang.action_2}.get(value, value)
        return value

    def _display(self, name, value, existing, lang):
        if name == "password" and existing is not None:
            return lang.dialog_password_unchanged
        if value is None or value == "":
            return ""
        if isinstance(value, bool):
            return lang.yes if value else lang.no
        return str(value)

    def _render_form(self, user, state, lang, error=None):
        lines = [lang.dialog_registration]
        if error:
            lines.append(lang.dialog_error % error)
        actions_header_added = False
        for i, (name, ftype, options, _post, _default) in enumerate(state["fields"], 1):
            if name.endswith("_action") and not actions_header_added:
                lines.append("")
                lines.append(lang.presence_actions_title)
                actions_header_added = True
            value = self._display(name, state["values"].get(name),
                                  state.get("account"), lang)
            if ftype == "list-single":
                selected = str(state["values"].get(name))
                value = next((label for label, option in options
                              if str(option) == selected), value)
            lines.append("%d. %s: %s" % (i, self._label(name, lang), value))
        lines.append("")
        lines.append("%d. %s" % (len(state["fields"]) + 1, lang.dialog_confirm))
        lines.append("0. " + lang.dialog_exit)
        responses = [
            (str(index), self._field_button_label(name, lang))
            for index, (name, *_) in enumerate(state["fields"], 1)]
        responses.append(
            (str(len(state["fields"]) + 1),
             quick_label(lang, "confirm", lang.dialog_confirm)))
        responses.append(("0", quick_label(lang, "exit", "0")))
        self._send(user, "\n".join(lines), responses)

    def _options_prompt(self, name, options, lang):
        lines = [self._label(name, lang)]
        lines.extend("%d. %s" % (i, label) for i, (label, _value)
                     in enumerate(options, 1))
        lines.append("")
        lines.append("0. " + lang.dialog_exit)
        return "\n".join(lines)

    def _prompt_value(self, user, body, state, lang):
        name, options = state.pop("prompt")
        try:
            if options is not None:
                number = int(body.strip())
                if number == 0:
                    self.states.pop(user, None)
                    self._send(user, lang.dialog_exited)
                    return
                if number < 1 or number > len(options):
                    raise ValueError
                state["values"][name] = options[number - 1][1]
            else:
                if "\r" in body or "\n" in body:
                    raise ValueError(lang.dialog_invalid)
                field = next(field for field in state["fields"]
                             if field[0] == name)
                post = field[3]
                default = field[4]
                if name == "name":
                    value = validate_account_name(body, lang)
                elif post is not None:
                    if name == "port":
                        value = post(body, default, user,
                                    lang_class=lang)
                    else:
                        value = post(body, default, user)
                else:
                    value = body
                state["values"][name] = value
        except (FieldError, TypeError, ValueError) as error:
            text = str(error) if isinstance(error, FieldError) else \
                lang.dialog_invalid
            self._send(user, text)
            self._render_form(user, state, lang)
            return
        self._render_form(user, state, lang)

    def _apply_form(self, user, state, lang):
        try:
            name = state["values"].get("name") or state.get("account").name
            account = self.component.account_manager.apply_registration_values(
                state["account_type"], name, user, state["values"], lang,
                existing=state.get("account"))
        except (FieldError, ValueError) as error:
            self._send(user, str(error))
            self._render_form(user, state, lang)
            return
        self.states.pop(user, None)
        if state["mode"] == "reg":
            self.component.commands._publish_account_contact(account, user)
        self._send(user, (lang.account_created if state["mode"] == "reg"
                           else lang.account_updated) % account.name)
