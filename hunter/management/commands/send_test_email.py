from html import escape

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from hunter.models import Job, Lead, ScrapeRun


def render_html() -> str:
    now = timezone.localtime().strftime("%Y-%m-%d %H:%M:%S %Z")
    run = ScrapeRun.objects.order_by("-started").first()
    last = f"task: {run.task}, ok: {run.ok}, message: {run.message}" if run else "no runs yet"
    return (
        "<div style='font-family:Arial,sans-serif'>"
        f"<p>Nairobi time: {escape(now)}</p>"
        f"<p>Leads: {Lead.objects.count()}<br>Jobs: {Job.objects.count()}</p>"
        f"<p>Last scrape run: {escape(last)}</p>"
        "</div>"
    )


class Command(BaseCommand):
    help = "Send one test email through Resend to DIGEST_TO."

    def handle(self, *args, **options):
        missing = [name for name in ("RESEND_API_KEY", "DIGEST_TO") if not getattr(settings, name)]
        if missing:
            raise CommandError(f"Missing setting(s): {', '.join(missing)}")
        try:
            r = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json={"from": f"EJ Labs Scraper <{settings.DIGEST_FROM}>", "to": [settings.DIGEST_TO],
                      "subject": "EJ Labs Scraper: test email",
                      "html": render_html()},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise CommandError(f"Request to Resend failed: {exc}")
        self.stdout.write(f"Resend response status: {r.status_code}")
        if not 200 <= r.status_code < 300:
            raise CommandError(f"Resend error: {r.text}")
