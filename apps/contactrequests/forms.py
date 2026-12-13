from django import forms
from django.core.exceptions import ValidationError

from apps.core.phone import PHONE_ERROR, normalise_phone
from apps.submissions.forms import check_free_text


class RequestForm(forms.Form):
    """Only what the owner needs to decide: a name, a number and a short message. Nothing else is asked."""

    seeker_name = forms.CharField(label="Your first name", max_length=80, widget=forms.TextInput(attrs={"autocomplete": "given-name"}), error_messages={"required": "Enter your name."})
    seeker_phone = forms.CharField(
        label="Your mobile number",
        max_length=30,
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "077 123 4567"}),
        help_text="The owner sees it only after they accept and the contact fee is paid.",
        error_messages={"required": PHONE_ERROR},
    )
    message = forms.CharField(
        label="Short message",
        required=False,
        max_length=300,
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": "300", "data-counter": "300"}),
        help_text="Optional. For example who will live there and when you would like to move in.",
    )
    consent = forms.BooleanField(required=True, label="I understand the contact fee and agree to share my name and number with the owner if they accept", error_messages={"required": "Please tick the box to continue."})
    website_url = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    def clean_seeker_name(self):
        name = " ".join(self.cleaned_data["seeker_name"].split())
        if len(name) < 2:
            raise ValidationError("Enter your name.")
        return name

    def clean_seeker_phone(self):
        phone = normalise_phone(self.cleaned_data["seeker_phone"])
        if not phone:
            raise ValidationError(PHONE_ERROR)
        return phone

    def clean_message(self):
        return check_free_text(self.cleaned_data.get("message", "").strip(), "message") if self.cleaned_data.get("message", "").strip() else ""

    def decorate(self):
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


class ReferenceForm(forms.Form):
    reference = forms.CharField(
        label="EcoCash transaction reference",
        max_length=40,
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters", "inputmode": "text"}),
        help_text="It is in the confirmation SMS EcoCash sent you after you paid.",
        error_messages={"required": "Enter the reference from your EcoCash confirmation message."},
    )
