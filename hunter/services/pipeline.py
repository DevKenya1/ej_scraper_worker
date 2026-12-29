from django.utils import timezone

from ..models import ScrapeRun
from .digest import send_digest
from .runner import run_jobs, run_leads, run_opportunities

TASKS = {"jobs": run_jobs, "opportunities": run_opportunities, "leads": run_leads}


def run_all() -> str:
    parts = []
    for name, task in TASKS.items():
        try:
            run = task()
            parts.append(f"{name}: {'ok' if run.ok else 'FAILED'} ({run.message})")
        except Exception as exc:
            parts.append(f"{name}: FAILED ({exc})")
    try:
        parts.append(f"digest: {send_digest()}")
    except Exception as exc:
        parts.append(f"digest: FAILED ({exc})")
    summary = "; ".join(parts)[:300]
    ScrapeRun.objects.create(task="daily", message=summary)
    return summary


def daily_due(now=None, hour=6) -> bool:
    local = timezone.localtime(now)   # TIME_ZONE is Africa/Nairobi
    if local.hour < hour:
        return False
    return not ScrapeRun.objects.filter(task="daily", started__date=local.date()).exists()
