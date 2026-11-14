"""Account model, validation and registration field metadata.

This mirrors ``jcl/model/account.py`` and ``jmc/model/account.py`` from the
original transport but maps onto the discriminated single-table SQLite
schema defined in :mod:`model.db`.
"""

import re
from datetime import datetime, timezone

import crypto
from model import db

# ---------------------------------------------------------------------------
# Status / action constants
# ---------------------------------------------------------------------------
OFFLINE = "offline"
ONLINE = "online"
CHAT = "chat"
AWAY = "away"
XA = "xa"
DND = "dnd"

DO_NOTHING = 0
DIGEST = 1
RETRIEVE = 2

# Account types
TYPE_IMAP = "imap"
TYPE_POP3 = "pop3"
TYPE_SMTP = "smtp"
TYPE_GLOBAL_SMTP = "globalsmtp"

MAIL_TYPES = (TYPE_IMAP, TYPE_POP3)
SMTP_TYPES = (TYPE_SMTP, TYPE_GLOBAL_SMTP)
ALL_TYPES = (TYPE_IMAP, TYPE_POP3, TYPE_SMTP, TYPE_GLOBAL_SMTP)

_USED_KEYWORDS = frozenset(("type",))


# ---------------------------------------------------------------------------
# Session (in-memory) passwords
# ---------------------------------------------------------------------------
_SESSION_PASSWORDS = {}


def set_session_password(account_id, password):
    """Remember a password for this process only (never persisted)."""
    _SESSION_PASSWORDS[account_id] = password


def get_session_password(account_id):
    return _SESSION_PASSWORDS.get(account_id)


def clear_session_password(account_id):
    _SESSION_PASSWORDS.pop(account_id, None)


def needs_session_password(account):
    """Whether the 'pass' menu should offer this account.

    True when the account does not store the password on the server, or
    when storage is enabled but no password has been stored yet.
    """
    if not account.store_password:
        return True
    return account._data.get("password") in (None, "")


def accounts_needing_session_password(bare_user_jid):
    return [acc for acc in get_accounts(bare_user_jid)
            if needs_session_password(acc)]


def accounts_without_password(bare_user_jid):
    """Accounts the transport currently has no password for."""
    return [acc for acc in get_accounts(bare_user_jid) if not acc.password]


# ---------------------------------------------------------------------------
# Field errors
# ---------------------------------------------------------------------------
class FieldError(Exception):
    """Error raised when an error exists on a data form field."""

    def __init__(self, field, lang_class=None, message=None, detailed_message=None):
        Exception.__init__(self)
        self.field = field
        self.lang_class = lang_class
        self.message = message
        self.detailed_message = detailed_message

    def __str__(self):
        if self.detailed_message is not None:
            full = self.detailed_message
        elif self.message is not None:
            full = str(self.message)
        else:
            full = ""
        if self.lang_class is not None:
            template = getattr(self.lang_class, "field_error")
            return template % (str(self.field), full)
        return "Error with '%s' field: %s" % (str(self.field), full)


class MandatoryFieldError(FieldError):
    def __init__(self, field, lang_class=None):
        message = getattr(lang_class, "mandatory_field", "required field") \
            if lang_class else "required field"
        FieldError.__init__(self, field, lang_class=lang_class, message=message)


class NotWellFormedFieldError(FieldError):
    def __init__(self, field, lang_class=None, detailed_message=None):
        message = getattr(lang_class, "not_well_formed_field",
                          "not well formed field") if lang_class else None
        FieldError.__init__(self, field, lang_class=lang_class, message=message,
                            detailed_message=detailed_message)


# ---------------------------------------------------------------------------
# Field (post) processing functions  (value, default_func, bare_from_jid)
# ---------------------------------------------------------------------------
def default_post_func(field_value, default_func, bare_from_jid):
    if field_value is None or str(field_value) == "":
        return default_func(bare_from_jid)
    return field_value


_EMAIL_RE = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+$")


def is_valid_email(value):
    """Return whether ``value`` is a basic single email address."""
    if value is None:
        return False
    value = str(value).strip()
    return bool(value and _EMAIL_RE.fullmatch(value))


def email_post_func(field_value, default_func, bare_from_jid):
    """Keep a sender address only when it has a basic email shape."""
    value = default_post_func(field_value, default_func, bare_from_jid)
    if value is None or str(value).strip() == "":
        return ""
    value = str(value).strip()
    return value if is_valid_email(value) else ""


def boolean_post_func(field_value, default_func, bare_from_jid):
    if field_value is None or str(field_value) == "":
        return default_func(bare_from_jid)
    if isinstance(field_value, bool):
        return field_value
    value = str(field_value).lower()
    return value in ("true", "1", "on", "yes", "y")


def int_post_func(field_value, default_func, bare_from_jid, lang_class=None):
    if field_value is None or str(field_value) == "":
        return int(default_func(bare_from_jid))
    try:
        return int(field_value)
    except (TypeError, ValueError):
        raise FieldError("port", lang_class=lang_class,
                         message=getattr(lang_class, "not_a_number",
                                         "field must be a number") if lang_class
                         else "field must be a number")


def port_post_func(field_value, default_func, bare_from_jid,
                   lang_class=None):
    value = int_post_func(field_value, default_func, bare_from_jid,
                          lang_class=lang_class)
    if value < 1 or value > 65535:
        raise FieldError(
            "port", lang_class=lang_class,
            message=getattr(
                lang_class, "port_range",
                "value must be between 1 and 65535") if lang_class
            else "value must be between 1 and 65535")
    return value


def mandatory_field(field_name, field_value):
    if field_value is None or str(field_value) == "":
        raise MandatoryFieldError(field_name)
    return field_value


def no_whitespace_field(field_name, field_value):
    if re.compile(r"\s").search(str(field_value)) is not None:
        raise FieldError(field_name,
                         message="There must be no whitespace in field")
    return field_value


_INVALID_ACCOUNT_NAME_RE = re.compile(r"[\s/@%:\\\"'<>&\x00-\x1f\x7f]")


def validate_account_name(name, lang_class=None):
    """Validate an account name used as a disco node / identifier.

    Raises :class:`FieldError` on the ``name`` field when the value would
    break node addressing (spaces) or collide with gateway decoding
    (``@``, ``%``).  Returns the trimmed name on success.
    """
    name = str(name or "").strip()
    if not name:
        raise FieldError("name", lang_class=lang_class,
                         message=getattr(lang_class, "mandatory_field",
                                         "required field"))
    if _INVALID_ACCOUNT_NAME_RE.search(name) is not None:
        message = getattr(
            lang_class, "account_name_invalid",
            "Invalid account name (no spaces, or '/', '@', '%' characters)")
        raise FieldError("name", lang_class=lang_class, message=message)
    return name


def get_sending_smtp(accounts):
    """Return the SMTP account currently used for sending, or None.

    Follows the same selection as the outbound mail path: the explicitly
    marked ``default_account``, otherwise the first SMTP account.
    """
    smtp_accounts = [acc for acc in accounts if acc.type == TYPE_SMTP]
    for acc in smtp_accounts:
        if getattr(acc, "default_account", False):
            return acc
    return smtp_accounts[0] if smtp_accounts else None


def with_smtp_marker(account, accounts):
    """Label prefixed with ``* `` when it is the account used for sending."""
    sending = get_sending_smtp(accounts)
    if sending is not None and account.id == sending.id:
        return "* " + account.get_label()
    return account.get_label()


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
def get_user(bare_from_jid):
    conn = db.conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE jid = ?", (bare_from_jid,)).fetchone()
        return User(row) if row is not None else None
    finally:
        conn.close()


def get_or_create_user(bare_from_jid):
    conn = db.conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE jid = ?", (bare_from_jid,)).fetchone()
        if row is None:
            cur = conn.execute("INSERT INTO users(jid) VALUES (?)",
                               (bare_from_jid,))
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?",
                               (cur.lastrowid,)).fetchone()
        return User(row)
    finally:
        conn.close()


def get_all_users(limit=None):
    conn = db.conn()
    try:
        sql = "SELECT * FROM users"
        if limit is not None:
            sql += " LIMIT %d" % int(limit)
        return [User(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def delete_user(bare_from_jid):
    conn = db.conn()
    try:
        conn.execute("DELETE FROM users WHERE jid = ?", (bare_from_jid,))
        conn.commit()
    finally:
        conn.close()


def _account_row_to_obj(row):
    return Account(row)


def get_account(bare_user_jid, name, account_type=None):
    """Return one account for a user identified by name."""
    conn = db.conn()
    try:
        sql = ("SELECT a.*, u.jid AS user_jid FROM accounts a "
               "JOIN users u ON u.id = a.user_id "
               "WHERE u.jid = ? AND a.name = ?")
        params = [bare_user_jid, name]
        if account_type is not None:
            sql += " AND a.type = ?"
            params.append(account_type)
        row = conn.execute(sql, params).fetchone()
        return _account_row_to_obj(row) if row is not None else None
    finally:
        conn.close()


def get_account_by_id(account_id):
    conn = db.conn()
    try:
        row = conn.execute(
            "SELECT a.*, u.jid AS user_jid FROM accounts a "
            "JOIN users u ON u.id = a.user_id WHERE a.id = ?",
            (account_id,)).fetchone()
        return _account_row_to_obj(row) if row is not None else None
    finally:
        conn.close()


def get_account_by_jid(account_jid, bare_user_jid=None):
    """Find an account by its component JID (``name@transport``)."""
    conn = db.conn()
    try:
        sql = "SELECT a.*, u.jid AS user_jid FROM accounts a JOIN users u ON u.id = a.user_id WHERE a.jid = ?"
        params = [str(account_jid)]
        if bare_user_jid is not None:
            sql += " AND u.jid = ?"
            params.append(bare_user_jid)
        row = conn.execute(sql, params).fetchone()
        return _account_row_to_obj(row) if row is not None else None
    finally:
        conn.close()


def get_accounts(bare_user_jid, account_type=None, enabled=None,
                 default_account=None):
    conn = db.conn()
    try:
        sql = ("SELECT a.*, u.jid AS user_jid FROM accounts a "
               "JOIN users u ON u.id = a.user_id WHERE u.jid = ?")
        params = [bare_user_jid]
        if account_type is not None:
            sql += " AND a.type = ?"
            params.append(account_type)
        if enabled is not None:
            sql += " AND a.enabled = ?"
            params.append(1 if enabled else 0)
        if default_account is not None:
            sql += " AND a.default_account = ?"
            params.append(1 if default_account else 0)
        sql += " ORDER BY a.name"
        return [_account_row_to_obj(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_all_accounts(account_type=None, enabled=None, online=None):
    conn = db.conn()
    try:
        sql = ("SELECT a.*, u.jid AS user_jid FROM accounts a "
               "JOIN users u ON u.id = a.user_id WHERE 1=1")
        params = []
        if account_type is not None:
            if isinstance(account_type, (tuple, list)):
                sql += " AND a.type IN (%s)" % ",".join("?" * len(account_type))
                params.extend(account_type)
            else:
                sql += " AND a.type = ?"
                params.append(account_type)
        if enabled is not None:
            sql += " AND a.enabled = ?"
            params.append(1 if enabled else 0)
        if online is not None:
            if online:
                sql += " AND a.status != ?"
            else:
                sql += " AND a.status = ?"
            params.append(OFFLINE)
        sql += " ORDER BY a.id"
        return [_account_row_to_obj(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def get_accounts_count(bare_user_jid):
    conn = db.conn()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM accounts a JOIN users u ON u.id = a.user_id "
            "WHERE u.jid = ?", (bare_user_jid,)).fetchone()
        return row["n"] if row else 0
    finally:
        conn.close()


def get_all_accounts_count(account_type=None, enabled=None, online=None):
    conn = db.conn()
    try:
        sql = "SELECT COUNT(*) AS n FROM accounts a WHERE 1=1"
        params = []
        if account_type is not None:
            sql += " AND a.type = ?"
            params.append(account_type)
        if enabled is not None:
            sql += " AND a.enabled = ?"
            params.append(1 if enabled else 0)
        if online is not None:
            if online:
                sql += " AND a.status != ?"
            else:
                sql += " AND a.status = ?"
            params.append(OFFLINE)
        row = conn.execute(sql, params).fetchone()
        return row["n"] if row else 0
    finally:
        conn.close()


def create_account(user_id, account_type, name, jid):
    conn = db.conn()
    try:
        cur = conn.execute(
            "INSERT INTO accounts(user_id, type, name, jid, lastlogin) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, account_type, name, jid,
             datetime.now(timezone.utc).isoformat()))
        conn.commit()
        return get_account_by_id(cur.lastrowid)
    finally:
        conn.close()


def count_plaintext_passwords():
    """Number of stored passwords that are not yet encrypted.

    Already-encrypted tokens (prefixed with ``#1:``) are not counted so a
    fully migrated database reports zero and no backup is made on restart.
    """
    if not crypto.is_enabled():
        return 0
    conn = db.conn()
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM accounts WHERE password IS NOT NULL "
            "AND password != '' AND instr(password, ?) != 1",
            (crypto.PREFIX,)).fetchone()[0]
    finally:
        conn.close()


def migrate_passwords():
    """Encrypt any still-plaintext stored passwords (idempotent).

    Returns the number of rows updated.
    """
    if not crypto.is_enabled():
        return 0
    conn = db.conn()
    try:
        rows = conn.execute(
            "SELECT id, password FROM accounts WHERE password IS NOT NULL "
            "AND password != ''").fetchall()
        changed = 0
        for row in rows:
            raw = row["password"]
            if raw.startswith(crypto.PREFIX):
                continue
            encrypted = crypto.encrypt(raw)
            if encrypted == raw:
                continue
            conn.execute("UPDATE accounts SET password = ? WHERE id = ?",
                         (encrypted, row["id"]))
            changed += 1
        if changed:
            conn.commit()
        return changed
    finally:
        conn.close()


class User:
    """A registered Jabber user."""

    def __init__(self, row):
        self.id = row["id"]
        self.jid = row["jid"]
        self.has_received_motd = bool(row["has_received_motd"])
        self.language = row["language"] if "language" in row.keys() else None

    def set_language(self, language):
        language = (language or "").strip().lower() or None
        conn = db.conn()
        try:
            conn.execute("UPDATE users SET language = ? WHERE id = ?",
                         (language, self.id))
            conn.commit()
        finally:
            conn.close()
        self.language = language

    def set_has_received_motd(self, value):
        conn = db.conn()
        try:
            conn.execute("UPDATE users SET has_received_motd = ? WHERE id = ?",
                         (1 if value else 0, self.id))
            conn.commit()
        finally:
            conn.close()
        self.has_received_motd = value

    def destroy(self):
        conn = db.conn()
        try:
            conn.execute("DELETE FROM users WHERE id = ?", (self.id,))
            conn.commit()
        finally:
            conn.close()

    def __repr__(self):
        return "<User %s>" % self.jid


class Account:
    """A mail/SMTP account row (snapshot) with write-through helpers."""

    TYPE_NAME = {"imap": "IMAP", "pop3": "POP3", "smtp": "SMTP",
                 "globalsmtp": "GlobalSMTP"}

    # Kept in sync with the DB schema in db.py (do not rely blindly on
    # keyword visibility: 'type', 'ssl', 'tls' are not Python keywords).
    FIELDS = ("id", "user_id", "type", "name", "jid", "status", "error",
              "enabled", "lastlogin", "chat_action", "online_action",
              "away_action", "xa_action", "dnd_action", "offline_action",
              "login", "password", "host", "port", "ssl", "interval",
              "store_password", "live_email_only", "lastcheck",
              "mail_processing",
              "waiting_password_reply", "first_check", "mailbox",
              "delimiter", "nb_mail", "lastmail", "tls", "default_from",
              "default_account", "user_jid")

    INT_FIELDS = frozenset((
        "chat_action", "online_action", "away_action", "xa_action",
        "dnd_action", "offline_action", "port", "interval", "lastcheck",
        "nb_mail", "lastmail"))
    BOOL_FIELDS = frozenset((
        "enabled", "ssl", "store_password", "live_email_only",
        "waiting_password_reply", "first_check", "tls", "default_account"))

    def __init__(self, row):
        self._data = {}
        for field in self.FIELDS:
            if field in row.keys():
                self._data[field] = row[field]
        # Normalize ints/bools
        for f in self.INT_FIELDS:
            if f in self._data and self._data[f] is not None:
                self._data[f] = int(self._data[f])
        for f in self.BOOL_FIELDS:
            if f in self._data and self._data[f] is not None:
                self._data[f] = bool(int(self._data[f]))

    def __getattr__(self, name):
        try:
            return self.__dict__["_data"][name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        if name.startswith("_") or name not in Account.FIELDS:
            object.__setattr__(self, name, value)
        else:
            self._data[name] = value

    def __repr__(self):
        return "<%s %s (%s)>" % (self.type.upper() if self.type else "?",
                                 self.name, self.user_jid)

    # ------------------------------------------------------------------
    @property
    def password(self):
        """Password effective for the current process.

        An in-memory session password (set via the 'pass' command) takes
        precedence; otherwise the stored password is transparently decrypted
        for the mail drivers.  The raw ``_data["password"]`` keeps the
        encrypted token (or legacy plaintext); saving therefore never
        downgrades the ciphertext.
        """
        session = _SESSION_PASSWORDS.get(self._data.get("id"))
        if session not in (None, ""):
            return session
        raw = self._data.get("password")
        if raw in (None, ""):
            return raw
        return crypto.decrypt(raw)

    # ------------------------------------------------------------------
    def get_type_name(self):
        return Account.TYPE_NAME.get(self.type, self.type)

    def get_label(self):
        return "%s (%s): %s" % (self.name, self.get_type_name(),
                                self.login or "")

    def is_mail_account(self):
        return self.type in MAIL_TYPES

    def is_smtp_account(self):
        return self.type in SMTP_TYPES

    def get_long_name(self):
        return self.name

    def get_default_status_msg(self):
        if self.is_mail_account():
            return "%s://%s@%s:%s" % (self.type_name_lower(), self.login,
                                      self.host, self.port)
        return "%s://%s@%s:%s" % (self.type_name_lower(), self.login or "",
                                  self.host, self.port)

    def type_name_lower(self):
        return {"imap": "imap", "imaps": "imaps", "pop3": "pop3",
                "pop3s": "pop3s", "smtp": "smtp", "smtps": "smtps",
                "globalsmtp": "smtp"}.get(self.get_type(), self.type)

    def get_type(self):
        if self.type == TYPE_IMAP:
            return "imaps" if self.ssl else "imap"
        if self.type == TYPE_POP3:
            return "pop3s" if self.ssl else "pop3"
        if self.type in (TYPE_SMTP, TYPE_GLOBAL_SMTP):
            return "smtps" if self.ssl else "smtp"
        return self.type

    def get_status(self):
        return self._data.get("status", OFFLINE)

    def set_status(self, status):
        if status not in (OFFLINE, ONLINE, CHAT, AWAY, XA, DND):
            raise ValueError("Unknown status: %s" % status)
        self._data["status"] = status
        self.save()

    # Map from jabber presence show values to the stored status
    def get_status_msg(self, lang_class=None):
        mapping = {
            ONLINE: self.get_default_status_msg(),
            CHAT: self.get_default_status_msg(),
            AWAY: self.get_default_status_msg(),
            XA: lang_class.account_disabled if lang_class
            else "This account is disabled",
            DND: lang_class.account_error if lang_class
            else "This account has an error",
            OFFLINE: self.get_default_status_msg(),
        }
        return mapping.get(self.status, self.name)

    def get_action(self):
        mapping = {
            ONLINE: self.online_action,
            CHAT: self.chat_action,
            AWAY: self.away_action,
            XA: self.xa_action,
            DND: self.dnd_action,
            OFFLINE: self.offline_action,
        }
        return mapping.get(self.status, DO_NOTHING)

    def save(self):
        conn = db.conn()
        try:
            sets = []
            params = []
            for field in self.FIELDS:
                if field in ("id", "user_id", "user_jid"):
                    continue
                if field in self._data:
                    value = self._data[field]
                    sets.append("%s = ?" % field)
                    params.append(value)
            params.append(self.id)
            conn.execute("UPDATE accounts SET %s WHERE id = ?" % ", ".join(sets),
                         params)
            conn.commit()
        finally:
            conn.close()

    def refresh(self):
        fresh = get_account_by_id(self.id)
        if fresh is not None:
            self._data = fresh._data

    def destroy(self):
        conn = db.conn()
        try:
            conn.execute("DELETE FROM accounts WHERE id = ?", (self.id,))
            conn.commit()
        finally:
            conn.close()


class LegacyJID:
    def __init__(self, row):
        self.id = row["id"]
        self.legacy_address = row["legacy_address"]
        self.jid = row["jid"]
        self.account_id = row["account_id"]

    def destroy(self):
        conn = db.conn()
        try:
            conn.execute("DELETE FROM legacy_jids WHERE id = ?", (self.id,))
            conn.commit()
        finally:
            conn.close()

    def __repr__(self):
        return "<LegacyJID %s -> %s>" % (self.jid, self.legacy_address)


def add_legacy_jid(account_id, legacy_address, jid):
    conn = db.conn()
    try:
        cur = conn.execute(
            "INSERT INTO legacy_jids(legacy_address, jid, account_id) "
            "VALUES (?, ?, ?)", (legacy_address, str(jid), account_id))
        conn.commit()
        row = conn.execute("SELECT * FROM legacy_jids WHERE id = ?",
                           (cur.lastrowid,)).fetchone()
        return LegacyJID(row)
    finally:
        conn.close()


def get_legacy_jid(account_id, legacy_address):
    conn = db.conn()
    try:
        row = conn.execute(
            "SELECT * FROM legacy_jids WHERE account_id = ? "
            "AND legacy_address = ? LIMIT 1",
            (account_id, legacy_address)).fetchone()
        return LegacyJID(row) if row is not None else None
    finally:
        conn.close()


def get_legacy_jids_for_account(account_id):
    conn = db.conn()
    try:
        rows = conn.execute(
            "SELECT * FROM legacy_jids WHERE account_id = ?",
            (account_id,)).fetchall()
        return [LegacyJID(row) for row in rows]
    finally:
        conn.close()


def get_pop3_seen_uidls(account_id):
    conn = db.conn()
    try:
        rows = conn.execute(
            "SELECT uidl FROM pop3_seen WHERE account_id = ?",
            (account_id,)).fetchall()
        return {row["uidl"] for row in rows}
    finally:
        conn.close()


def add_pop3_seen_uidls(account_id, uidls):
    uidls = [str(uidl) for uidl in uidls if uidl]
    if not uidls:
        return
    conn = db.conn()
    try:
        now = int(datetime.now(timezone.utc).timestamp())
        conn.executemany(
            "INSERT OR IGNORE INTO pop3_seen(account_id, uidl, seen_at) "
            "VALUES (?, ?, ?)",
            [(account_id, uidl, now) for uidl in set(uidls)])
        conn.commit()
    finally:
        conn.close()


def get_legacy_jids(bare_to_jid):
    conn = db.conn()
    try:
        rows = conn.execute(
            "SELECT l.* FROM legacy_jids l WHERE l.jid = ?",
            (bare_to_jid,)).fetchall()
        return [LegacyJID(row) for row in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Registration field metadata
# ---------------------------------------------------------------------------
def _default_account_default_func(bare_from_jid):
    accounts = get_accounts(bare_from_jid, account_type=TYPE_SMTP,
                            default_account=True)
    return 0 if accounts else 1    # first SMTP account becomes default


def _default_account_post_func(field_value, default_func, bare_from_jid,
                               lang_class=None):
    already_default = bool(get_accounts(bare_from_jid,
                                        account_type=TYPE_SMTP,
                                        default_account=True))
    bool_value = boolean_post_func(field_value, default_func, bare_from_jid)
    if bool_value:
        if already_default:
            conn = db.conn()
            try:
                conn.execute(
                    "UPDATE accounts SET default_account = 0 WHERE user_id = "
                    "(SELECT id FROM users WHERE jid = ?) AND type = ?",
                    (bare_from_jid, TYPE_SMTP))
                conn.commit()
            finally:
                conn.close()
        return 1
    else:
        if not already_default:
            return 1
        return 0


MAIL_COMMON_FIELDS = [
    ("login", "text-single", None,
     lambda v, d, j: no_whitespace_field("login", mandatory_field("login", v)),
     lambda bare_from_jid: ""),
    ("password", "text-private", None,
     lambda v, d, j: None if v in (None, "") else str(v),
     lambda bare_from_jid: ""),
    ("host", "text-single", None,
     lambda v, d, j: no_whitespace_field("host", mandatory_field("host", v)),
     lambda bare_from_jid: ""),
    ("port", "text-single", None, port_post_func,
     lambda bare_from_jid: 110),
    ("ssl", "boolean", None, boolean_post_func,
     lambda bare_from_jid: True),
    ("store_password", "boolean", None, boolean_post_func,
     lambda bare_from_jid: True),
    ("live_email_only", "boolean", None, boolean_post_func,
     lambda bare_from_jid: False),
    ("interval", "text-single", None, int_post_func,
     lambda bare_from_jid: 1),
    ("enabled", "boolean", None, boolean_post_func,
     lambda bare_from_jid: True),
]


def get_presence_actions_fields(account_type):
    if account_type in MAIL_TYPES:
        options = (DO_NOTHING, DIGEST, RETRIEVE)
        defaults = {
            "chat_action": RETRIEVE, "online_action": RETRIEVE,
            "away_action": DIGEST, "xa_action": DIGEST,
            "dnd_action": DIGEST, "offline_action": DO_NOTHING,
        }
    else:
        options = (DO_NOTHING,)
        defaults = {f: DO_NOTHING for f in (
            "chat_action", "online_action", "away_action", "xa_action",
            "dnd_action", "offline_action")}
    return {
        field: (options, defaults[field]) for field in (
            "chat_action", "online_action", "away_action", "xa_action",
            "dnd_action", "offline_action")
    }


def _is_action_possible(field, action, options):
    try:
        value = int(action)
    except (TypeError, ValueError):
        return None
    return value if value in options else None


def get_presence_action_fields(account_type):
    """Return (name, type, options, post_func, default_func) tuples."""
    action_fields = get_presence_actions_fields(account_type)
    result = []
    for field, (options, default) in action_fields.items():
        result.append((
            field, "list-single", [str(o) for o in options],
            lambda v, d, j, opts=options, fname=field, dv=default:
                _coerce_action(v, dv, opts, fname),
            lambda bare_jid, dv=default: dv))
    return result


def _coerce_action(value, default, options, field):
    if value in (None, ""):
        return default
    result = _is_action_possible(field, value, options)
    return default if result is None else result


def _coerce_mail_processing(value, default):
    value = str(value or "").lower()
    return value if value in ("all", "per_email") else default


def get_register_fields(account_type, defaults=None):
    """Return the list of (name, type, opts, post_func, default_func)."""
    defaults = defaults or {}
    if account_type in MAIL_TYPES:
        fields = list(MAIL_COMMON_FIELDS)
        # port default depends on protocol
        default_port = {"pop3": 995, "imap": 993}[account_type]
        fields[0] = (
            "login", "text-single", None,
            lambda v, d, j: no_whitespace_field(
                "login", mandatory_field("login", v)),
            lambda bare_from_jid: defaults.get("login", ""))
        fields[1] = (
            "password", "text-private", None,
            lambda v, d, j: None if v in (None, "") else str(v),
            lambda bare_from_jid: defaults.get("password", ""))
        fields[2] = (
            "host", "text-single", None,
            lambda v, d, j: no_whitespace_field(
                "host", mandatory_field("host", v)),
            lambda bare_from_jid: defaults.get("host", ""))
        fields[3] = (
            "port", "text-single", None, port_post_func,
            lambda bare_from_jid, dp=default_port:
            defaults.get("port", dp))
        fields[4] = (
            "ssl", "boolean", None, boolean_post_func,
            lambda bare_from_jid: defaults.get("ssl", True))
        fields[5] = (
            "store_password", "boolean", None, boolean_post_func,
            lambda bare_from_jid: defaults.get("store_password", True))
        fields[7] = (
            "interval", "text-single", None, int_post_func,
            lambda bare_from_jid: defaults.get("interval", 1))
        fields.append((
            "mail_processing", "list-single", ["all", "per_email"],
            lambda v, d, j: _coerce_mail_processing(
                v, d(j)),
            lambda bare_from_jid:
            defaults.get("mail_processing", "per_email")))
        if account_type == TYPE_IMAP:
            fields.append(("mailbox", "text-single", None,
                           lambda v, d, j: default_post_func(v, d, j),
                           lambda bare_from_jid:
                           defaults.get("mailbox", "INBOX")))
        fields.extend(get_presence_action_fields(account_type))
        return fields
    if account_type == TYPE_SMTP:
        return _get_smtp_register_fields(defaults)
    if account_type == TYPE_GLOBAL_SMTP:
        return [
            ("default_account", "boolean", None,
             _default_account_post_func, _default_account_default_func),
            ("default_from", "text-single", None,
             lambda v, d, j: mandatory_field("default_from", v),
             lambda bare_from_jid: ""),
        ]
    return []


def _get_smtp_register_fields(defaults):
    d = defaults

    encryption = str(d.get("encryption", "starttls")).lower()
    if encryption not in ("off", "tls", "starttls"):
        encryption = "starttls"
    default_ssl = encryption == "tls"
    default_tls = encryption == "starttls"
    default_port = {"off": 25, "tls": 465, "starttls": 587}[encryption]

    def password_post_func(v, default_func, bare_from_jid):
        if v in (None, ""):
            return None
        return str(v)

    return [
        ("default_account", "boolean", None,
         _default_account_post_func, _default_account_default_func),
        ("default_from", "text-single", None,
         email_post_func,
         lambda bare_from_jid: d.get("default_from", "")),
        ("login", "text-single", None,
         lambda v, d2, j: default_post_func(v, d2, j),
         lambda bare_from_jid: d.get("login", "")),
        ("password", "text-private", None, password_post_func,
         lambda bare_from_jid: d.get("password", "")),
        ("host", "text-single", None,
         lambda v, d2, j: mandatory_field("host", v),
         lambda bare_from_jid: d.get("host", "")),
         ("port", "text-single", None, port_post_func,
          lambda bare_from_jid, dp=default_port: d.get("port", dp)),
         ("tls", "boolean", None, boolean_post_func,
          lambda bare_from_jid, dv=default_tls: d.get("tls", dv)),
         ("ssl", "boolean", None, boolean_post_func,
          lambda bare_from_jid, dv=default_ssl: d.get("ssl", dv)),
         ("store_password", "boolean", None, boolean_post_func,
          lambda bare_from_jid: d.get("store_password", True)),
    ]


def apply_form_to_account(account_type, name, from_jid, values,
                          lang_class=None, defaults=None,
                          account=None):
    """Apply submitted x:data ``values`` (dict var -> list) to an account.

    Returns the Account. Raises FieldError on validation problems.
    """
    from_jid = str(from_jid.bare if hasattr(from_jid, "bare") else from_jid)
    fields = get_register_fields(account_type, defaults)
    data = {}

    def single(name):
        value = values.get(name)
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        return value

    for (field, field_type, field_options, post_func, default_func) in fields:
        value = single(field)
        if field == "port":
            result = post_func(value, default_func, from_jid,
                               lang_class=lang_class)
        else:
            result = post_func(value, default_func, from_jid)
        data[field] = result

    name = validate_account_name(name, lang_class)
    user = get_or_create_user(from_jid)
    previous_default_from = getattr(account, "default_from", "") \
        if account_type == TYPE_SMTP and account is not None else ""
    if account is None:
        account = create_account(user.id, account_type, name,
                                 "%s@%s" % (name, get_service_jid()))
    # Password policy.
    # - Storage enabled: a new password is encrypted and stored; a blank one
    #   keeps the existing stored token (never double-encrypted).
    # - Storage disabled: the stored password is removed from the database;
    #   a password entered in the form becomes a session (in-memory) one.
    password_value = data.get("password")
    password_entered = password_value not in (None, "")
    store_password = bool(data.get("store_password"))
    session_password = None
    if store_password:
        if password_entered:
            data["password"] = crypto.encrypt(password_value)
        elif account._data.get("password") not in (None, ""):
            data["password"] = account._data["password"]
        else:
            data["password"] = None
    else:
        if password_entered:
            session_password = password_value
        data["password"] = None
    for field, value in data.items():
        # write directly on the snapshot and persist (skip 'name'/'type')
        if field in Account.FIELDS:
            setattr(account, field, value)
    if account_type == TYPE_SMTP and not data.get("default_from"):
        # The login is the normal sender identity; preserve an explicit alias.
        if previous_default_from == "nobody@localhost":
            previous_default_from = ""
        account.default_from = previous_default_from or data.get("login") or \
            getattr(account, "login", "")
    account.save()
    if session_password is not None:
        set_session_password(account.id, session_password)
    return account


# The transport's own JID (``service_jid`` from the config), used to build
# account JIDs (`name@transport`). Set by the component at startup.
_SERVICE_JID = None


def set_service_jid(jid):
    global _SERVICE_JID
    _SERVICE_JID = str(jid)


def get_service_jid():
    if _SERVICE_JID is None:
        raise RuntimeError("Service JID is not set yet")
    return _SERVICE_JID
