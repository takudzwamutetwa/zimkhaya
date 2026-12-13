"""Zimbabwe mobile number helpers. One place used by every form and search."""
import re

from django.core.exceptions import ValidationError

PHONE_ERROR = "Enter a Zimbabwe mobile number, for example 077 123 4567."

_LOCAL = re.compile(r"^0(7[1-8])(\d{7})$")
_INTL = re.compile(r"^\+?263(7[1-8])(\d{7})$")


def normalise_phone(raw):
    """Return +2637XXXXXXXX, or None when the value is not a Zimbabwe mobile number."""
    if raw is None:
        return None
    cleaned = re.sub(r"[\s\-().]", "", str(raw))
    for pattern in (_LOCAL, _INTL):
        match = pattern.match(cleaned)
        if match:
            return f"+263{match.group(1)}{match.group(2)}"
    return None


def validate_zw_mobile(value):
    if normalise_phone(value) is None:
        raise ValidationError(PHONE_ERROR)


def format_national(e164):
    """+263771234567 -> 077 123 4567. Unknown formats are returned unchanged."""
    normalised = normalise_phone(e164)
    if not normalised:
        return e164 or ""
    local = "0" + normalised[4:]  # 0771234567
    return f"{local[:3]} {local[3:6]} {local[6:]}"


def whatsapp_digits(e164):
    normalised = normalise_phone(e164)
    return normalised[1:] if normalised else ""
