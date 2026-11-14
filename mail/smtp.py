"""SMTP driver (blocking; run via the executor)."""

import logging
import smtplib
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid

log = logging.getLogger("jmt.mail.smtp")


class SMTPAccountDriver:

    def __init__(self, account):
        self.account = account
        self.conn = None

    # ------------------------------------------------------------------
    def connect(self):
        acc = self.account
        self.conn = self._open()
        login = getattr(acc, "login", None)
        if login and login != "":
            try:
                self.conn.login(login, acc.password or "")
            except smtplib.SMTPAuthenticationError:
                self.disconnect()
                raise
        return self

    def _open(self):
        acc = self.account
        if acc.ssl:
            return smtplib.SMTP_SSL(str(acc.host), int(acc.port), timeout=30)
        conn = smtplib.SMTP(str(acc.host), int(acc.port), timeout=30)
        if getattr(acc, "tls", False):
            conn.ehlo()
            if not conn.has_extn("starttls"):
                conn.quit()
                raise IOError("Server does not support STARTTLS")
            conn.starttls()
            conn.ehlo()
        return conn

    def disconnect(self):
        if self.conn is not None:
            try:
                self.conn.quit()
            except Exception:
                pass
            self.conn = None

    # ------------------------------------------------------------------
    def send_mail(self, from_addr, to_addrs, subject, body):
        """Send a plain-text email; returns True on success."""
        if not isinstance(to_addrs, (list, tuple)):
            to_addrs = [to_addrs]
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = from_addr
        msg["To"] = ", ".join(to_addrs)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid()
        try:
            conn = self.conn if self.conn is not None else self._open()
            login = getattr(self.account, "login", None)
            if login and login != "":
                conn.login(login, self.account.password or "")
            conn.sendmail(from_addr, list(to_addrs), msg.as_string())
            return True
        finally:
            if self.conn is None:
                try:
                    conn.quit()
                except Exception:
                    pass