import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import apps.core.phone


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Profile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("owner", "Owner"), ("agent", "Agent")], default="owner", max_length=10)),
                ("display_name", models.CharField(max_length=80)),
                ("phone", models.CharField(max_length=16, validators=[apps.core.phone.validate_zw_mobile])),
                ("agency_name", models.CharField(blank=True, max_length=80)),
                (
                    "agent_status",
                    models.CharField(
                        choices=[("none", "Not an agent"), ("pending", "Waiting for approval"), ("approved", "Approved"), ("suspended", "Suspended")],
                        default="none",
                        max_length=10,
                    ),
                ),
                ("agent_note", models.CharField(blank=True, max_length=300)),
                ("terms_accepted_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="profile", to=settings.AUTH_USER_MODEL),
                ),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
