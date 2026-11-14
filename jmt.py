"""Jabber Mail Transport: entry point.

Parses the command line, reads the config file and runs the XMPP
external component.
"""

import argparse
import asyncio
import logging
import shutil
import signal
import sys
import time

import crypto
from config import Config, DEFAULT_CONFIG_FILE
from jabber.component import MailComponent
from model import account as account_model

log = logging.getLogger("jmt.main")


def _drain_loop(loop):
    """Cancel and await tasks left behind by slixmpp during shutdown."""
    if loop.is_closed():
        return
    pending = asyncio.all_tasks(loop=loop)
    if not pending:
        return
    for task in pending:
        task.cancel()
    loop.run_until_complete(
        asyncio.gather(*pending, return_exceptions=True))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="jmt", description="Jabber Mail Transport (XMPP email gateway)")
    parser.add_argument("-c", "--config", dest="config_file", default=None,
                        help="Path to the configuration file")
    parser.add_argument("-d", "--debug", action="store_true",
                        help="Enable debug logging")
    return parser.parse_args(argv)


def setup_logging(debug=False):
    level = logging.DEBUG if debug else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-8s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)
    if debug:
        for name in ("slixmpp", "aiodns", "dnspython"):
            logging.getLogger(name).setLevel(logging.WARNING)


def _configure_encryption(config):
    """Load the master key if password encryption is enabled."""
    try:
        crypto.configure(config.security_encrypt_passwords(),
                         config.master_key_file())
    except crypto.CryptoError as e:
        raise SystemExit("Password encryption error: %s" % e)


def _encrypt_plaintext_passwords(config):
    """One-time migration of still-plaintext stored passwords."""
    if not crypto.is_enabled():
        return
    pending = account_model.count_plaintext_passwords()
    if not pending:
        return
    db_path = config.db_path()
    backup = "%s.%s.bak" % (db_path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        shutil.copy2(db_path, backup)
        log.info("Backed up database before password encryption: %s", backup)
    except OSError as e:
        log.warning("Cannot back up %s before password encryption: %s",
                    db_path, e)
    migrated = account_model.migrate_passwords()
    log.info("Encrypted %d stored account password(s)", migrated)


def run(config_file=None, debug=False):
    config = Config(config_file)
    _configure_encryption(config)
    jabber = config["jabber"]
    jid = jabber.get("jid", "")
    secret = jabber.get("secret", "")
    host = jabber.get("host", "localhost")
    port = int(jabber.get("port", "5347"))

    if not secret:
        raise SystemExit("No service secret given; edit the config file: %s"
                         % (config_file or DEFAULT_CONFIG_FILE))

    log.info("Starting Jabber Mail Transport as %s on %s:%s",
             jid, host, port)

    active_component = [None]

    def handle_signal(signum, frame):
        component = active_component[0]
        if component is None:
            raise KeyboardInterrupt
        if component._intentional_shutdown:
            log.warning("Shutdown already in progress; forcing disconnect")
            component.abort()
            component.loop.stop()
            return
        log.info("Received %s; shutting down", signal.Signals(signum).name)
        component.shutdown(restart=False)

    previous_handlers = {
        signum: signal.getsignal(signum)
        for signum in (signal.SIGINT, signal.SIGTERM)
    }
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)
    try:
        while True:
            component = MailComponent(jid, secret, host, port, config,
                                      config_file)
            _encrypt_plaintext_passwords(config)
            active_component[0] = component
            try:
                component.connect()
                component.loop.run_forever()
            except KeyboardInterrupt:
                log.info("Interrupted")
                try:
                    component.shutdown(restart=False)
                except Exception:
                    pass
                return 0
            except Exception as e:
                log.exception("Component stopped with error")
                try:
                    component.shutdown(restart=False)
                except Exception:
                    pass
                log.info("Restarting transport in 60 seconds after crash")
                time.sleep(60)
                continue
            finally:
                try:
                    _drain_loop(component.loop)
                except Exception:
                    log.exception("Error draining event loop during shutdown")
                if active_component[0] is component:
                    active_component[0] = None

            if not getattr(component, "_restart_flag", False):
                return 0
            log.info("Restarting transport...")
            component._restart_flag = False
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


def main(argv=None):
    args = parse_args(argv)
    setup_logging(debug=args.debug)
    run(args.config_file, debug=args.debug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
