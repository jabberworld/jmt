"""Configuration handling.

The transport reads a classic INI config file (``jmt.conf`` next to the
main script by default).  Sections used:

``[jabber]``  jid, secret, host, port, language
``[component]`` admins, welcome_message, db_path, contact_resource,
               chat_markers
``[imap]``    imap_default_host, imap_default_port, imap_default_ssl,
               imap_default_store_password, imap_default_interval,
                imap_default_mailbox, imap_default_mail_processing, imap_idle
``[pop3]``    pop3_default_host, pop3_default_port, pop3_default_ssl,
               pop3_default_store_password, pop3_default_interval,
               pop3_default_mail_processing
``[imap]``    imap_default_host, imap_default_port, imap_default_ssl,
               imap_default_store_password, imap_default_interval,
               imap_default_mailbox
``[pop3]``    pop3_default_host, pop3_default_port, pop3_default_ssl,
               pop3_default_store_password, pop3_default_interval
``[smtp]``    smtp_default_host, smtp_default_port,
               smtp_default_encryption, smtp_default_store_password,
               smtp_default_from
``[security]`` encrypt_passwords, master_key_file
"""

import logging
import os
from configparser import ConfigParser

log = logging.getLogger("jmt.config")

__version__ = "1.0.0"

DEFAULT_CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "jmt.conf")


class ConfigError(Exception):
    pass


class Config:

    def __init__(self, config_file=None):
        self.config_file = config_file
        self.parser = ConfigParser(interpolation=None)
        if config_file and os.path.isfile(config_file):
            log.info("Reading config file: %s", config_file)
            self.parser.read(config_file)
        elif config_file is None and os.path.isfile(DEFAULT_CONFIG_FILE):
            log.info("Reading default config file: %s", DEFAULT_CONFIG_FILE)
            self.parser.read(DEFAULT_CONFIG_FILE)
        else:
            log.warning("No config file found (%s), using defaults",
                        config_file or DEFAULT_CONFIG_FILE)
        self._set_defaults()

    # ------------------------------------------------------------------
    def _set_defaults(self):
        if not self.parser.has_section("jabber"):
            self.parser.add_section("jabber")
        if not self.parser.has_section("component"):
            self.parser.add_section("component")
        if not self.parser.has_section("imap"):
            self.parser.add_section("imap")
        if not self.parser.has_section("pop3"):
            self.parser.add_section("pop3")
        if not self.parser.has_section("smtp"):
            self.parser.add_section("smtp")
        if not self.parser.has_section("log"):
            self.parser.add_section("log")
        if not self.parser.has_section("security"):
            self.parser.add_section("security")

        def default(section, option, value):
            if not self.parser.has_option(section, option):
                if isinstance(value, bool):
                    value = "1" if value else "0"
                self.parser.set(section, option, str(value))

        default("jabber", "jid", "jmt.@localhost")
        default("jabber", "secret", "")
        default("jabber", "host", "localhost")
        default("jabber", "port", "5347")
        default("jabber", "language", "en")
        default("component", "admins", "")
        default("component", "db_path", "jmt.db")
        default("component", "welcome_message", "")
        default("component", "contact_resource", "jmt")
        default("component", "chat_markers", True)
        default("imap", "imap_default_host", "")
        default("imap", "imap_default_port", "993")
        default("imap", "imap_default_ssl", True)
        default("imap", "imap_default_store_password", True)
        default("imap", "imap_default_interval", "1")
        default("imap", "imap_default_mailbox", "INBOX")
        default("imap", "imap_default_mail_processing", "per_email")
        default("imap", "imap_idle", True)
        default("pop3", "pop3_default_host", "")
        default("pop3", "pop3_default_port", "995")
        default("pop3", "pop3_default_ssl", True)
        default("pop3", "pop3_default_store_password", True)
        default("pop3", "pop3_default_interval", "1")
        default("pop3", "pop3_default_mail_processing", "per_email")
        default("smtp", "smtp_default_host", "")
        default("smtp", "smtp_default_port", "587")
        default("smtp", "smtp_default_encryption", "starttls")
        default("smtp", "smtp_default_store_password", True)
        default("smtp", "smtp_default_from", "")
        default("security", "encrypt_passwords", True)
        default("security", "master_key_file", "master.key")

    # ------------------------------------------------------------------
    def jabber_jid(self):
        return self.get("jabber", "jid", fallback="")

    def jabber_secret(self):
        return self.get("jabber", "secret", fallback="")

    def jabber_host(self):
        return self.get("jabber", "host", fallback="localhost")

    def jabber_port(self):
        return self.get_int("jabber", "port", fallback=5347)

    def language(self):
        return self.get("jabber", "language", fallback="en")

    def admins(self):
        raw = self.get("component", "admins", fallback="")
        return [jid.strip() for jid in raw.split(",") if jid.strip()]

    def db_path(self):
        """Database path; relative paths are resolved against the config
        file directory so the database lives next to the config file."""
        raw = self.get("component", "db_path", fallback="jmt.db")
        if os.path.isabs(raw):
            return raw
        conf = self.config_file or DEFAULT_CONFIG_FILE
        base = os.path.dirname(os.path.abspath(conf))
        return os.path.join(base, raw)

    def security_encrypt_passwords(self):
        return self.get_boolean("security", "encrypt_passwords", fallback=True)

    def master_key_file(self):
        """Master key path; relative paths are resolved against the config
        file directory so the key lives next to the config file."""
        raw = self.get("security", "master_key_file", fallback="master.key")
        if not raw:
            return None
        if os.path.isabs(raw):
            return raw
        conf = self.config_file or DEFAULT_CONFIG_FILE
        base = os.path.dirname(os.path.abspath(conf))
        return os.path.join(base, raw)

    # ------------------------------------------------------------------
    def __getitem__(self, key):
        return self.parser[key]

    def get(self, section, option, **kwargs):
        return self.parser.get(section, option, **kwargs)

    def get_boolean(self, section, option, **kwargs):
        return self.parser.getboolean(section, option, **kwargs)

    def get_int(self, section, option, **kwargs):
        return self.parser.getint(section, option, **kwargs)

    def has_option(self, section, option):
        return self.parser.has_option(section, option)

    def has_section(self, section):
        return self.parser.has_section(section)

    def sections(self):
        return self.parser.sections()

    def options(self, section):
        return self.parser.options(section) if self.parser.has_section(section) else []

    def set(self, section, option, value):
        if not self.parser.has_section(section):
            self.parser.add_section(section)
        self.parser.set(section, option, str(value))
        self._save()

    def remove_option(self, section, option):
        if self.parser.has_option(section, option):
            self.parser.remove_option(section, option)
        self._save()

    def _save(self):
        if not self.config_file:
            return
        try:
            directory = os.path.dirname(os.path.abspath(self.config_file))
            if not os.path.isdir(directory):
                os.makedirs(directory, exist_ok=True)
            with open(self.config_file, "w") as f:
                self.parser.write(f)
        except OSError as e:
            log.warning("Cannot save config %s: %s", self.config_file, e)

    # ------------------------------------------------------------------
    def make_dict(self):
        """Return the config as a plain dict for debugging/display."""
        result = {}
        for section in self.parser.sections():
            result[section] = dict(self.parser.items(section))
        return result
