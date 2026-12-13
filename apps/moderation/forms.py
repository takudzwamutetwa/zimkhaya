import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from apps.core.models import SiteSettings
from apps.core.phone import normalise_phone, whatsapp_digits
from apps.submissions.forms import ListingForm


class StaffAuthenticationForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Please enter a correct username and password.",
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login")


class AdminListingForm(ListingForm):
    """Same fields as the lister's form, without the consent boxes, honeypot or contact-detail text rules."""

    def __init__(self, *args, **kwargs):
        kwargs["editing"] = True
        super().__init__(*args, **kwargs)
        self.fields.pop("website_url", None)

    def clean_description(self):
        text = self.cleaned_data["description"].strip()
        if not (20 <= len(text) <= 2000):
            raise ValidationError("The description must be 20 to 2000 characters.")
        return text

    def clean_house_rules(self):
        text = self.cleaned_data.get("house_rules", "").strip()
        if len(text) > 500:
            raise ValidationError("Please keep the house rules under 500 characters.")
        return text


class SettingsForm(forms.ModelForm):
    admin_whatsapp = forms.CharField(
        required=False,
        max_length=30,
        label="Admin WhatsApp number",
        help_text="Any common format, for example 077 123 4567. It is saved in international form.",
    )

    class Meta:
        model = SiteSettings
        fields = ["admin_email", "admin_whatsapp", "reconfirm_flag_days", "auto_pause_days", "auto_pause_enabled", "zig_per_usd"]
        labels = {
            "admin_email": "Admin email",
            "reconfirm_flag_days": "Flag for reconfirmation after (days)",
            "auto_pause_days": "Pause automatically after (days)",
            "auto_pause_enabled": "Pause listings automatically",
        }
        help_texts = {
            "admin_email": "New listings and introduction requests are emailed here.",
            "reconfirm_flag_days": "Listings not confirmed for this long are flagged.",
            "auto_pause_days": "Listings not confirmed for this long are hidden (not deleted).",
        }

    def clean_admin_whatsapp(self):
        raw = self.cleaned_data.get("admin_whatsapp", "").strip()
        if not raw:
            return ""
        if normalise_phone(raw):
            return whatsapp_digits(raw)
        digits = re.sub(r"\D", "", raw)
        if not (8 <= len(digits) <= 15):
            raise ValidationError("Enter a phone number with 8 to 15 digits, including the country code if it is not Zimbabwe.")
        return digits

    def clean(self):
        data = super().clean()
        flag, pause = data.get("reconfirm_flag_days"), data.get("auto_pause_days")
        if flag and pause and pause <= flag:
            self.add_error("auto_pause_days", "This must be later than the reconfirmation flag.")
        return data
