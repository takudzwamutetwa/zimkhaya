import csv

from django.core.management.base import BaseCommand, CommandError

from apps.listings import locations
from apps.listings.constants import PROVINCE_LABELS
from apps.listings.models import City, Suburb


def province_slug(value):
    value = (value or "").strip().lower()
    if value in PROVINCE_LABELS:
        return value
    for slug, label in PROVINCE_LABELS.items():
        if label.lower() == value:
            return slug
    return ""


class Command(BaseCommand):
    help = "Import towns and suburbs from a CSV with the columns city, province, suburb. Safe to run again."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--dry-run", action="store_true", help="Show what would be added without saving.")

    def handle(self, *args, **options):
        try:
            handle = open(options["path"], newline="", encoding="utf-8-sig")
        except OSError as exc:
            raise CommandError(f"Cannot open the file: {exc}")
        with handle:
            reader = csv.DictReader(handle)
            header = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
            if not {"city", "province", "suburb"} <= header:
                raise CommandError("The first row must be: city,province,suburb")
            rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]
        dry = options["dry_run"]
        new_cities, new_suburbs, problems = 0, 0, []
        for line, row in enumerate(rows, start=2):
            city_name = locations.clean_name(row.get("city", ""))
            suburb_name = locations.clean_name(row.get("suburb", ""))
            if not city_name:
                problems.append(f"line {line}: no city")
                continue
            city = locations.find_city(city_name)
            if city is None:
                province = province_slug(row.get("province"))
                if not province:
                    problems.append(f"line {line}: unknown province '{row.get('province', '')}' for {city_name}")
                    continue
                new_cities += 1
                if dry:
                    new_suburbs += bool(suburb_name)
                    continue
                city = City.objects.create(
                    name=city_name, slug=locations._unique_slug(City, city_name), province=province, source="import", sort_order=400
                )
            elif not (city.is_approved and city.is_active):
                new_cities += 1
                if not dry:
                    city.is_approved = city.is_active = True
                    city.save(update_fields=["is_approved", "is_active"])
            if not suburb_name:
                continue
            existing = locations.find_suburb(city, suburb_name)
            if existing and existing.is_approved and existing.is_active:
                continue
            new_suburbs += 1
            if dry:
                continue
            if existing:
                existing.is_approved = existing.is_active = True
                existing.save(update_fields=["is_approved", "is_active"])
            else:
                Suburb.objects.create(
                    city=city, name=suburb_name, slug=locations._unique_slug(Suburb, suburb_name, city=city), source="import", sort_order=400
                )
        for problem in problems[:20]:
            self.stderr.write(problem)
        verb = "Would add" if dry else "Added"
        self.stdout.write(self.style.SUCCESS(f"{verb} {new_cities} towns and {new_suburbs} suburbs. {len(problems)} rows skipped."))
