"""Time-based one-time passwords (RFC 6238) for staff two-step login. Standard library only."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6


def new_secret():
    """A random 160-bit key, shown to the user as base32 text."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_for(secret, step):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**DIGITS)
    return f"{number:0{DIGITS}d}"


def current_step(now=None):
    return int((time.time() if now is None else now) // STEP_SECONDS)


def verify(secret, code, last_step=0, now=None):
    """Return the matching step number, or None.

    Accepts the previous, current and next 30-second code (for clock drift) and refuses any step that is not
    newer than `last_step`, so a code that was already used cannot be used again.
    """
    digits = "".join(ch for ch in str(code) if ch.isdigit())
    if len(digits) != DIGITS:
        return None
    step = current_step(now)
    for candidate in (step - 1, step, step + 1):
        if candidate > last_step and hmac.compare_digest(code_for(secret, candidate), digits):
            return candidate
    return None


def provisioning_uri(secret, account, issuer):
    return f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits={DIGITS}&period={STEP_SECONDS}"
