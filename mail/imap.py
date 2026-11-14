"""IMAP4 driver (blocking; run via the executor)."""

import imaplib
import logging
import socket
from email import policy
from email.parser import BytesParser

log = logging.getLogger("jmt.mail.imap")


class IMAPAccountDriver:

    def __init__(self, account):
        self.account = account
        self.conn = None
        self.idle_supported = None

    # ------------------------------------------------------------------
    def connect(self, readonly=False):
        acc = self.account
        if acc.ssl:
            conn = imaplib.IMAP4_SSL(str(acc.host), int(acc.port))
        else:
            conn = imaplib.IMAP4(str(acc.host), int(acc.port))
        conn.login(acc.login, acc.password or "")
        mailbox = acc.mailbox or "INBOX"
        # Read-write by default so that ``mark_as_read()``/``\Seen``
        # actually persists; use read-only for passive watchers (IDLE).
        status, data = conn.select(mailbox, readonly=readonly)
        if status != "OK":
            conn.logout()
            raise IOError("Cannot select mailbox %r: %s" % (mailbox, data))
        self.conn = conn
        return self

    def disconnect(self):
        if self.conn is not None:
            try:
                self.conn.logout()
            except Exception:
                pass
            self.conn = None

    def abort(self):
        """Close the underlying socket without waiting for IMAP logout."""
        conn = self.conn
        if conn is None:
            return
        try:
            conn.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            conn.sock.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def get_new_mail_list(self):
        """Return [{id, message}] of unseen messages (headers only)."""
        conn = self.conn
        status, data = conn.search(None, "UNSEEN")
        if status != "OK":
            raise IOError("Cannot search for new mail: %s" % data)
        ids = data[0].split() if data and data[0] else []
        result = []
        for msg_id in ids:
            msg_id = msg_id.decode("ascii", "replace") \
                if isinstance(msg_id, bytes) else str(msg_id)
            result.append({"id": msg_id, "message": None})
        return result

    def get_mail(self, msg_id):
        """Fetch the full RFC822 message for ``msg_id``.

        ``BODY.PEEK`` is used so the ``\\Seen`` flag is only set by the
        explicit ``mark_as_read()`` call, keeping "notified → marked"
        semantics even if processing of the message fails later.
        """
        conn = self.conn
        status, data = conn.fetch(str(msg_id), "(BODY.PEEK[])")
        if status != "OK":
            raise IOError("Cannot fetch mail %s: %s" % (msg_id, data))
        raw = b""
        for part in data:
            if isinstance(part, tuple) and len(part) >= 1:
                raw += part[1]
        return raw

    def get_mail_summary(self, msg_id):
        """Fetch headers (and a few body lines) for ``msg_id``."""
        conn = self.conn
        status, data = conn.fetch(str(msg_id), "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE TO Cc)])")
        if status != "OK":
            raise IOError("Cannot fetch mail summary %s: %s" % (msg_id, data))
        raw = b""
        for part in data:
            if isinstance(part, tuple) and len(part) >= 1:
                raw += part[1]
        return raw

    def mark_as_read(self, msg_id):
        """Add the ``\\Seen`` flag to one message."""
        conn = self.conn
        try:
            conn.store(str(msg_id), "+FLAGS", "\\Seen")
        except Exception as e:
            log.warning("mark_as_read(%s) failed: %s", msg_id, e)

    def mark_all_as_read(self):
        conn = self.conn
        try:
            status, data = conn.search(None, "UNSEEN")
            if status == "OK" and data and data[0]:
                ids = data[0].replace(b" ", b",").decode("ascii", "replace")
                conn.store(ids, "+FLAGS", "\\Seen")
        except Exception as e:
            log.warning("mark_all_as_read failed: %s", e)

    def idle_wait(self, timeout=1740, on_capability=None):
        """Wait for an IMAP server update using RFC 2177 IDLE.

        Returns ``mail`` when the selected mailbox changes, ``timeout`` for
        a heartbeat reconnect, and ``unsupported`` when the server lacks
        the IDLE capability.
        """
        self.connect(readonly=True)
        idling = False
        try:
            self.idle_supported = _has_idle_capability(
                self.conn.capability())
            if on_capability is not None:
                on_capability(self.idle_supported)
            if not self.idle_supported:
                return "unsupported"

            if hasattr(self.conn, "untagged_responses"):
                self.conn.untagged_responses.clear()
            tag = self.conn._new_tag()
            self.conn.send(tag + b" IDLE\r\n")
            idling = True
            self.conn.sock.settimeout(timeout)
            try:
                while True:
                    line = self.conn.readline()
                    if not line:
                        return "mail"
                    if any(marker in line
                           for marker in (b"EXISTS", b"EXPUNGE", b"FLAGS")):
                        return "mail"
            except socket.timeout:
                return "timeout"
        finally:
            try:
                if self.conn is not None and idling:
                    self.conn.send(b"DONE\r\n")
                    self.conn.readline()
            except Exception:
                pass
            finally:
                self.disconnect()

    # ------------------------------------------------------------------
    def get_mailbox_delimiter(self, mailbox):
        conn = self.conn
        try:
            status, data = conn.list(mailbox)
            if status != "OK" or not data:
                return ""
            line = data[0]
            if isinstance(line, bytes):
                line = line.decode("utf-8", "replace")
            idx = line.find('"')
            if idx >= 0:
                parts = line[idx:].split('"')
                if len(parts) >= 3:
                    return parts[1] or ""
            return ""
        except Exception:
            return ""

    def get_mailbox_folders(self, mailbox):
        """Return direct subfolders of ``mailbox`` ("" or "INBOX" supported)."""
        conn = self.conn
        try:
            status, data = conn.list()
            if status != "OK" or not data:
                return []
            if not mailbox:
                mailbox = "INBOX"
            delim = self.get_mailbox_delimiter(mailbox)
            if not delim:
                return []
            prefix = mailbox if mailbox.endswith(delim) else mailbox + delim
            folders = []
            for line in data:
                if isinstance(line, bytes):
                    line = line.decode("utf-8", "replace")
                folder = _parse_list_line(line)
                if folder is None or not folder.startswith(prefix):
                    continue
                sub = folder[len(prefix):]
                if delim in sub:
                    continue
                if sub:
                    folders.append(sub)
            return folders
        except Exception:
            return []


def _parse_list_line(line):
    if "NIL" in line:
        return None
    idx = line.rfind('"')
    if idx < 0:
        return None
    start = line.rfind('"', 0, idx)
    if start < 0:
        return None
    return line[start + 1:idx].replace('\\"', '"')


def _has_idle_capability(capabilities):
    """Handle the different capability return shapes across Python versions."""
    if isinstance(capabilities, bytes):
        return b"IDLE" in capabilities.upper().split()
    if isinstance(capabilities, str):
        return "IDLE" in capabilities.upper().split()
    if isinstance(capabilities, (tuple, list)):
        return any(_has_idle_capability(item) for item in capabilities)
    return False
