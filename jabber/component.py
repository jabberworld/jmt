"""The Jabber Mail Transport.

``MailComponent`` extends :class:`slixmpp.ComponentXMPP` and wires:

* XEP-0030 service discovery (per-user)
* ``jabber:iq:register`` (gateway registration through XEP-0004 forms)
* ``jabber:iq:gateway`` (prompt)
* ``jabber:iq:version``
* ``jabber:iq:last`` (transport uptime and per-account last check)
* presence handling (online/offline, auto-subscription to accounts)
* the periodic mail feeder
* XEP-0050 ad-hoc commands (user + admin)
"""

import asyncio
import logging
import platform
import time

import slixmpp
from slixmpp import ComponentXMPP, Message, Presence
from slixmpp.xmlstream.handler import CoroutineCallback
from slixmpp.xmlstream.matcher import MatchXPath

from config import __version__
import lang as lang_mod
import xmlhelpers
from model import account as account_model, db
from jabber.account_manager import MailAccountManager
from jabber.commands import CommandManager
from jabber.disco import (DiscoManager, REGISTER_NS, GATEWAY_NS,
                              VERSION_NS, LAST_NS, VCARD_NS)
from jabber.feeder import Feeder
from jabber.gateway import ADDRESS_NS, GatewayHandler
from jabber.message import MessageRouter
from jabber.presence import PresenceRouter
from jabber.quick_response import make_responses
from jabber.register import RegisterHandler
from jabber.vcard import VCardHandler

log = logging.getLogger("jmt.jabber.component")

PLUGIN_WHITELIST = ("xep_0004", "xep_0030", "xep_0050", "xep_0085",
                    "xep_0184")


class MailComponent(ComponentXMPP):

    def __init__(self, jid, secret, server, port, config, config_file=None,
                 **kwargs):
        ComponentXMPP.__init__(
            self, jid, secret, server, port,
            plugin_whitelist=list(PLUGIN_WHITELIST))
        self.register_plugins()
        self.plugin["xep_0184"].auto_ack = False
        self.config = config
        self.config_file = config_file
        self.component_name = "Jabber Mail Transport"
        self.component_version = __version__
        self.component_short_name = "JMC"

        #: feeder tick, in seconds (original used 60)
        self.time_unit = 60
        self._restart_flag = False
        self._intentional_shutdown = False
        self._shutdown_presence_sent = False
        self.last_activity = int(time.time())

        # Language support
        language = self.config.get("jabber", "language", fallback="en")
        self.lang = lang_mod.Lang(default_lang=language)

        # Storage
        db_path = self.config.db_path() if hasattr(self.config, "db_path") \
            else self.config.get("component", "db_path", fallback=":memory:")
        account_model.set_service_jid(str(jid))
        database = db.Database(db_path)
        db.set_db(database)
        try:
            database.init()
        except FileNotFoundError as e:
            raise RuntimeError(
                "Cannot initialize database at %r: %s" % (db_path, e))

        # Managers
        self.account_manager = MailAccountManager(self)
        self.disco_manager = DiscoManager(self)
        self.register_handler_obj = RegisterHandler(self)
        self.vcard_handler_obj = VCardHandler(self)
        self.gateway_handler = GatewayHandler(self)
        self.message_router = MessageRouter(self)
        self.presence_router = PresenceRouter(self)
        self.feeder = Feeder(self)
        self.commands = CommandManager(self)

        self.register_handlers()

        self.disco_manager.setup()

    # ------------------------------------------------------------------
    def register_handlers(self):
        self.register_handler(CoroutineCallback(
            "RegisterIQ",
            MatchXPath("{%s}iq/{%s}query" % (self.default_ns, REGISTER_NS)),
            self.handle_register_iq))
        self.register_handler(CoroutineCallback(
            "GatewayIQ",
            MatchXPath("{%s}iq/{%s}query" % (self.default_ns, GATEWAY_NS)),
            self.handle_gateway_iq))
        self.register_handler(CoroutineCallback(
            "VersionIQ",
            MatchXPath("{%s}iq/{%s}query" % (self.default_ns, VERSION_NS)),
            self.handle_version_iq))
        self.register_handler(CoroutineCallback(
            "LastIQ",
            MatchXPath("{%s}iq/{%s}query" % (self.default_ns, LAST_NS)),
            self.handle_last_iq))
        self.register_handler(CoroutineCallback(
            "VCardIQ",
            MatchXPath("{%s}iq/{%s}vCard" % (self.default_ns, VCARD_NS)),
            self.handle_vcard_iq))

        self.add_event_handler("session_start", self._on_session_start)
        self.add_event_handler("message", self._on_message)
        self.add_event_handler("presence_available", self._on_presence_available)
        self.add_event_handler("presence_unavailable", self._on_presence_unavailable)
        self.add_event_handler("presence_subscribe", self._on_presence_subscribe)
        self.add_event_handler("presence_unsubscribe", self._on_presence_unsubscribe)
        self.add_event_handler("presence_subscribed", self._on_presence_subscribed)
        self.add_event_handler("presence_unsubscribed", self._on_presence_unsubscribed)
        self.add_event_handler("presence_probe", self._on_presence_probe)
        self.add_event_handler("disconnected", self._on_disconnected)

    # ------------------------------------------------------------------
    # Structured handlers
    # ------------------------------------------------------------------
    async def handle_register_iq(self, iq):
        await self.register_handler_obj.handle(iq)

    async def handle_gateway_iq(self, iq):
        await self.gateway_handler.handle(iq)

    async def handle_version_iq(self, iq):
        if iq["type"] != "get":
            return
        reply = iq.reply()
        query = xmlhelpers.make_subquery(reply.xml, VERSION_NS)
        xmlhelpers.set_text(query, VERSION_NS, "name", self.component_name)
        xmlhelpers.set_text(query, VERSION_NS, "version",
                            self.component_version)
        xmlhelpers.set_text(query, VERSION_NS, "os",
                            "Python %s + slixmpp %s"
                            % (platform.python_version(),
                               slixmpp.__version__))
        reply.send()

    async def handle_vcard_iq(self, iq):
        await self.vcard_handler_obj.handle(iq)

    async def handle_last_iq(self, iq):
        if iq["type"] != "get":
            return
        now = int(time.time())
        if iq["to"].bare == self.boundjid.bare:
            seconds = now - self.last_activity
        else:
            acc = account_model.get_account_by_jid(iq["to"].bare)
            if acc is None:
                return
            seconds = now - int(acc.lastcheck or 0)
        reply = iq.reply()
        child = reply.xml.find(
            "{%s}query" % LAST_NS)
        if child is None:
            xmlhelpers.make_subquery(reply.xml, LAST_NS)
        reply.xml.find("{%s}query" % LAST_NS).set("seconds", str(seconds))
        reply.send()

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    async def _on_session_start(self, event=None):
        log.info("Component session started")
        # XEP-0050 clears its command-list disco items during session_bind.
        # Register commands after that cleanup so clients can discover them.
        self.commands.setup()
        self.feeder.start()
        for user in account_model.get_all_users():
            for acc in account_model.get_accounts(user.jid):
                if acc.status != "offline":
                    acc.set_status("offline")
            if account_model.get_accounts(user.jid):
                self.send_probe(user.jid)

    async def _on_message(self, msg):
        try:
            self.message_router.handle(msg)
        except Exception as e:
            log.exception("Message handler error: %s", e)

    async def _on_presence_available(self, presence):
        self.presence_router.handle_available(presence)

    async def _on_presence_unavailable(self, presence):
        self.presence_router.handle_unavailable(presence)

    async def _on_presence_subscribe(self, presence):
        self.presence_router.handle_subscribe(presence)

    async def _on_presence_unsubscribe(self, presence):
        self.presence_router.handle_unsubscribe(presence)

    async def _on_presence_subscribed(self, presence):
        self.presence_router.handle_subscribed(presence)

    async def _on_presence_unsubscribed(self, presence):
        self.presence_router.handle_unsubscribed(presence)

    async def _on_presence_probe(self, presence):
        self.presence_router.handle_probe(presence)

    async def _on_disconnected(self, event=None):
        if self._intentional_shutdown:
            log.warning("Component disconnected")
            # Stop the event loop so the launcher (jmt.py) can restart the
            # transport (restart=True) or exit the process (restart=False).
            self.loop.call_later(1, self.loop.stop)
            return
        # Unexpected connection loss: schedule a transport restart.
        log.warning("XMPP connection lost; restarting transport in 60 seconds")
        self._restart_flag = True
        self.loop.call_later(60, self.loop.stop)

    # ------------------------------------------------------------------
    # Convenience API
    # ------------------------------------------------------------------
    def send_offline_presence(self):
        """Withdraw transport and virtual-contact presence before shutdown."""
        if self._shutdown_presence_sent:
            return
        self._shutdown_presence_sent = True
        resource = self.get_contact_resource()
        service_jids = {str(self.get_service_jid()),
                        str(self.boundjid.bare)}

        for user in account_model.get_all_users():
            accounts = account_model.get_accounts(user.jid)
            if not accounts:
                continue
            from_jids = set(service_jids)
            for account in accounts:
                for legacy in account_model.get_legacy_jids_for_account(
                        account.id):
                    bare_jid = str(legacy.jid).split("/", 1)[0]
                    from_jids.add(bare_jid)
                    # Withdraw the resource form used by older sessions too.
                    if resource:
                        from_jids.add("%s/%s" % (bare_jid, resource))
            for from_jid in from_jids:
                try:
                    self.send_presence(from_jid, user.jid,
                                       ptype="unavailable")
                except Exception:
                    log.exception("Cannot withdraw presence from %s to %s",
                                  from_jid, user.jid)

        log.info("Offline presence sent for transport and virtual contacts")

    def send_probe(self, to_jid):
        probe = self.Presence()
        probe["from"] = self.boundjid
        probe["to"] = to_jid
        probe["type"] = "probe"
        probe.send()

    def send_presence(self, from_jid, to_jid, ptype="available",
                      show=None, status=None):
        presence = self.Presence()
        presence["from"] = from_jid
        presence["to"] = to_jid
        if ptype and ptype != "available":
            presence["type"] = ptype
        if show:
            presence["show"] = show
        if status:
            presence["status"] = status
        presence.send()

    def send_message(self, from_jid, to_jid, body, mtype="chat",
                     subject=None, addresses=None, responses=None):
        message = self.Message()
        message["from"] = from_jid
        message["to"] = to_jid
        message["type"] = mtype
        if subject:
            message["subject"] = subject
        if body:
            message["body"] = body
        if addresses:
            ext = self._make_extended_addresses(addresses)
            message.xml.append(ext)
        if responses:
            for element in make_responses(responses):
                message.xml.append(element)
        message.send()

    def send_chat_state(self, to_jid, state, from_jid=None):
        """Send a standalone XEP-0085 chat state notification."""
        message = self.Message()
        message["from"] = from_jid or self.get_service_jid()
        message["to"] = to_jid
        message["type"] = "chat"
        message["chat_state"] = state
        message.send()

    def send_receipt(self, to_jid, from_jid, receipt_id, mtype="chat"):
        """Send an XEP-0184 <received/> delivery acknowledgement."""
        message = self.Message()
        message["to"] = to_jid
        message["from"] = from_jid
        message["type"] = mtype
        message["receipt"] = receipt_id
        message.send()

    @staticmethod
    def _make_extended_addresses(addresses):
        """Build an XEP-0033 ``<addresses>`` element of reply-to entries."""
        from xml.etree import ElementTree as etree
        ext = etree.Element("{%s}addresses" % ADDRESS_NS)
        for jid in addresses:
            address = etree.SubElement(ext, "{%s}address" % ADDRESS_NS)
            address.set("type", "replyto")
            address.set("jid", str(jid))
        return ext

    # ------------------------------------------------------------------
    # Config accessors
    # ------------------------------------------------------------------
    def get_admins(self):
        raw = self.config.get("component", "admins", fallback="")
        return [a.strip() for a in raw.split(",") if a.strip()]

    def is_admin(self, bare_jid):
        return str(bare_jid) in self.get_admins()

    def get_lang_class_for(self, bare_jid=None):
        """Lang class for a user, falling back to the global default."""
        if bare_jid:
            user = account_model.get_user(str(bare_jid))
            if user is not None and user.language:
                return self.lang.get_lang_class(user.language)
        return self.lang.get_lang_class(self.lang.default_lang)

    def get_welcome(self):
        if self.config.has_option("component", "welcome_message"):
            return self.config.get("component", "welcome_message", fallback=None)
        return None

    def get_contact_resource(self):
        return self.config.get("component", "contact_resource", fallback="jmt")

    def get_service_jid(self):
        """The transport's own JID with the configured contact resource."""
        resource = self.get_contact_resource()
        if resource:
            return "%s/%s" % (self.boundjid.bare, resource)
        return str(self.boundjid.bare)

    def set_welcome(self, welcome):
        if welcome:
            self.config.set("component", "welcome_message", welcome)
        else:
            self.config.remove_option("component", "welcome_message")

    # ------------------------------------------------------------------
    def shutdown(self, restart=False):
        if self._intentional_shutdown:
            return
        self._intentional_shutdown = True
        self._restart_flag = restart
        self.feeder.stop()
        self.send_offline_presence()
        self.disconnect()
