import hmac
import json
import threading
import uuid

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import Job, Lead, ScrapeRun
from .scrapers.common import normalize_ke_phone
from .services.outreach import draft_pitch, draft_proposal, whatsapp_link
from .services.pipeline import TASKS, run_all


def _authorized(request) -> bool:
    key = settings.SCRAPER_API_KEY
    got = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return bool(key) and hmac.compare_digest(got, key)


def protected(view):
    def wrapper(request, *a, **kw):
        if not _authorized(request):
            return JsonResponse({"error": "unauthorized"}, status=401)
        return view(request, *a, **kw)
    wrapper.__name__ = view.__name__
    return csrf_exempt(wrapper)


def lead_dict(l: Lead) -> dict:
    return {
        "id": l.id, "name": l.name, "category": l.category, "area": l.area, "address": l.address,
        "phone": l.phone, "email": l.email, "score": l.score, "status": l.status, "notes": l.notes,
        "pitch": l.pitch, "whatsapp": whatsapp_link(l.phone, l.pitch),
        "map": f"https://www.openstreetmap.org/?mlat={l.lat}&mlon={l.lon}#map=18/{l.lat}/{l.lon}" if l.lat else "",
        "description": l.description, "offer": l.offer, "source": l.source, "url": l.url,
        "first_seen": l.first_seen.isoformat(),
    }


def job_dict(j: Job) -> dict:
    return {
        "id": j.id, "title": j.title, "company": j.company, "location": j.location, "tags": j.tags,
        "salary": j.salary, "url": j.url, "score": j.score, "status": j.status, "source": j.source,
        "summary": j.summary, "employment_type": j.employment_type, "flexible": j.flexible, "kind": j.kind, "proposal": j.proposal,
        "posted_at": j.posted_at.isoformat() if j.posted_at else None,
    }


def _json_object(request):
    """The request body as a dict, or None if it is not a JSON object."""
    try:
        body = json.loads(request.body or "{}")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _bad(message):
    return JsonResponse({"error": message}, status=400)


def _create_lead(request):
    body = _json_object(request)
    if body is None:
        return _bad("bad json")
    text = {k: str(body.get(k) or "").strip() for k in ("name", "description", "phone", "offer", "source", "url")}
    if not text["name"] or not text["description"]:
        return _bad("name and description are required")
    offer = text["offer"] or Lead.Offer.WEBSITE
    source = text["source"] or Lead.Source.MANUAL
    if offer not in Lead.Offer.values:
        return _bad("bad offer")
    if source not in Lead.Source.values:
        return _bad("bad source")
    if text["url"] and not text["url"].lower().startswith(("http://", "https://")):
        return _bad("The link must start with http:// or https://")
    phone = normalize_ke_phone(text["phone"])
    if text["phone"] and not phone:
        return _bad("That phone number doesn't look like a Kenyan mobile. Try a format like 0712 345 678.")
    name, description = text["name"][:200], text["description"][:2000]
    lead = Lead.objects.create(
        source=source, source_id=uuid.uuid4().hex, name=name, description=description, phone=phone,
        offer=offer, url=text["url"][:500], score=70,
        pitch=draft_pitch(name, description=description, offer=offer),
    )
    return JsonResponse(lead_dict(lead), status=201)


@protected
@require_http_methods(["GET", "POST"])
def leads_list(request):
    if request.method == "POST":
        return _create_lead(request)
    qs = Lead.objects.all()
    status = request.GET.get("status")
    if status:
        qs = qs.filter(status=status)
    qs = qs.filter(score__gte=int(request.GET.get("min_score", 0) or 0))
    return JsonResponse({"results": [lead_dict(l) for l in qs[:200]]})


@protected
@require_http_methods(["GET"])
def jobs_list(request):
    qs = Job.objects.all()
    status = request.GET.get("status")
    if status:
        qs = qs.filter(status=status)
    kind = request.GET.get("kind")
    if kind:
        qs = qs.filter(kind=kind)
    return JsonResponse({"results": [job_dict(j) for j in qs[:200]]})


def _update(model, allowed_status, request, pk):
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "bad json"}, status=400)
    obj = model.objects.filter(pk=pk).first()
    if not obj:
        return JsonResponse({"error": "not found"}, status=404)
    if "status" in body:
        if body["status"] not in allowed_status:
            return JsonResponse({"error": "bad status"}, status=400)
        obj.status = body["status"]
    if "notes" in body and hasattr(obj, "notes"):
        obj.notes = str(body["notes"])[:2000]
    if "pitch" in body and hasattr(obj, "pitch"):
        obj.pitch = str(body["pitch"])[:2000]
    if "description" in body and hasattr(obj, "description"):
        obj.description = str(body["description"])[:2000]
    obj.save()
    return JsonResponse({"ok": True})


@protected
@require_http_methods(["POST"])
def lead_update(request, pk):
    return _update(Lead, {c[0] for c in Lead.Status.choices}, request, pk)


@protected
@require_http_methods(["POST"])
def lead_pitch(request, pk):
    body = _json_object(request)
    if body is None:
        return _bad("bad json")
    lead = Lead.objects.filter(pk=pk).first()
    if not lead:
        return JsonResponse({"error": "not found"}, status=404)
    offer = body.get("offer") or lead.offer
    if offer not in Lead.Offer.values:
        return _bad("bad offer")
    lead.offer = offer
    lead.pitch = draft_pitch(lead.name, lead.category, lead.description, offer)
    lead.save(update_fields=["offer", "pitch", "last_seen"])
    return JsonResponse(lead_dict(lead))


@protected
@require_http_methods(["POST"])
def job_update(request, pk):
    return _update(Job, {c[0] for c in Job.Status.choices}, request, pk)


@protected
@require_http_methods(["POST"])
def job_proposal(request, pk):
    job = Job.objects.filter(pk=pk).first()
    if not job:
        return JsonResponse({"error": "not found"}, status=404)
    job.proposal = draft_proposal(job.title, job.company, job.summary, job.tags)
    job.save(update_fields=["proposal"])
    return JsonResponse(job_dict(job))


@protected
@require_http_methods(["GET"])
def stats(request):
    last = ScrapeRun.objects.first()
    return JsonResponse({
        "leads_total": Lead.objects.count(), "leads_new": Lead.objects.filter(status="new").count(),
        "jobs_total": Job.objects.count(), "jobs_new": Job.objects.filter(status="new").count(),
        "last_run": {"task": last.task, "ok": last.ok, "message": last.message, "at": last.started.isoformat()} if last else None,
    })


def _run_in_thread(func):
    try:
        func()
    finally:
        connection.close()   # each thread opens its own DB connection


@protected
@require_http_methods(["POST"])
def run_now(request):
    try:
        task = json.loads(request.body or "{}").get("task")
    except (ValueError, AttributeError):
        return JsonResponse({"error": "bad json"}, status=400)
    if task not in ["all", *TASKS]:
        return JsonResponse({"error": "unknown task"}, status=400)
    func = run_all if task == "all" else TASKS[task]
    threading.Thread(target=_run_in_thread, args=(func,), daemon=True).start()
    return JsonResponse({"started": task}, status=202)


@csrf_exempt
@require_http_methods(["GET"])
def health(request):
    return JsonResponse({"ok": True})
