"""Gateway prompt (``jabber:iq:gateway``, XEP-0100)."""

import logging

from jabber.disco import GATEWAY_NS
import xmlhelpers

log = logging.getLogger("jmt.jabber.gateway")

#: XEP-0033 Extended Stanza Addressing
ADDRESS_NS = "http://jabber.org/protocol/address"


def gateway_address(jid):
    """Decode an email address encoded in a gateway contact JID."""
    node = getattr(jid, "node", None)
    if not node:
        return None
    if "%" in node:
        return node.replace("%", "@")
    if "@" in node:
        return node
    return None


def gateway_contact_jid(address, service_jid, resource=None):
    """Encode an email address as a contact JID."""
    result = address.replace("@", "%") + "@" + str(service_jid)
    if resource:
        result += "/" + str(resource)
    return result


class GatewayHandler:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang

    async def handle(self, iq):
        if iq["type"] == "get":
            await self._handle_get(iq)
        elif iq["type"] == "set":
            await self._handle_set(iq)

    async def _handle_get(self, iq):
        lang_class = self.component.get_lang_class_for(str(iq["from"].bare))
        reply = iq.reply()
        query = xmlhelpers.make_subquery(reply.xml, GATEWAY_NS)
        xmlhelpers.set_text(query, GATEWAY_NS, "desc",
                            getattr(lang_class, "gateway_description",
                                    lang_class.component_name))
        xmlhelpers.set_text(query, GATEWAY_NS, "prompt",
                            getattr(lang_class, "gateway_prompt", "Email"))
        reply.send()

    async def _handle_set(self, iq):
        query = iq.xml.find("{%s}query" % GATEWAY_NS)
        prompt = None if query is None else query.find(
            "{%s}prompt" % GATEWAY_NS)
        value = "" if prompt is None or prompt.text is None \
            else prompt.text.strip()
        if not value:
            self._send_error(iq)
            return

        gateway_jid = gateway_contact_jid(
            value, self.component.boundjid.bare)
        reply = iq.reply()
        result = xmlhelpers.make_subquery(reply.xml, GATEWAY_NS)
        # Psi+ historically reads prompt, while XEP-0100 specifies jid.
        xmlhelpers.set_text(result, GATEWAY_NS, "jid", gateway_jid)
        xmlhelpers.set_text(result, GATEWAY_NS, "prompt", gateway_jid)
        reply.send()

    def _send_error(self, iq):
        reply = iq.reply()
        reply["error"]["type"] = "modify"
        reply["error"]["condition"] = "bad-request"
        reply.send()
