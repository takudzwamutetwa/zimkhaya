from django import forms
from django.core.exceptions import ValidationError

from apps.core.phone import PHONE_ERROR, normalise_phone

from .models import Report


class EnquiryForm(forms.Form):
    seeker_name = forms.CharField(
        label="Your name",
        max_length=80,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
        error_messages={"required": "Enter your name."},
    )
    seeker_phone = forms.CharField(
        label="Your mobile number",
        max_length=30,
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "077 123 4567"}),
        help_text="We will call or WhatsApp you on this number.",
        error_messages={"required": PHONE_ERROR},
    )
    message = forms.CharField(
        label="Message",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 4, "maxlength": "500", "data-counter": "500"}),
        help_text="Optional. For example when you would like to view, or how many people will live there. Up to 500 characters.",
        error_messages={"max_length": "Please keep your message under 500 characters."},
    )
    consent = forms.BooleanField(
        required=True,
        label="I agree that ZimKhaya may share my name and phone number with the lister to arrange this introduction",
        error_messages={"required": "Please tick the box so we can share your details with the lister."},
    )
    website_url = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    def clean_seeker_name(self):
        name = " ".join(self.cleaned_data["seeker_name"].split())
        if len(name) < 2:
            raise ValidationError("Enter your name (at least 2 letters).")
        return name

    def clean_seeker_phone(self):
        phone = normalise_phone(self.cleaned_data["seeker_phone"])
        if not phone:
            raise ValidationError(PHONE_ERROR)
        return phone

    def clean_message(self):
        return self.cleaned_data.get("message", "").strip()

    def decorate(self):
        """Link invalid fields to their hint and error text. Call after validation."""
        for name, field in self.fields.items():
            if name == "website_url":
                continue
            bound = self[name]
            ids = []
            if field.help_text:
                ids.append(f"{bound.auto_id}-hint")
            if name in self.errors:
                ids.append(f"{bound.auto_id}-error")
                field.widget.attrs["aria-invalid"] = "true"
            if ids:
                field.widget.attrs["aria-describedby"] = " ".join(ids)


class ReportForm(forms.Form):
    reason = forms.ChoiceField(
        label="What is wrong?",
        choices=[("", "Choose a reason")] + list(Report.Reason.choices),
        error_messages={"required": "Choose a reason.", "invalid_choice": "Choose a reason from the list."},
    )
    details = forms.CharField(
        label="Details",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 4, "maxlength": "500", "data-counter": "500"}),
        help_text="Tell us what you saw. Up to 500 characters.",
        error_messages={"max_length": "Please keep the details under 500 characters."},
    )
    reporter_phone = forms.CharField(
        label="Your mobile number",
        required=False,
        max_length=30,
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "077 123 4567"}),
        help_text="Optional. Only if you are happy for us to call you about this.",
    )
    website_url = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    def clean_details(self):
        return self.cleaned_data.get("details", "").strip()

    def clean_reporter_phone(self):
        raw = self.cleaned_data.get("reporter_phone", "").strip()
        if not raw:
            return ""
        phone = normalise_phone(raw)
        if not phone:
            raise ValidationError(PHONE_ERROR)
        return phone

    def clean(self):
        data = super().clean()
        if data.get("reason") == "other" and not data.get("details"):
            self.add_error("details", "Please tell us what is wrong.")
        return data

    decorate = EnquiryForm.decorate
