"""XEP-0030 service discovery.

A global node handler computes per-requester responses: each user only
sees his own accounts and IMAP folders.  Unknown nodes (for example
``http://jabber.org/protocol/commands`` advertised by XEP-0050) are
delegated back to the plugin's static provider.
"""

import asyncio
import logging

from slixmpp.exceptions import XMPPError
from slixmpp.plugins.xep_0030 import DiscoInfo, DiscoItems
from slixmpp.plugins.xep_0050 import Command

from model import account as model
from model.account import TYPE_IMAP, TYPE_POP3, TYPE_SMTP

log = logging.getLogger("jmt.jabber.disco")

VERSION_NS = "jabber:iq:version"
REGISTER_NS = "jabber:iq:register"
GATEWAY_NS = "jabber:iq:gateway"
LAST_NS = "jabber:iq:last"
VCARD_NS = "vcard-temp"
COMMANDS_NS = "http://jabber.org/protocol/commands"

ACCOUNT_TYPE_NODES = {
    "IMAP": TYPE_IMAP,
    "POP3": TYPE_POP3,
    "SMTP": TYPE_SMTP,
}

TYPE_NODE_NAMES = {
    "IMAP": "IMAP accounts",
    "POP3": "POP3 accounts",
    "SMTP": "SMTP accounts",
}


class DiscoManager:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang
        self.service_jid = None
        self.xep = None

    # ------------------------------------------------------------------
    def setup(self):
        self.service_jid = str(self.component.boundjid.bare)
        self.xep = self.component.plugin["xep_0030"]
        self.xep.add_identity(
            category="gateway",
            itype=getattr(self.lang.get_lang_class(self.lang.default_lang),
                          "disco_identity_type", "smtp"),
            name=getattr(self.lang.get_lang_class(self.lang.default_lang),
                         "disco_identity_name", "Jabber Mail Transport"),
            jid=self.component.boundjid)
        self.xep.set_node_handler("get_info", None, None,
                                  self.get_info_handler)
        self.xep.set_node_handler("get_items", None, None,
                                  self.get_items_handler)

    # ------------------------------------------------------------------
    # Global handlers: async (jid, node, ifrom, iq) -> stanza | None
    # ------------------------------------------------------------------
    async def get_info_handler(self, jid, node, ifrom, iq):
        # Account entries are addressed as ``service/TYPE/name`` nodes (no
        # per-account JIDs), matching the item layout of _type_items.
        node = node or getattr(jid, "resource", None) or ""
        bare_from = str(ifrom.bare)

        if str(jid.bare) == self.service_jid:
            if node == "":
                return self._root_info()
            parts = node.split("/")
            if parts[0].upper() in ACCOUNT_TYPE_NODES:
                acc_type = ACCOUNT_TYPE_NODES[parts[0].upper()]
                if len(parts) == 1:
                    return self._account_type_info(parts[0].upper())
                acc = model.get_account(bare_from, parts[1], acc_type)
                if acc is not None:
                    return self._account_info(acc)
        if node == COMMANDS_NS:
            return self.xep.static.get_info(
                self.component.boundjid, node, None, iq)

        # Unknown: delegate to the plugin's static content (e.g. the
        # XEP-0050 command list node).
        try:
            return self.xep.static.get_info(jid, node, ifrom, iq)
        except XMPPError:
            reply = iq.reply()
            reply["error"]["type"] = "cancel"
            reply["error"]["condition"] = "item-not-found"
            return reply

    async def get_items_handler(self, jid, node, ifrom, iq):
        node = node or getattr(jid, "resource", None) or ""
        bare_from = str(ifrom.bare)

        if str(jid.bare) == self.service_jid:
            if node == "":
                return self._root_items(bare_from)
            parts = node.split("/")
            if parts[0].upper() in ACCOUNT_TYPE_NODES:
                acc_type = ACCOUNT_TYPE_NODES[parts[0].upper()]
                if len(parts) == 1:
                    return self._type_items(bare_from, acc_type)
                if acc_type == TYPE_IMAP and len(parts) >= 2:
                    acc = model.get_account(bare_from, parts[1], TYPE_IMAP)
                    if acc is not None:
                        return await self._imap_folder_items(
                            acc, parts[1:], jid)
                return DiscoItems()

        if node == COMMANDS_NS:
            return self.component.commands.command_items(ifrom)

        try:
            return self.xep.static.get_items(jid, node, ifrom, iq)
        except XMPPError:
            reply = iq.reply()
            reply["error"]["type"] = "cancel"
            reply["error"]["condition"] = "item-not-found"
            return reply

    # ------------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------------
    def _root_info(self):
        lang_class = self.lang.get_lang_class(self.lang.default_lang)
        info = DiscoInfo()
        info.add_identity(
            category="gateway",
            itype=getattr(lang_class, "disco_identity_type", "smtp"),
            name=getattr(lang_class, "disco_identity_name",
                         "Jabber Mail Transport"))
        for feature in (GATEWAY_NS, VERSION_NS, LAST_NS,
                        COMMANDS_NS,
                        "http://jabber.org/protocol/disco#info",
                         "http://jabber.org/protocol/disco#items",
                         VCARD_NS, REGISTER_NS):
            info.add_feature(feature)
        return info

    def _account_type_info(self, node_label):
        info = DiscoInfo()
        lang_class = self.lang.get_lang_class(self.lang.default_lang)
        info.add_identity(category="gateway",
                          itype=getattr(lang_class, "disco_identity_type",
                                        "smtp"),
                          name=TYPE_NODE_NAMES.get(
                              node_label, lang_class.disco_identity_name))
        info.add_feature(REGISTER_NS)
        info.add_feature(VCARD_NS)
        return info

    def _type_items(self, bare_from, acc_type):
        items = DiscoItems()
        for acc in model.get_accounts(bare_from, account_type=acc_type):
            items.add_item(
                "%s/%s/%s" % (self.service_jid, acc_type.upper(), acc.name),
                name=acc.name)
        return items

    def _account_info(self, acc):
        user = model.get_user(acc.user_jid)
        if user is not None and acc.user_jid:
            pass
        info = DiscoInfo()
        info.add_identity(category="gateway", itype=acc.type_name_lower(),
                          name=acc.get_long_name())
        info.add_feature(REGISTER_NS)
        info.add_feature(VERSION_NS)
        info.add_feature(LAST_NS)
        info.add_feature(VCARD_NS)
        return info

    def _root_items(self, bare_from):
        service = self.service_jid
        items = DiscoItems()
        for label, name in TYPE_NODE_NAMES.items():
            items.add_item("%s/%s" % (service, label), name=name)
        return items

    async def _imap_folder_items(self, acc, node_parts, request_jid):
        items = DiscoItems()
        folder_prefix = "/".join(node_parts[1:]) if len(node_parts) > 1 else ""
        loop = asyncio.get_event_loop()
        try:
            subfolders = await loop.run_in_executor(
                None, self._list_imap_subfolders, acc, folder_prefix)
        except Exception as e:
            log.warning("IMAP folder listing for %s failed: %s", acc.jid, e)
            subfolders = []
        base = "/".join([TYPE_IMAP.upper(), acc.name]) + (
            "/" + folder_prefix if folder_prefix else "")
        for folder in subfolders:
            child = base + ("/" if base else "") + folder
            items.add_item(self.service_jid, node=child, name=folder)
        return items

    def _list_imap_subfolders(self, acc, folder_prefix):
        from mail.imap import IMAPAccountDriver
        driver = IMAPAccountDriver(acc)
        try:
            driver.connect()
            target = folder_prefix if folder_prefix else (acc.mailbox or "INBOX")
            return driver.get_mailbox_folders(target) or []
        finally:
            driver.disconnect()
