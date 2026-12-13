from urllib.parse import quote


def wa_link(number_digits, text=""):
    """https://wa.me/<digits>?text=<encoded>. With no number the visitor picks a contact (used for sharing)."""
    digits = "".join(ch for ch in (number_digits or "") if ch.isdigit())
    base = f"https://wa.me/{digits}" if digits else "https://wa.me/"
    return f"{base}?text={quote(text, safe='')}" if text else base
