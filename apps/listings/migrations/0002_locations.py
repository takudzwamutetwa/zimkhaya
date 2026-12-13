import django.db.models.deletion
from django.db import migrations, models


def set_harare_province(apps, schema_editor):
    City = apps.get_model("listings", "City")
    City.objects.filter(slug="harare", province="").update(province="harare")


class Migration(migrations.Migration):

    dependencies = [
        ("listings", "0001_initial"),
    ]

    operations = [
        migrations.AddField(model_name="city", name="province", field=models.CharField(blank=True, max_length=30)),
        migrations.AddField(model_name="city", name="is_approved", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="city", name="source", field=models.CharField(default="seed", max_length=10)),
        migrations.AddField(
            model_name="city",
            name="merged_into",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="merged_from", to="listings.city"
            ),
        ),
        migrations.AddField(model_name="suburb", name="is_approved", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="suburb", name="source", field=models.CharField(default="seed", max_length=10)),
        migrations.AddField(
            model_name="suburb",
            name="merged_into",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="merged_from", to="listings.suburb"
            ),
        ),
        migrations.RunPython(set_harare_province, migrations.RunPython.noop),
    ]
