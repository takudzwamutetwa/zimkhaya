import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import apps.core.phone


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("listings", "0003_listing_owner"),
    ]

    operations = [
        migrations.CreateModel(
            name="ContactRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reference", models.CharField(blank=True, editable=False, max_length=12, null=True, unique=True)),
                ("seeker_name", models.CharField(max_length=80)),
                ("seeker_phone", models.CharField(max_length=16, validators=[apps.core.phone.validate_zw_mobile])),
                ("message", models.CharField(blank=True, max_length=300)),
                ("consent_at", models.DateTimeField()),
                ("token_hash", models.CharField(editable=False, max_length=64, unique=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Waiting for the owner"),
                            ("accepted", "Accepted, contact fee due"),
                            ("unlocked", "Contact unlocked"),
                            ("declined", "Declined"),
                            ("expired", "Expired"),
                            ("cancelled", "Cancelled by the seeker"),
                        ],
                        default="pending",
                        max_length=10,
                    ),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "decided_by",
                    models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL),
                ),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="contact_requests", to="listings.listing")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(fields=["status", "expires_at"], name="cr_status_expires_idx"),
                    models.Index(fields=["listing", "status"], name="cr_listing_status_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="ContactFee",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount_usd", models.DecimalField(decimal_places=2, max_digits=6)),
                (
                    "status",
                    models.CharField(
                        choices=[("due", "Due"), ("confirmed", "Payment confirmed"), ("rejected", "Reference not found"), ("void", "Void")],
                        default="due",
                        max_length=10,
                    ),
                ),
                ("payer_reference", models.CharField(blank=True, max_length=30)),
                ("reference_submitted_at", models.DateTimeField(blank=True, null=True)),
                ("staff_note", models.CharField(blank=True, max_length=300)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "confirmed_by",
                    models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL),
                ),
                ("request", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="fee", to="contactrequests.contactrequest")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("payer_reference", ""), _negated=True), fields=("payer_reference",), name="unique_payer_reference"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="ContactUnlock",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("owner_name", models.CharField(max_length=80)),
                ("owner_phone", models.CharField(max_length=16)),
                ("seeker_name", models.CharField(max_length=80)),
                ("seeker_phone", models.CharField(max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("request", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="unlock", to="contactrequests.contactrequest")),
            ],
        ),
    ]
