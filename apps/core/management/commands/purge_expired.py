"""Enforce the retention periods in document 04, section 9 (the Privacy page states the same periods)."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import AuditLog

REJECTED_DAYS = 90
RENTED_ARCHIVED_DAYS = 365
ENQUIRY_DAYS = 365
REPORT_DAYS = 365
AUDIT_DAYS = 730


class Command(BaseCommand):
    help = (
        "Delete rejected listings after 90 days, strip rented and archived listings of photos and personal details after "
        "12 months, clear closed enquiries and reports after 12 months, and delete audit rows after 24 months."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show the counts without changing anything.")

    def handle(self, *args, **options):
        from apps.enquiries.models import Enquiry, Report
        from apps.listings.models import Listing

        dry = options["dry_run"]
        now = timezone.now()
        days = lambda n: now - timedelta(days=n)  # noqa: E731

        def when(listing, action, fallback):
            row = AuditLog.objects.filter(object_type="listing", object_id=listing.pk, action=action).first()
            return row.created_at if row else fallback

        # 1. Rejected submissions and their photos: 90 days, then deleted.
        rejected = [l for l in Listing.objects.filter(status="rejected") if when(l, "rejected", l.updated_at) <= days(REJECTED_DAYS)]
        # 2. Rented and archived: 12 months, then photos deleted and personal details cleared (a stripped record stays).
        stripped = []
        for listing in Listing.objects.filter(status__in=["rented", "archived"]):
            basis = (listing.rented_at or listing.updated_at) if listing.status == "rented" else when(listing, "archived", listing.updated_at)
            already = not listing.images.exists() and not listing.lister_phone and not listing.lister_name
            if basis <= days(RENTED_ARCHIVED_DAYS) and not already:
                stripped.append(listing)
        # 3. Enquiries: 12 months after closing (or being marked unable to reach), seeker details cleared.
        enquiries = [
            e for e in Enquiry.objects.filter(status__in=["closed", "unreachable"]).exclude(seeker_phone="", seeker_name="", message="")
            if (e.closed_at or e.first_actioned_at or e.created_at) <= days(ENQUIRY_DAYS)
        ]
        # 4. Reports: reporter phone and details cleared 12 months after the report was closed.
        reports = [
            r for r in Report.objects.filter(status__in=["resolved", "dismissed"]).exclude(reporter_phone="", details="")
            if (r.resolved_at or r.created_at) <= days(REPORT_DAYS)
        ]
        # 5. Audit log: 24 months.
        audit = AuditLog.objects.filter(created_at__lte=days(AUDIT_DAYS))

        if not dry:
            for listing in rejected:
                listing.delete()  # photos cascade; a signal removes the files
            for listing in stripped:
                listing.images.all().delete()
                listing.lister_name = ""
                listing.lister_phone = ""
                listing.lister_email = ""
                listing.address_private = ""
                listing.admin_notes = ""
                listing.manage_token_hash = ""
                listing.save(update_fields=["lister_name", "lister_phone", "lister_email", "address_private", "admin_notes", "manage_token_hash", "updated_at"])
            for enquiry in enquiries:
                enquiry.seeker_name = enquiry.seeker_phone = enquiry.message = ""
                enquiry.save(update_fields=["seeker_name", "seeker_phone", "message"])
            for report in reports:
                report.reporter_phone = ""
                report.details = ""
                report.save(update_fields=["reporter_phone", "details"])
            audit_count = audit.delete()[0]
        else:
            audit_count = audit.count()

        verb = "Would remove" if dry else "Removed"
        self.stdout.write(f"{verb}: {len(rejected)} rejected listing(s) older than {REJECTED_DAYS} days.")
        self.stdout.write(f"{verb} photos and personal details from {len(stripped)} rented or archived listing(s) older than 12 months.")
        self.stdout.write(f"{verb} personal details from {len(enquiries)} closed enquiries and {len(reports)} closed reports older than 12 months.")
        self.stdout.write(f"{verb} {audit_count} audit log row(s) older than 24 months.")
