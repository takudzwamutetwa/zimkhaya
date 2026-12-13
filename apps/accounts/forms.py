from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.core.phone import PHONE_ERROR, normalise_phone

from .models import Profile

User = get_user_model()


class Decorated:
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


class SignupForm(Decorated, forms.Form):
    role = forms.ChoiceField(
        label="I am an",
        choices=Profile.Role.choices,
        widget=forms.RadioSelect,
        initial=Profile.Role.OWNER,
        help_text="Owners list their own place. Agents list places for owners and are approved by our team first.",
    )
    display_name = forms.CharField(label="Your name", max_length=80, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    agency_name = forms.CharField(label="Agency or business name", max_length=80, required=False, widget=forms.TextInput(attrs={"autocomplete": "organization", "placeholder": "e.g. Moyo Properties"}))
    email = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autocomplete": "email", "autocapitalize": "none", "spellcheck": "false"}), help_text="You sign in with this. New requests are emailed here.")
    phone = forms.CharField(
        label="Mobile number",
        max_length=30,
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "077 123 4567"}),
        help_text="Private. Only shared with a seeker after you accept their request and the contact fee is paid.",
    )
    password = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    terms = forms.BooleanField(required=True, label="I agree to the Terms and Privacy Policy", error_messages={"required": "Please agree to the Terms and Privacy Policy."})
    website_url = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    def clean_display_name(self):
        name = " ".join(self.cleaned_data["display_name"].split())
        if len(name) < 2:
            raise ValidationError("Enter your name.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.", code="email_taken")
        return email

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data["phone"])
        if not phone:
            raise ValidationError(PHONE_ERROR)
        return phone

    def clean(self):
        data = super().clean()
        if data.get("role") == Profile.Role.AGENT and not data.get("agency_name", "").strip():
            self.add_error("agency_name", "Enter your agency or business name.")
        if data.get("password"):
            probe = User(username=data.get("email", ""), email=data.get("email", ""), first_name=data.get("display_name", ""))
            try:
                validate_password(data["password"], probe)
            except ValidationError as exc:
                self.add_error("password", exc)
        return data


class AccountLoginForm(Decorated, AuthenticationForm):
    error_messages = {**AuthenticationForm.error_messages, "invalid_login": "Please enter a correct email and password."}
    username = forms.CharField(label="Email", widget=forms.TextInput(attrs={"autocomplete": "username", "autocapitalize": "none", "autofocus": True}))

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_staff or not hasattr(user, "profile"):
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login")


class AccountPasswordResetForm(PasswordResetForm):
    """Only owner and agent accounts can reset here. Staff passwords are changed on the server."""

    def get_users(self, email):
        return (u for u in super().get_users(email) if not u.is_staff and hasattr(u, "profile"))


class SingleFieldSetPasswordForm(SetPasswordForm):
    """One password box with a Show button replaces the type-it-twice pair, same as sign-up."""

    def __init__(self, user, *args, **kwargs):
        data = kwargs.get("data") or (args[0] if args else None)
        if data is not None:
            data = data.copy()
            data["new_password2"] = data.get("new_password1", "")
            if args:
                args = (data,) + args[1:]
            else:
                kwargs["data"] = data
        super().__init__(user, *args, **kwargs)
