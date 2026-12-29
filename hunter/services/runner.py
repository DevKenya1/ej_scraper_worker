from .outreach import draft_pitch
from ..models import Job, Lead, ScrapeRun
from ..scrapers import jobs as jobs_scraper
from ..scrapers import opportunities, osm_leads


def run_leads() -> ScrapeRun:
    run = ScrapeRun(task="leads")
    try:
        items = osm_leads.fetch_leads()
        new = 0
        for it in items:
            obj, created = Lead.objects.get_or_create(
                source=it["source"], source_id=it["source_id"],
                # A callable, so a pitch is only written (and paid for) when the lead is new.
                defaults={**it, "pitch": lambda it=it: draft_pitch(it["name"], it["category"])},
            )
            if created:
                new += 1
            else:   # keep status/notes, refresh contact data
                for f in ("phone", "email", "score", "address", "area"):
                    setattr(obj, f, it[f])
                obj.save()
        run.new_items, run.message = new, f"{len(items)} candidates, {new} new"
    except Exception as exc:
        run.ok, run.message = False, str(exc)[:300]
    run.save()
    return run


def run_jobs() -> ScrapeRun:
    run = ScrapeRun(task="jobs")
    try:
        items, errors = jobs_scraper.fetch_jobs()
        new = 0
        for it in items:
            obj, created = Job.objects.get_or_create(url=it["url"][:500], defaults={**it, "url": it["url"][:500]})
            new += created
            if not created:     # keep status, refresh what the gates worked out
                for f in ("kind", "employment_type", "flexible", "score"):
                    setattr(obj, f, it[f])
                obj.save(update_fields=["kind", "employment_type", "flexible", "score"])
        run.new_items = new
        run.message = f"{len(items)} matched, {new} new" + (f" | errors: {'; '.join(errors)}" if errors else "")
        run.ok = not (errors and not items)
    except Exception as exc:
        run.ok, run.message = False, str(exc)[:300]
    run.save()
    return run


def run_opportunities() -> ScrapeRun:
    run = ScrapeRun(task="opportunities")
    try:
        items, errors = opportunities.fetch_opportunities()
        new = 0
        for it in items:
            _, created = Lead.objects.get_or_create(source=it["source"], source_id=it["source_id"], defaults=it)
            new += created
        run.new_items = new
        message = f"{len(items)} matched, {new} new" + (f" | errors: {'; '.join(errors)}" if errors else "")
        run.message = message[:300]
        run.ok = not (errors and not items)
    except opportunities.NoCurrentThread as exc:
        run.message = str(exc)
    except Exception as exc:
        run.ok, run.message = False, str(exc)[:300]
    run.save()
    return run
