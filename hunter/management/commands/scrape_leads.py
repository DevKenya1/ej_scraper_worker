from django.core.management.base import BaseCommand
from hunter.services.runner import run_leads


class Command(BaseCommand):
    help = "Find Nairobi businesses with a phone but no website (OpenStreetMap)."

    def handle(self, *a, **kw):
        run = run_leads()
        self.stdout.write(f"{'OK' if run.ok else 'FAILED'}: {run.message}")
        if not run.ok:
            raise SystemExit(1)
