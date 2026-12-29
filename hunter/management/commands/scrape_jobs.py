from django.core.management.base import BaseCommand
from hunter.services.runner import run_jobs


class Command(BaseCommand):
    help = "Pull matching dev/security/AI jobs from Remotive, RemoteOK and We Work Remotely."

    def handle(self, *a, **kw):
        run = run_jobs()
        self.stdout.write(f"{'OK' if run.ok else 'FAILED'}: {run.message}")
        if not run.ok:
            raise SystemExit(1)
