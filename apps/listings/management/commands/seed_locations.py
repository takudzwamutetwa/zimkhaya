from django.core.management.base import BaseCommand
from django.utils.text import slugify

from apps.core.models import SiteSettings
from apps.listings.constants import PROVINCES, SEED_AMENITIES
from apps.listings.location_data import SUBURBS, TOWN_CENTRE, TOWNS
from apps.listings.models import Amenity, City, Suburb


class Command(BaseCommand):
    help = "Create every province's towns, starter suburbs, the amenity list and the site settings row. Safe to run again."

    def handle(self, *args, **options):
        order = {slug: i for i, (slug, _label) in enumerate(PROVINCES)}
        new_cities = new_suburbs = 0
        rank = 0
        ordered = sorted(TOWNS.items(), key=lambda item: order[item[0]])
        for province, towns in ordered:
            for name in towns:
                rank += 1
                sort = {"Harare": 1, "Bulawayo": 2}.get(name, 100 + rank)
                city, made = City.objects.get_or_create(
                    slug=slugify(name), defaults={"name": name, "province": province, "sort_order": sort, "source": "seed"}
                )
                new_cities += made
                if not city.province:
                    city.province = province
                    city.save(update_fields=["province"])
                names = SUBURBS.get(name) or [TOWN_CENTRE]
                for index, suburb in enumerate(names, start=1):
                    _, was_made = Suburb.objects.get_or_create(
                        city=city, slug=slugify(suburb), defaults={"name": suburb, "sort_order": index, "source": "seed"}
                    )
                    new_suburbs += was_made
        for key, label, icon, group, order_no in SEED_AMENITIES:
            Amenity.objects.update_or_create(
                key=key,
                defaults={"label": label, "icon": icon, "is_filter": bool(group), "filter_group": group, "sort_order": order_no},
            )
        SiteSettings.objects.get_or_create(pk=1, defaults={"reconfirm_flag_days": 7, "auto_pause_days": 14})
        self.stdout.write(
            self.style.SUCCESS(f"Locations ready: {new_cities} new towns, {new_suburbs} new suburbs, {len(SEED_AMENITIES)} amenities.")
        )
