import os
import sqlite3
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "Save a dated backup (database and photos) into BACKUP_DIR and keep only the newest few."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default="", help="Where to save backups (default: BACKUP_DIR or ./backups).")
        parser.add_argument("--keep", type=int, default=14, help="How many backups to keep (default 14).")

    def handle(self, *args, **options):
        folder = Path(options["dir"] or os.environ.get("BACKUP_DIR", "").strip() or settings.BASE_DIR / "backups")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
        target = folder / f"zimkhaya-{stamp}.zip"
        counter = 2
        while target.exists():
            target = folder / f"zimkhaya-{stamp}-{counter}.zip"
            counter += 1

        database = settings.DATABASES["default"]
        db_file = Path(str(database.get("NAME", "")))
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            if "sqlite" in database["ENGINE"] and db_file.is_file():
                snapshot = folder / f".snapshot-{stamp}.sqlite3"
                source, copy = sqlite3.connect(str(db_file)), sqlite3.connect(str(snapshot))
                try:
                    source.backup(copy)  # a consistent copy even while the site is running
                finally:
                    copy.close()
                    source.close()
                archive.write(snapshot, "db.sqlite3")
                snapshot.unlink()
            else:
                self.stdout.write(self.style.WARNING("The database is not a SQLite file, so it is not in this backup. Use pg_dump for PostgreSQL."))
            media = Path(settings.MEDIA_ROOT)
            count = 0
            if media.exists():
                for path in media.rglob("*"):
                    if path.is_file():
                        archive.write(path, "media/" + path.relative_to(media).as_posix())
                        count += 1
        try:
            os.chmod(target, 0o600)  # backups hold private phone numbers
        except OSError:
            pass

        backups = sorted(folder.glob("zimkhaya-*.zip"), key=lambda p: (p.stat().st_mtime_ns, p.name))
        for old in backups[: max(len(backups) - max(options["keep"], 1), 0)]:
            old.unlink()
        size = target.stat().st_size / 1024 / 1024
        self.stdout.write(self.style.SUCCESS(f"Saved {target} ({size:.1f} MB, {count} photo files). Copy it somewhere off this server."))
