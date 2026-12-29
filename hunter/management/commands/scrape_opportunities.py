from django.core.management.base import BaseCommand
from hunter.services.runner import run_opportunities


class Command(BaseCommand):
    help = "Find public requests for a developer on Hacker News."

    def handle(self, *a, **kw):
        run = run_opportunities()
        self.stdout.write(f"{'OK' if run.ok else 'FAILED'}: {run.message}")
        if not run.ok:
            raise SystemExit(1)
