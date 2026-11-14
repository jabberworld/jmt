"""POP3 driver (blocking; run via the executor)."""

import logging
import poplib
from email import policy
from email.parser import BytesParser

log = logging.getLogger("jmt.mail.pop3")


class POP3AccountDriver:

    def __init__(self, account):
        self.account = account
        self.conn = None

    # ------------------------------------------------------------------
    def connect(self):
        acc = self.account
        if acc.ssl:
            conn = poplib.POP3_SSL(str(acc.host), int(acc.port))
        else:
            conn = poplib.POP3(str(acc.host), int(acc.port))
        conn.user(acc.login)
        conn.pass_(acc.password or "")
        self.conn = conn
        return self

    def disconnect(self):
        if self.conn is not None:
            try:
                self.conn.quit()
            except Exception:
                pass
            self.conn = None

    # ------------------------------------------------------------------
    def get_new_mail_list(self):
        """Return message numbers together with stable POP3 UIDLs."""
        conn = self.conn
        try:
            _response, lines, _octets = conn.uidl()
        except Exception as e:
            log.warning("UIDL is unavailable: %s", e)
            num = conn.stat()[0]
            return [{"id": str(i), "uidl": None, "message": None}
                    for i in range(1, num + 1)]
        result = []
        for line in lines:
            if isinstance(line, bytes):
                line = line.decode("ascii", "replace")
            parts = str(line).split()
            if len(parts) >= 2:
                result.append({"id": parts[0], "uidl": parts[1],
                               "message": None})
        return result

    def get_mail(self, msg_id):
        resp, lines, _ = self.conn.retr(int(msg_id))
        return b"\r\n".join(lines)

    def get_mail_summary(self, msg_id):
        resp, lines, _ = self.conn.top(int(msg_id), 20)
        return b"\r\n".join(lines)

    def mark_as_read(self, msg_id):
        """POP3 has no per-message read flags; delete on demand instead."""
        pass

    def mark_all_as_read(self):
        pass

    def delete(self, msg_id):
        try:
            self.conn.dele(int(msg_id))
        except Exception as e:
            log.warning("POP3 delete(%s) failed: %s", msg_id, e)
