import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from hunter.services.pipeline import daily_due, run_all


class Command(BaseCommand):
    help = "Run the scrape and digest pipeline daily from 06:00 Nairobi time."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run now, print the result and exit.")

    def handle(self, *args, **options):
        if options["once"]:
            self.stdout.write(run_all())
            return
        while True:
            try:
                close_old_connections()
                if daily_due():
                    self.stdout.write(run_all())
            except Exception as exc:
                self.stderr.write(f"Scheduler error: {exc!r}")
            self.stdout.flush()
            time.sleep(300)
