from django.core.management.base import BaseCommand
from hunter.services.digest import send_digest


class Command(BaseCommand):
    help = "Email yourself a summary of new leads and jobs."

    def handle(self, *a, **kw):
        self.stdout.write(send_digest())
