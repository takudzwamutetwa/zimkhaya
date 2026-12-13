from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django import template
from django.utils import timezone
from django.utils.html import format_html

from apps.core.phone import format_national

register = template.Library()


@register.simple_tag
def icon(name, css="icon"):
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="#i-{}"></use></svg>', css, name
    )


@register.filter
def usd(value):
    """450 -> US$450 ; 450.5 -> US$450.50"""
    if value in (None, ""):
        return ""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError):
        return ""
    if amount == amount.to_integral_value():
        return f"US${int(amount):,}"
    return f"US${amount:,.2f}"


@register.filter
def price_toggle(value):
    """US$450 wrapped so the currency switch can show approximate ZiG. Plain text is the fallback."""
    text = usd(value)
    if not text:
        return ""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError):
        return text
    return format_html('<span data-usd="{}">{}</span>', f"{amount:f}", text)


def _as_date(value):
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.date()
    return value


@register.filter
def fmt_date(value):
    """10 Nov 2026 (no platform-specific strftime codes, so it works on Windows)."""
    if not value:
        return ""
    d = _as_date(value)
    return f"{d.day} {d.strftime('%b')} {d.year}"


@register.filter
def fmt_short(value):
    """12 Nov"""
    if not value:
        return ""
    d = _as_date(value)
    return f"{d.day} {d.strftime('%b')}"


@register.filter
def ago(value):
    if not value:
        return ""
    d = _as_date(value)
    if not isinstance(d, date):
        return ""
    days = (timezone.localdate() - d).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 60:
        return f"{days} days ago"
    return f"{days // 30} months ago"


@register.filter
def national(value):
    return format_national(value)


@register.filter
def label(value):
    """changes_requested -> Changes requested"""
    return str(value).replace("_", " ").capitalize()
