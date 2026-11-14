"""Gateway registration (``jabber:iq:register``).

Handles ``get`` (form request) and ``set`` (form submission / removal).
Forms are built through the account manager and submitted answers are
parsed from the raw XML, mirroring the original JMC behavior (no reliance
on the ``xep_0077`` plugin).
"""

import logging

from jabber.disco import REGISTER_NS
import xmlhelpers
from jabber.account_manager import TYPE_BY_NODE
from model.account import FieldError

log = logging.getLogger("jmt.jabber.register")

_MANAGER_SINGLE_TYPES = True


class RegisterHandler:

    def __init__(self, component):
        self.component = component
        self.manager = component.account_manager
        self.lang = component.lang

    # ------------------------------------------------------------------
    async def handle(self, iq):
        if iq["type"] not in ("get", "set"):
            return
        lang_class = self.component.get_lang_class_for(str(iq["from"].bare))
        if iq["type"] == "get":
            await self._handle_get(iq, lang_class)
        else:
            await self._handle_set(iq, lang_class)

    # ------------------------------------------------------------------
    async def _handle_get(self, iq, lang_class):
        to_jid = iq["to"]
        node = to_jid.node
        resource = to_jid.resource
        bare_from = str(iq["from"].bare)

        if self._is_root_request(to_jid):
            self._send_result(iq,
                              self.manager.service_contact_stanzas(bare_from))
            return

        # Existing account node: service/TYPE/name
        if resource is not None and "/" in resource:
            rtype, _, rname = resource.partition("/")
            if rtype.upper() in TYPE_BY_NODE and rname:
                acc = self.manager.get_registration_account(bare_from, rname)
                if acc is not None:
                    form = self.manager.generate_registration_form(
                        lang_class, acc.type, bare_from, existing=acc)
                    self._send_form(iq, form)
                    return

        # IMAP folder browser node: IMAP/<account>/<folder>
        if node is not None and node.upper().startswith("IMAP/"):
            form = self.manager.generate_registration_form(
                lang_class, "imap", bare_from)
            self._send_form(iq, form)
            return

        account_type = self.manager.get_account_type(iq)
        if account_type is not None:
            form = self.manager.generate_registration_form(
                lang_class, account_type, bare_from)
            self._send_form(iq, form)
            return

        # Existing account node: name@transport
        if node is not None and resource is None:
            acc = self.manager.get_registration_account(bare_from, node)
            if acc is not None:
                form = self.manager.generate_registration_form(
                    lang_class, acc.type, bare_from, existing=acc)
                self._send_form(iq, form)
                return

        iq.reply().send()

    # ------------------------------------------------------------------
    async def _handle_set(self, iq, lang_class):
        query = iq.xml.find("{%s}query" % REGISTER_NS)
        if query is None:
            self._send_error(iq, "not-acceptable", getattr(lang_class, "error"))
            return

        if query.find("{%s}remove" % REGISTER_NS) is not None:
            stanzas = self.manager.remove_all_accounts(
                str(iq["from"].bare), lang_class)
            self._send_result(iq, stanzas)
            return

        if self._is_root_request(iq["to"]):
            self._send_result(
                iq, self.manager.service_contact_stanzas(
                    str(iq["from"].bare)))
            return

        x_data = query.find("{jabber:x:data}x")
        if x_data is None or x_data.get("type") not in ("submit", None):
            self._send_error(iq, "not-acceptable", getattr(lang_class, "error"))
            return

        values = xmlhelpers.parse_form_values(x_data)
        try:
            stanzas = self.manager.handle_set_register(iq, lang_class, values)
        except FieldError as e:
            self._send_error(iq, "not-acceptable", str(e))
            return
        except Exception as e:
            log.exception("Registration submission failed: %s", e)
            self._send_error(iq, "not-acceptable",
                             getattr(lang_class, "error",
                                     "Registration failed"))
            return
        self._send_result(iq, stanzas)

    # ------------------------------------------------------------------
    def _send_form(self, iq, form):
        reply = iq.reply()
        query = xmlhelpers.make_subquery(reply.xml, REGISTER_NS)
        query.append(form.xml)
        reply.send()

    def _is_root_request(self, to_jid):
        return to_jid.bare == self.component.boundjid.bare and \
            not to_jid.node and not to_jid.resource

    def _send_result(self, iq, stanzas):
        reply = iq.reply()
        for stanza in stanzas:
            stanza.send()
        reply.send()

    def _send_error(self, iq, condition, text):
        reply = iq.reply()
        reply["error"]["type"] = "cancel"
        reply["error"]["condition"] = condition
        if text:
            reply["error"]["text"] = text
        reply.send()
