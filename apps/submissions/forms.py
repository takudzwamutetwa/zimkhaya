import re

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from apps.core.phone import PHONE_ERROR, normalise_phone, validate_zw_mobile
from apps.listings import locations
from apps.listings.constants import PROVINCES
from apps.listings.models import Amenity, City, Listing, Suburb

URL_RE = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(?:com|co\.zw|org|net|zw|info)\b)", re.I)
CAPS_RE = re.compile(r"[A-Z](?: ?[A-Z]){10,}")  # 11 or more capitals in a row, spaces allowed
PHONE_IN_TEXT_RE = re.compile(r"(?:\+?263|0)7[1-8]\d{7}")

CONTACT_MESSAGE = (
    "Please do not put phone numbers, email addresses or web links here. "
    "ZimKhaya passes your contact details to people we introduce."
)


def check_free_text(value, label):
    if URL_RE.search(value) or PHONE_IN_TEXT_RE.search(re.sub(r"[\s\-().]", "", value)):
        raise ValidationError(CONTACT_MESSAGE)
    if CAPS_RE.search(value):
        raise ValidationError(f"Please write the {label} in normal sentences, not all capital letters.")
    return value


class ListingForm(forms.ModelForm):
    lister_phone = forms.CharField(
        label="Mobile number",
        max_length=30,
        validators=[validate_zw_mobile],
        widget=forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "077 123 4567"}),
        help_text="Private. It is never shown on the website.",
    )
    city = forms.ModelChoiceField(queryset=City.objects.none(), required=False, empty_label="Choose a city or town", label="City or town")
    suburb = forms.ModelChoiceField(queryset=Suburb.objects.none(), required=False, empty_label="Choose a suburb or area", label="Suburb or area")
    new_city_name = forms.CharField(required=False, max_length=60, label="Your city or town", widget=forms.TextInput(attrs={"autocomplete": "off"}))
    new_city_province = forms.ChoiceField(required=False, label="Province", choices=[("", "Choose a province")] + PROVINCES)
    new_suburb_name = forms.CharField(
        required=False, max_length=80, label="Your suburb or area", widget=forms.TextInput(attrs={"autocomplete": "off"}),
        help_text="Type it the way people know it. We add it after a quick check.",
    )
    amenities = forms.ModelMultipleChoiceField(
        queryset=Amenity.objects.none(), required=False, widget=forms.CheckboxSelectMultiple, label="Amenities"
    )
    authority_confirmed = forms.BooleanField(
        required=True,
        label="I own this property or have the owner's permission to list it",
        error_messages={"required": "Please confirm that you own this property or have the owner's permission."},
    )
    terms_accepted = forms.BooleanField(
        required=True,
        label="I agree to the Terms and Privacy Policy and that this listing may be shown publicly",
        error_messages={"required": "Please agree to the Terms and Privacy Policy."},
    )
    website_url = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))  # honeypot

    class Meta:
        model = Listing
        fields = [
            "lister_name", "lister_phone", "lister_role", "lister_email",
            "property_type", "rental_scope", "suburb", "address_private", "price_usd", "deposit_usd",
            "bedrooms", "bathrooms", "furnished", "available_from", "amenities", "tenant_preference",
            "house_rules", "description",
        ]
        labels = {
            "lister_name": "Your name",
            "lister_role": "You are the",
            "lister_email": "Email",
            "property_type": "Property type",
            "rental_scope": "What is being rented",
            "address_private": "Street address",
            "price_usd": "Monthly rent (US$)",
            "deposit_usd": "Deposit (US$)",
            "bedrooms": "Bedrooms",
            "bathrooms": "Bathrooms",
            "furnished": "Furnished",
            "available_from": "Available from",
            "tenant_preference": "Suited to",
            "house_rules": "House rules",
            "description": "Describe the place",
        }
        help_texts = {
            "lister_email": "Private. Optional.",
            "address_private": "Private. Helps us avoid duplicates. Optional.",
            "price_usd": "Rent per month in US dollars.",
            "deposit_usd": "Optional.",
            "bedrooms": "Use 0 for a bedsitter.",
            "available_from": "Leave empty if it is available now.",
            "house_rules": "Optional. Up to 500 characters.",
            "description": "20 to 2000 characters. Say what makes the place good: size, condition, nearby shops or transport.",
        }
        widgets = {
            "lister_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "lister_email": forms.EmailInput(attrs={"autocomplete": "email", "autocapitalize": "none", "autocorrect": "off", "spellcheck": "false"}),
            "lister_role": forms.RadioSelect,
            "rental_scope": forms.RadioSelect,
            "price_usd": forms.NumberInput(attrs={"inputmode": "decimal", "step": "any", "min": "10"}),
            "deposit_usd": forms.NumberInput(attrs={"inputmode": "decimal", "step": "any", "min": "0"}),
            "bedrooms": forms.NumberInput(attrs={"inputmode": "numeric", "min": "0", "max": "12"}),
            "bathrooms": forms.NumberInput(attrs={"inputmode": "numeric", "min": "0", "max": "12"}),
            "available_from": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "description": forms.Textarea(attrs={"rows": 6, "maxlength": "2000"}),
            "house_rules": forms.Textarea(attrs={"rows": 3, "maxlength": "500"}),
        }

    def __init__(self, *args, editing=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.editing = editing
        own = self.instance.suburb_id if self.instance and self.instance.pk else None
        own_city = self.instance.city_id if self.instance and self.instance.pk else None
        self.fields["city"].queryset = City.objects.filter(Q(is_active=True, is_approved=True) | Q(pk=own_city)).distinct()
        self.fields["suburb"].queryset = (
            Suburb.objects.filter(Q(is_active=True, is_approved=True, city__is_active=True, city__is_approved=True) | Q(pk=own))
            .select_related("city")
            .distinct()
        )
        # Only render the suburbs of the chosen city. The full list is far too long for a national site.
        chosen = self.data.get("city") if self.is_bound else own_city
        try:
            chosen = int(chosen) if chosen else None
        except (TypeError, ValueError):
            chosen = None
        suburbs = self.fields["suburb"].queryset.filter(city_id=chosen) if chosen else Suburb.objects.none()
        self.fields["suburb"].widget.choices = [("", "Choose a suburb or area")] + [(s.pk, s.name) for s in suburbs]
        if self.instance and self.instance.pk and not self.is_bound:
            self.initial.setdefault("city", own_city)
        self.fields["amenities"].queryset = Amenity.objects.order_by("sort_order", "label")
        self.fields["property_type"].choices = [("", "Choose a type")] + list(Listing.PropertyType.choices)
        self.fields["house_rules"].required = False
        self.fields["description"].widget.attrs["data-review-long"] = "1"
        if editing:
            for name in ("authority_confirmed", "terms_accepted"):
                del self.fields[name]
        for name, field in self.fields.items():
            if name in ("website_url", "amenities"):
                continue
            field.widget.attrs.setdefault("data-review", str(field.label))

    # ---- field cleaning ---------------------------------------------------

    def clean_lister_name(self):
        name = " ".join(self.cleaned_data["lister_name"].split())
        if len(name) < 2:
            raise ValidationError("Enter your name (at least 2 letters).")
        return name

    def clean_lister_phone(self):
        normalised = normalise_phone(self.cleaned_data["lister_phone"])
        if not normalised:
            raise ValidationError(PHONE_ERROR)
        return normalised

    def clean_description(self):
        text = self.cleaned_data["description"].strip()
        if len(text) < 20:
            raise ValidationError("Please write at least 20 characters so people know what the place is like.")
        if len(text) > 2000:
            raise ValidationError("Please keep the description under 2000 characters.")
        return check_free_text(text, "description")

    def clean_house_rules(self):
        text = self.cleaned_data.get("house_rules", "").strip()
        if len(text) > 500:
            raise ValidationError("Please keep the house rules under 500 characters.")
        return check_free_text(text, "house rules") if text else ""

    def clean_deposit_usd(self):
        value = self.cleaned_data.get("deposit_usd")
        if value is not None and not (0 <= value <= 50000):
            raise ValidationError("Enter a deposit between US$0 and US$50,000, or leave it empty.")
        return value

    def clean_bedrooms(self):
        return self._bounded("bedrooms", 0, 12)

    def clean_bathrooms(self):
        return self._bounded("bathrooms", 0, 12)

    def _bounded(self, name, low, high):
        value = self.cleaned_data[name]
        if not (low <= value <= high):
            raise ValidationError(f"Enter a number from {low} to {high}.")
        return value

    # ---- location -------------------------------------------------------------

    def clean(self):
        data = super().clean()
        city, suburb = data.get("city"), data.get("suburb")
        new_city = locations.clean_name(data.get("new_city_name", ""))
        province = data.get("new_city_province", "")
        new_suburb = locations.clean_name(data.get("new_suburb_name", ""))
        for field, value, label in (("new_city_name", new_city, "city or town"), ("new_suburb_name", new_suburb, "suburb or area")):
            if value:
                try:
                    check_free_text(value, label)
                except ValidationError as exc:
                    self.add_error(field, exc)
                if len(value) < 2:
                    self.add_error(field, "Enter at least 2 letters.")
        self._place = None
        if "new_city_name" in self.errors or "new_suburb_name" in self.errors:
            return data

        if new_city:  # a town we do not have yet
            existing = locations.find_city(new_city)
            if existing:
                city, new_city = existing, ""
            elif not province:
                self.add_error("new_city_province", "Choose the province this town is in.")
                return data
            if not new_suburb:
                self.add_error("new_suburb_name", "Tell us your suburb or area in that town.")
                return data
            if city and suburb and suburb.city_id != city.id:
                suburb = None
        elif suburb and not city:
            city = suburb.city
        elif not city and new_suburb:
            self.add_error("city", "Choose your city or town first, or add it below.")
            return data

        if new_suburb and city:
            existing = locations.find_suburb(city, new_suburb)
            if existing:
                suburb, new_suburb = existing, ""
        if not new_suburb:
            if not suburb:
                self.add_error("suburb", "Choose your suburb or area, or add it below.")
                return data
            if city and suburb.city_id != city.id:
                self.add_error("suburb", "That suburb is not in the city you chose.")
                return data
            city = city or suburb.city
        elif suburb:
            suburb = None
        self._place = {"city": city, "new_city": new_city, "province": province, "suburb": None if new_suburb else suburb, "new_suburb": new_suburb}
        data["suburb"] = self._place["suburb"]
        data["city"] = city
        return data

    def save(self, commit=True):
        listing = super().save(commit=False)
        place = getattr(self, "_place", None)
        if place:
            city = place["city"] or locations.get_or_create_pending_city(place["new_city"], place["province"])
            suburb = place["suburb"] or locations.get_or_create_pending_suburb(city, place["new_suburb"])
            listing.suburb = suburb
            listing.city = suburb.city
        if commit:
            listing.save()
            self.save_m2m()
        return listing

    # ---- accessibility helpers ------------------------------------------

    def decorate(self):
        """Mark invalid fields and link them to their hint and error text. Call after validation."""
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
