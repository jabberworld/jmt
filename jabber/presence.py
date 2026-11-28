"""Presence handling: online/offline tracking and auto-subscription."""

import asyncio
import logging

from model import account as model
from model.account import (
    TYPE_SMTP,
    get_accounts,
    get_account_by_id,
    get_account_by_jid,
)
from jabber.gateway import gateway_address

log = logging.getLogger("jmt.jabber.presence")


class PresenceRouter:

    def __init__(self, component):
        self.component = component
        self.lang = component.lang
        self.online_resources = {}

    # ------------------------------------------------------------------
    def is_online(self, bare_jid):
        return str(bare_jid) in self.online_resources

    # ------------------------------------------------------------------
    def handle_available(self, presence):
        bare_from = str(presence["from"].bare)
        if not bare_from:
            return
        to_jid = presence["to"]
        resource = presence["from"].resource or ""
        was_online = bare_from in self.online_resources
        self.online_resources.setdefault(bare_from, set()).add(resource)
        if was_online:
            return
        self._set_accounts_presence(bare_from, "online")
        # Tell the user once about accounts that still need a password.
        self.component.account_manager.notify_missing_passwords(bare_from)
        if hasattr(self.component, "feeder"):
            self.component.feeder.refresh_idle_watchers()
            self.component.feeder.check_user_now(bare_from)
        if to_jid is not None and \
                to_jid.bare == self.component.boundjid.bare:
            self.component.send_presence(
                self.component.get_service_jid(), bare_from,
                ptype="available",
                status=self._accounts_status(bare_from))
        log.info("%s is online", bare_from)

    def _accounts_status(self, user_jid):
        """Return the active account list for the transport presence."""
        accounts = get_accounts(user_jid, enabled=True)
        labels = [model.with_smtp_marker(acc, accounts) for acc in accounts]
        return "\n" + "\n".join(labels)

    def handle_unavailable(self, presence):
        bare_from = str(presence["from"].bare)
        if not bare_from:
            return
        resource = presence["from"].resource or ""
        resources = self.online_resources.get(bare_from)
        if not resources:
            # Never seen online (or already fully offline): nothing to do.
            return
        resources.discard(resource)
        if resources:
            # Another resource of the same user is still online.
            log.debug("%s resource %r went offline; %d resource(s) left",
                      bare_from, resource, len(resources))
            return
        del self.online_resources[bare_from]
        self._set_accounts_presence(bare_from, "offline")
        to_jid = presence["to"]
        if to_jid is not None and \
                to_jid.bare == self.component.boundjid.bare:
            self.component.send_presence(
                self.component.get_service_jid(), bare_from,
                ptype="unavailable")
        log.info("%s is offline", bare_from)

    # ------------------------------------------------------------------
    def _set_accounts_presence(self, user_jid, user_status):
        contact_status = {}
        for acc in get_accounts(user_jid):
            if acc.type in ("imap", "pop3", "smtp"):
                if user_status == "offline" or not acc.enabled:
                    if getattr(acc, "status", "offline") != "offline":
                        acc.set_status("offline")
                else:
                    if getattr(acc, "status", "offline") == "offline":
                        # "Only emails received while connected" per session.
                        if acc.type in ("imap", "pop3"):
                            acc.first_check = 1
                        acc.set_status("online")
                contact_presence_type = "unavailable" \
                    if user_status == "offline" \
                    else "available"
                for legacy in model.get_legacy_jids_for_account(acc.id):
                    contact_jid = legacy.jid.split("/", 1)[0]
                    # An address shared by several accounts gets one
                    # presence, independent of account enablement.
                    if contact_status.get(contact_jid) != "available":
                        contact_status[contact_jid] = contact_presence_type

        for contact_jid, contact_presence_type in contact_status.items():
            self.component.send_presence(
                contact_jid, user_jid, ptype=contact_presence_type)

    def _remember_gateway_contact(self, user_jid, to_jid):
        """Persist a manually subscribed gateway contact for presence."""
        address = gateway_address(to_jid)
        if address is None:
            return
        contact_jid = str(to_jid).split("/", 1)[0]

        # A contact may already have been learned from an IMAP delivery or
        # subscribed by another account belonging to the same user.
        for legacy in model.get_legacy_jids(contact_jid):
            account = get_account_by_id(legacy.account_id)
            if account is not None and account.user_jid == user_jid:
                return

        candidates = get_accounts(
            user_jid, account_type=TYPE_SMTP, enabled=True,
            default_account=True)
        if not candidates:
            candidates = get_accounts(
                user_jid, account_type=TYPE_SMTP, enabled=True)
        if not candidates:
            candidates = [account for account in get_accounts(
                user_jid, enabled=True)
                if account.type in ("imap", "pop3")]
        if candidates:
            model.add_legacy_jid(candidates[0].id, address, contact_jid)

    # ------------------------------------------------------------------
    def handle_subscribe(self, presence):
        """Auto-approve any subscription request to an account."""
        from_jid = presence["from"]
        to_jid = presence["to"]
        if to_jid.bare == self.component.boundjid.bare:
            bare = str(self.component.boundjid.bare)
            self.component.send_presence(
                bare, str(from_jid.bare), ptype="subscribed")
            self.component.send_presence(
                bare, str(from_jid.bare), ptype="subscribe")
            self.component.send_presence(
                self.component.get_service_jid(), str(from_jid.bare),
                ptype="available")
            return
        acc = get_account_by_jid(to_jid, str(from_jid.bare))
        if acc is None and gateway_address(to_jid) is None:
            return
        if acc is None:
            self._remember_gateway_contact(str(from_jid.bare), to_jid)
            contact_jid = str(to_jid).split("/", 1)[0]
            self.component.send_presence(
                contact_jid, str(from_jid.bare), ptype="subscribed")
            self.component.send_presence(
                contact_jid, str(from_jid.bare), ptype="subscribe")
            self.component.send_presence(
                contact_jid, str(from_jid.bare), ptype="available")
            return
        self.component.send_presence(
            acc.jid, str(from_jid.bare), ptype="subscribed")
        user = model.get_user(str(from_jid.bare))
        if user is not None:
            log.info("Auto-subscribed account %s to %s", acc.jid,
                     from_jid.bare)

    def handle_unsubscribe(self, presence):
        from_jid = presence["from"]
        to_jid = presence["to"]
        acc = get_account_by_jid(to_jid, str(from_jid.bare))
        if acc is None and gateway_address(to_jid) is None:
            return
        if acc is None:
            self._remember_gateway_contact(str(from_jid.bare), to_jid)
            contact_jid = str(to_jid).split("/", 1)[0]
            self.component.send_presence(
                contact_jid, str(from_jid.bare), ptype="unsubscribed")
            return
        self.component.send_presence(
            acc.jid, str(from_jid.bare), ptype="unsubscribed")

    def handle_subscribed(self, presence):
        """The account's subscription was accepted by the user."""
        pass

    def handle_unsubscribed(self, presence):
        pass

    def handle_probe(self, presence):
        from_jid = presence["from"]
        to_jid = presence["to"]
        acc = get_account_by_jid(to_jid, str(from_jid.bare))
        if acc is None and gateway_address(to_jid) is not None:
            self._remember_gateway_contact(str(from_jid.bare), to_jid)
            contact_jid = str(to_jid).split("/", 1)[0]
            self.component.send_presence(
                contact_jid, str(from_jid.bare), ptype="available")
            return
        if acc is None:
            return
        lang_class = self.component.get_lang_class_for(str(from_jid.bare))
        if not acc.enabled:
            self.component.send_presence(
                acc.jid, str(from_jid.bare), ptype="available",
                show="xa", status=lang_class.account_disabled)
            return
        if acc.error:
            self.component.send_presence(
                acc.jid, str(from_jid.bare), ptype="available",
                show="dnd", status=lang_class.account_error)
            return
        status_msg = acc.get_status_msg(lang_class)
        self.component.send_presence(
            acc.jid, str(from_jid.bare), ptype="available",
            show=None, status=status_msg)
