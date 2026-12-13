import django.core.validators
from django.db import migrations, models


def rename_site(apps, schema_editor):
    """Existing installs keep the old name in the settings row; move it to the new brand."""
    SiteSettings = apps.get_model("core", "SiteSettings")
    SiteSettings.objects.filter(site_name="ZimStay").update(site_name="ZimKhaya")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="sitesettings",
            name="site_name",
            field=models.CharField(default="ZimKhaya", max_length=60),
        ),
        migrations.AddField(
            model_name="sitesettings",
            name="zig_per_usd",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Optional. When set, visitors can switch prices to approximate ZiG.",
                max_digits=8,
                null=True,
                validators=[django.core.validators.MinValueValidator(1)],
                verbose_name="ZiG per US$1",
            ),
        ),
        migrations.RunPython(rename_site, migrations.RunPython.noop),
    ]
