from html import escape

import requests
from django.conf import settings
from django.db.models import Q

from ..models import Job, Lead

# Leads from these sources with no contact details are people who posted asking for help.
ASKING_SOURCES = ("hackernews", "reddit")


def build_digest():
    new = Lead.objects.filter(digest_sent=False, status="new").order_by("-score")
    asking = Q(source__in=ASKING_SOURCES, phone="", email="")
    leads = list(new.exclude(asking)[:15])
    asks = list(new.filter(asking)[:15])
    jobs = list(Job.objects.filter(digest_sent=False, status="new").order_by("-score")[:15])
    return leads, jobs, asks


def render_html(leads, jobs, asks=()) -> str:
    rows = ""
    if leads:
        rows += "<h3>Top leads (no website)</h3><ul>"
        for l in leads:
            rows += f"<li><b>{escape(l.name)}</b> ({escape(l.category)}, {escape(l.area)}) score {l.score} - {escape(l.phone or l.email)}</li>"
        rows += "</ul>"
    if asks:
        rows += "<h3>People asking for a developer</h3><ul>"
        for a in asks:
            rows += f'<li><a href="{escape(a.url)}">{escape(a.name)}</a></li>'
        rows += "</ul>"
    if jobs:
        rows += "<h3>Matching jobs</h3><ul>"
        for j in jobs:
            rows += f'<li><a href="{escape(j.url)}">{escape(j.title)}</a> - {escape(j.company)} (score {j.score})</li>'
        rows += "</ul>"
    return f"<div style='font-family:Arial,sans-serif'>{rows}<p>Open your admin dashboard to review pitches and mark leads as contacted.</p></div>"


def send_digest() -> str:
    leads, jobs, asks = build_digest()
    if not leads and not jobs and not asks:
        return "nothing new"
    if not (settings.RESEND_API_KEY and settings.DIGEST_TO):
        return "RESEND_API_KEY / DIGEST_TO not set"
    r = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
        json={"from": f"EJ Labs Scraper <{settings.DIGEST_FROM}>", "to": [settings.DIGEST_TO],
              "subject": f"{len(leads) + len(asks)} new leads, {len(jobs)} new jobs",
              "html": render_html(leads, jobs, asks)},
        timeout=30,
    )
    r.raise_for_status()
    Lead.objects.filter(pk__in=[l.pk for l in leads + asks]).update(digest_sent=True)
    Job.objects.filter(pk__in=[j.pk for j in jobs]).update(digest_sent=True)
    return f"sent: {len(leads) + len(asks)} leads, {len(jobs)} jobs"
