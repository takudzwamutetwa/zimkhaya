from decimal import Decimal

import django.core.validators
from django.db import migrations, models


def pilot_freshness(apps, schema_editor):
    """Pilot policy: ask owners to reconfirm every 7 days and hide after 14.
    Only rows still on the old defaults (30 / 60) are moved; anything an admin changed is left alone."""
    SiteSettings = apps.get_model("core", "SiteSettings")
    SiteSettings.objects.filter(reconfirm_flag_days=30, auto_pause_days=60).update(reconfirm_flag_days=7, auto_pause_days=14)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_rename_site_zimkhaya"),
    ]

    operations = [
        migrations.AddField(
            model_name="sitesettings",
            name="contact_fee_usd",
            field=models.DecimalField(
                decimal_places=2, default=Decimal("2.00"), max_digits=6,
                validators=[django.core.validators.MinValueValidator(0)],
                help_text="Paid by the seeker after the owner accepts a request. Recorded on each request when it is accepted. Pilot placeholder: set the real fee before launch.",
                verbose_name="Contact fee (US$)",
            ),
        ),
        migrations.AddField(
            model_name="sitesettings",
            name="ecocash_number",
            field=models.CharField(
                blank=True, max_length=20,
                validators=[django.core.validators.RegexValidator("^\\d{8,15}$", "Digits only, for example 0771234567.")],
                help_text="Shown to seekers who owe the contact fee. Staff confirm each payment by hand.",
                verbose_name="EcoCash merchant number",
            ),
        ),
        migrations.AddField(
            model_name="sitesettings",
            name="request_expiry_days",
            field=models.PositiveSmallIntegerField(
                default=3, validators=[django.core.validators.MinValueValidator(1)],
                verbose_name="Days an owner has to answer a request",
            ),
        ),
        migrations.AddField(
            model_name="sitesettings",
            name="payment_window_days",
            field=models.PositiveSmallIntegerField(
                default=3, validators=[django.core.validators.MinValueValidator(1)],
                verbose_name="Days a seeker has to pay after acceptance",
            ),
        ),
        migrations.RunPython(pilot_freshness, migrations.RunPython.noop),
    ]
