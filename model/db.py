"""SQLite3 storage layer.

The original transport used SQLObject with one table per inherited class.
The new transport uses a single ``accounts`` table discriminated by a
``type`` column, plus ``users`` and ``legacy_jids`` tables.
"""

import os
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    jid             TEXT NOT NULL UNIQUE,
    has_received_motd INTEGER NOT NULL DEFAULT 0,
    language        TEXT
);

CREATE TABLE IF NOT EXISTS accounts (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type                TEXT NOT NULL,
    name                TEXT NOT NULL,
    jid                 TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'offline',
    error               TEXT,
    enabled             INTEGER NOT NULL DEFAULT 1,
    lastlogin           TEXT,
    -- presence actions (PresenceAccount)
    chat_action         INTEGER NOT NULL DEFAULT 0,
    online_action       INTEGER NOT NULL DEFAULT 0,
    away_action         INTEGER NOT NULL DEFAULT 0,
    xa_action           INTEGER NOT NULL DEFAULT 0,
    dnd_action          INTEGER NOT NULL DEFAULT 0,
    offline_action      INTEGER NOT NULL DEFAULT 0,
    -- mail connection fields (MailAccount)
    login               TEXT NOT NULL DEFAULT '',
    password            TEXT,
    host                TEXT NOT NULL DEFAULT 'localhost',
    port                INTEGER NOT NULL DEFAULT 110,
    ssl                 INTEGER NOT NULL DEFAULT 0,
    interval            INTEGER NOT NULL DEFAULT 5,
    store_password      INTEGER NOT NULL DEFAULT 1,
    live_email_only     INTEGER NOT NULL DEFAULT 0,
    mail_processing     TEXT NOT NULL DEFAULT 'per_email',
    lastcheck           INTEGER NOT NULL DEFAULT 0,
    waiting_password_reply INTEGER NOT NULL DEFAULT 0,
    first_check         INTEGER NOT NULL DEFAULT 1,
    -- IMAP
    mailbox             TEXT NOT NULL DEFAULT 'INBOX',
    delimiter           TEXT NOT NULL DEFAULT '.',
    -- POP3
    nb_mail             INTEGER NOT NULL DEFAULT 0,
    lastmail            INTEGER NOT NULL DEFAULT 0,
    -- SMTP
    tls                 INTEGER NOT NULL DEFAULT 0,
    default_from        TEXT NOT NULL DEFAULT 'nobody@localhost',
    default_account     INTEGER NOT NULL DEFAULT 0,
    UNIQUE(user_id, name)
);
CREATE INDEX IF NOT EXISTS idx_accounts_user ON accounts(user_id);

CREATE TABLE IF NOT EXISTS pop3_seen (
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    uidl      TEXT NOT NULL,
    seen_at   INTEGER NOT NULL,
    PRIMARY KEY (account_id, uidl)
);

CREATE TABLE IF NOT EXISTS legacy_jids (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    legacy_address  TEXT,
    jid             TEXT,
    account_id      INTEGER REFERENCES accounts(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_legacy_jid ON legacy_jids(jid);
"""

_COLUMNS = None
_INIT_LOCK = threading.Lock()


class Database:
    """Thin wrapper managing the SQLite3 database file."""

    def __init__(self, path):
        self.path = path
        self._initialized = False

    def init(self):
        if self._initialized:
            return
        with _INIT_LOCK:
            if self._initialized:
                return
            directory = os.path.dirname(os.path.abspath(self.path))
            if not os.path.isdir(directory):
                os.makedirs(directory, exist_ok=True)
            conn = self.connect()
            try:
                conn.executescript(SCHEMA)
                columns = {
                    row["name"] for row in
                    conn.execute("PRAGMA table_info(accounts)").fetchall()
                }
                if "mail_processing" not in columns:
                    conn.execute(
                        "ALTER TABLE accounts ADD COLUMN mail_processing "
                        "TEXT NOT NULL DEFAULT 'per_email'")
                user_columns = {
                    row["name"] for row in
                    conn.execute("PRAGMA table_info(users)").fetchall()
                }
                if "language" not in user_columns:
                    conn.execute("ALTER TABLE users ADD COLUMN language TEXT")
                conn.commit()
            finally:
                conn.close()
            self._initialized = True

    def connect(self):
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn


DB = None


def set_db(database):
    """Set the process-wide Database instance."""
    global DB
    DB = database


def get_db():
    if DB is None:
        raise RuntimeError("Database not initialized")
    return DB


def conn():
    """Return a new connection bound to the current (event loop) thread."""
    return get_db().connect()


# Columns of the accounts table, in declaration order (helps building
# dynamic SQL for the fused row <-> object mapping).
def _build_columns():
    global _COLUMNS
    conn = get_db().connect()
    try:
        cols = conn.execute("PRAGMA table_info(accounts)").fetchall()
        _COLUMNS = [row["name"] for row in cols]
    finally:
        conn.close()


def columns():
    if _COLUMNS is None:
        _build_columns()
    return _COLUMNS
