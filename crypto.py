"""Password encryption for stored account passwords (Fernet + master key).

The transport must be able to log into IMAP/POP3/SMTP servers at runtime,
so passwords cannot be hashed - they are stored reversibly encrypted with a
symmetric master key.  The key lives in a separate file (``master_key_file``
from the ``[security]`` section) whose permissions must be restricted to the
transport user.

Stored values are prefixed with ``#1:`` so legacy plaintext passwords (or an
unconfigured encryption) can be told apart from encrypted tokens.  When no
key is configured, functions degrade to pass-through so the transport still
works for fresh installs that keep ``encrypt_passwords: no``.
"""

import base64
import logging
import os

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:  # pragma: no cover - clear error at configure() time
    Fernet = None
    InvalidToken = None

log = logging.getLogger("jmt.crypto")

PREFIX = "#1:"

_key = None


class CryptoError(Exception):
    pass


def configure(enable, key_path):
    """Load the master key so ``encrypt``/``decrypt`` become active.

    ``enable`` maps to ``[security] encrypt_passwords``; ``key_path`` should
    already be resolved to an absolute path (see ``Config.master_key_file``).
    Calling ``configure(False, ...)`` or ``configure(True, None)`` disables
    encryption.
    """
    global _key
    _key = None
    if not enable or not key_path:
        return
    if Fernet is None:
        raise CryptoError(
            "Password encryption is enabled but the 'cryptography' module "
            "is not installed; install it with: "
            "pip install cryptography")
    _key = Fernet(load_master_key(key_path))


def is_enabled():
    return _key is not None


def load_master_key(path):
    """Return the Fernet key bytes from ``path``.

    Creates a new random key with mode 0600 when the file does not exist yet
    so the transport can self-bootstrap on first start.
    """
    try:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = f.read().strip()
        except FileNotFoundError:
            data = None

        if data:
            try:
                Fernet(data.encode("utf-8"))
                return data.encode("utf-8")
            except (ValueError, TypeError):
                raise CryptoError(
                    "Master key file %s does not contain a valid Fernet key; "
                    "generate one with:\n"
                    "python3 -c \"import base64,os;print(base64."
                    "urlsafe_b64encode(os.urandom(32)).decode())\""
                    % path)

        key = Fernet.generate_key()
        with open(path, "wb") as f:
            f.write(key)
        os.chmod(path, 0o600)
        log.info("Generated new master key file: %s", path)
        return key
    except OSError as e:
        raise CryptoError("Cannot read/write master key file %s: %s"
                          % (path, e))


def encrypt(plaintext):
    """Encrypt a plaintext password for storage.

    Returns the input unchanged when empty/None or when no key is configured.
    """
    if plaintext in (None, "") or _key is None:
        return plaintext
    if isinstance(plaintext, str):
        plaintext = plaintext.encode("utf-8")
    return PREFIX + _key.encrypt(plaintext).decode("ascii")


def decrypt(stored):
    """Decrypt a stored password back to plaintext.

    Values without the ``#1:`` prefix (legacy plaintext) pass through.  When
    the key cannot decrypt a token (wrong/missing key) the password is
    reported as unusable and a warning is logged instead of crashing.
    """
    if stored in (None, "") or not isinstance(stored, str):
        return stored
    if not stored.startswith(PREFIX):
        return stored
    if _key is None:
        log.error("Cannot decrypt stored password: encryption disabled and "
                  "no master key loaded")
        return None
    try:
        return _key.decrypt(stored[len(PREFIX):].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        log.error("Cannot decrypt stored password (wrong master key?); "
                  "account login will be skipped until the password is set "
                  "again")
        return None