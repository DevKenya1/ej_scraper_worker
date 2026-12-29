import json
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ["DJANGO_DEBUG"] = "true"
os.environ["SCRAPER_API_KEY"] = "testkey"

from django.test import TestCase, Client, override_settings

from hunter.api import job_dict
from hunter.models import Job, Lead, ScrapeRun
from hunter.scrapers import jobs, osm_leads
from hunter.scrapers.common import normalize_ke_phone
from hunter.services.pipeline import daily_due
from hunter.services.runner import run_jobs, run_leads
from unittest import mock


ELEMENTS = [
    {"type": "node", "id": 1, "lat": -1.28, "lon": 36.82,
     "tags": {"name": "Green Dental", "amenity": "dentist", "phone": "+254 722 123 456", "addr:street": "Moi Ave"}},
    {"type": "node", "id": 2, "tags": {"name": "Has Site", "shop": "bakery", "phone": "0711000000", "website": "https://x.co.ke"}},
    {"type": "node", "id": 3, "tags": {"name": "No Contact", "shop": "kiosk"}},
    {"type": "way", "id": 4, "center": {"lat": -1.3, "lon": 36.8}, "tags": {"name": "Sunrise School", "amenity": "school", "contact:phone": "0733 000 111"}},
]


class PhoneTests(TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_ke_phone("+254 722 123 456"), "254722123456")
        self.assertEqual(normalize_ke_phone("0711000000"), "254711000000")
        self.assertEqual(normalize_ke_phone("0733 000 111; 0700 111 222"), "254733000111")
        self.assertEqual(normalize_ke_phone("020 2222 222"), "")
        self.assertEqual(normalize_ke_phone(""), "")


class DailyDueTests(TestCase):
    def test_daily_due(self):
        nairobi = ZoneInfo("Africa/Nairobi")
        before = datetime(2026, 12, 29, 5, 59, tzinfo=nairobi)
        after = datetime(2026, 12, 29, 6, 0, tzinfo=nairobi)
        self.assertFalse(daily_due(before))
        self.assertTrue(daily_due(after))
        run = ScrapeRun.objects.create(task="daily")
        ScrapeRun.objects.filter(pk=run.pk).update(started=after)   # started is auto_now_add
        self.assertFalse(daily_due(after))


class ParseTests(TestCase):
    def test_only_sites_missing_and_reachable(self):
        out = osm_leads.parse_elements(ELEMENTS)
        self.assertEqual({l["name"] for l in out}, {"Green Dental", "Sunrise School"})
        self.assertTrue(all(l["phone"] for l in out))

    def test_job_scoring(self):
        self.assertGreaterEqual(jobs.score_job("Junior Django Developer", "python", ""), 20)
        self.assertEqual(jobs.score_job("Principal Engineer", "django", ""), 0)
        self.assertLess(jobs.score_job("Barista", "", ""), 20)

    def test_remotive_parser(self):
        data = {"jobs": [{"url": "https://r/1", "title": "Django dev", "company_name": "A", "tags": ["python"],
                          "publication_date": "2026-12-20T10:00:00", "description": "<p>hi</p>"}]}
        self.assertEqual(jobs.parse_remotive(data)[0]["title"], "Django dev")


def make_job(**overrides):
    job = dict(source="remotive", url="https://r/1", title="Django developer", company="A", location="Worldwide",
               tags="python", salary="", posted_at=datetime.now(timezone.utc), summary="Build web apps.",
               text="Build web apps.", declared_type="full_time")
    return {**job, **overrides}


class JobGateTests(TestCase):
    def assertKept(self, **overrides):
        kept = jobs.filter_jobs([make_job(**overrides)])
        self.assertEqual(len(kept), 1, overrides)
        return kept[0]

    def assertDropped(self, **overrides):
        self.assertEqual(jobs.filter_jobs([make_job(**overrides)]), [], overrides)

    def test_contract_goes_to_contract_lane(self):
        for overrides in (dict(declared_type="contract"), dict(declared_type="Freelance"), dict(declared_type="consulting"),
                          dict(declared_type="", title="Django developer (Contract)"),
                          dict(declared_type="", text="A full-time, 6-month contract."),
                          dict(declared_type="", title="Django consultant")):
            job = self.assertKept(**overrides)
            self.assertEqual((job["kind"], job["employment_type"]), ("contract", ""), overrides)
        self.assertEqual(self.assertKept()["kind"], "employment")

    def test_internship_and_temporary_still_rejected(self):
        for kind in ("internship", "temporary"):
            self.assertDropped(declared_type=kind)
        self.assertDropped(declared_type="contract", title="Django intern")
        self.assertDropped(declared_type="", title="Temporary Django contractor")
        self.assertDropped(declared_type="", text="An internship on a contract basis.")

    def test_contract_lane_gates(self):
        self.assertDropped(declared_type="contract", location="USA")
        self.assertDropped(declared_type="contract", text="Contractors must be located in Canada.")
        self.assertDropped(declared_type="contract", posted_at=datetime.now(timezone.utc) - timedelta(days=30))
        self.assertDropped(declared_type="contract", title="Developer", tags="", text="Django and React.")
        self.assertDropped(declared_type="contract", title="Backend developer", tags="", summary="", text="")
        self.assertDropped(declared_type="contract", title="Director of Django")

    def test_keyword_needed_in_title_or_tags(self):
        self.assertDropped(title="Compensation Analyst", tags="", summary="", text="Python, Django and React.")
        self.assertKept(title="Developer", tags="django, react")

    def test_senior_titles_rejected(self):
        for title in ("Senior Staff Django Developer", "Principal Python Engineer", "Director, React",
                      "Head of Python", "Vice President, Django"):
            self.assertDropped(title=title)

    def test_duplicates_removed(self):
        kept = jobs.filter_jobs([make_job(url="https://r/1", declared_type="contract"), make_job(url="https://r/2"),
                                 make_job(url="https://r/3", title="DJANGO  developer"), make_job(url="https://r/4", company="B")])
        self.assertEqual([(j["company"], j["kind"]) for j in kept], [("A", "employment"), ("B", "employment")])

    def test_unknown_type_rejected(self):
        self.assertDropped(declared_type="")
        self.assertDropped(declared_type="other")

    def test_type_read_from_text(self):
        self.assertEqual(self.assertKept(declared_type="", text="A full time role.")["employment_type"], "full_time")

    def test_part_time_accepted(self):
        self.assertEqual(self.assertKept(declared_type="part_time")["employment_type"], "part_time")
        self.assertEqual(self.assertKept(declared_type="", text="Part-time role.")["employment_type"], "part_time")

    def test_us_only_rejected(self):
        self.assertDropped(location="US only")
        self.assertDropped(location="USA")
        self.assertDropped(text="This role is US only.")
        self.assertDropped(text="Open to US residents.")
        self.assertDropped(text="You must be located in Germany.")
        self.assertDropped(location="South Africa")

    def test_open_locations_accepted(self):
        for location in ("Remote", "", "Anywhere in the World", "Global", "Africa", "Kenya", "EMEA"):
            self.assertKept(location=location)
        self.assertKept(text="Join us only if you love Django.")

    def test_old_undated_weak_and_senior_rejected(self):
        self.assertDropped(posted_at=datetime.now(timezone.utc) - timedelta(days=30))
        self.assertDropped(posted_at=None)
        self.assertDropped(title="Barista", tags="")
        self.assertDropped(title="Principal Django developer")
        self.assertDropped(text="x " * 400 + "Requires 10+ years.")

    def test_scored_on_full_description_but_summary_stays_short(self):
        long_text = "x " * 400 + "We use Django and React."
        job = self.assertKept(title="React developer", tags="", summary=long_text[:400], text=long_text)
        self.assertEqual(job["summary"], long_text[:400])
        self.assertNotIn("text", job)

    def test_flexible_detected(self):
        plain = self.assertKept()
        flex = self.assertKept(text="x " * 400 + "We offer flexible hours.")
        self.assertFalse(plain["flexible"])
        self.assertTrue(flex["flexible"])
        self.assertEqual(flex["score"], plain["score"] + 12)
        self.assertFalse(self.assertKept(text="You will write async Python.")["flexible"])


def hn(n, comment, parent=100):
    return {"objectID": str(n), "parent_id": parent, "created_at_i": int(time.time()), "comment_text": comment}


class HiringThreadTests(TestCase):
    def test_thread_must_be_recent(self):
        story = {"objectID": "100", "title": "Ask HN: Who is hiring? (now)", "created_at_i": int(time.time())}
        wanted = {"objectID": "7", "title": "Ask HN: Who wants to be hired?", "created_at_i": int(time.time())}
        self.assertEqual(jobs.find_hiring_thread({"hits": [wanted, story]}), "100")
        self.assertEqual(jobs.find_hiring_thread({"hits": [{**story, "created_at_i": 0}]}), "")

    def test_only_remote_contract_comments(self):
        data = {"hits": [
            hn(1, "Acme | Django and React developer | REMOTE | Contract<p>Build things."),
            hn(2, "Onsite Co | Django developer | Nairobi | Contract"),
            hn(3, "Perm Co | Django developer | REMOTE | Full-time"),
            hn(4, "No Co | Django developer | REMOTE<p>No contractors please."),
            hn(5, "Acme | Is this remote contract?", parent=1),
            hn(6, "US Co | Python developer | REMOTE (US) | Freelance"),
            hn(7, "Location: Abuja<p>Remote: Yes<p>Willing to relocate: Yes<p>Django and React, contract"),
        ]}
        found = jobs.parse_hn_hiring(data, "100")
        self.assertEqual([j["company"] for j in found], ["Acme", "US Co"])
        [job] = jobs.filter_jobs(found)     # the US-only one fails the Kenya gate
        self.assertEqual((job["company"], job["kind"], job["source"]), ("Acme", "contract", "hackernews"))


class JobSaveTests(TestCase):
    def test_fields_saved_and_in_api_output(self):
        found = jobs.filter_jobs([make_job(declared_type="part_time", text="Work from anywhere.")])
        with mock.patch("hunter.scrapers.jobs.fetch_jobs", return_value=(found, [])):
            self.assertTrue(run_jobs().ok)
        out = job_dict(Job.objects.get())
        self.assertEqual((out["employment_type"], out["flexible"], out["kind"]), ("part_time", True, "employment"))

    @override_settings(SCRAPER_API_KEY="testkey")
    def test_kind_filter(self):
        for kind in ("employment", "contract"):
            Job.objects.create(source="x", url=f"https://x/{kind}", title=kind, kind=kind)
        r = self.client.get("/api/jobs/?kind=contract", HTTP_AUTHORIZATION="Bearer testkey")
        self.assertEqual([j["title"] for j in r.json()["results"]], ["contract"])


@override_settings(SCRAPER_API_KEY="testkey", ANTHROPIC_API_KEY="")
class RunnerApiTests(TestCase):
    def test_run_is_idempotent_and_keeps_status(self):
        with mock.patch("hunter.scrapers.osm_leads.fetch_leads", return_value=osm_leads.parse_elements(ELEMENTS)):
            self.assertEqual(run_leads().new_items, 2)
            Lead.objects.filter(name="Green Dental").update(status="contacted")
            self.assertEqual(run_leads().new_items, 0)
        self.assertEqual(Lead.objects.get(name="Green Dental").status, "contacted")
        self.assertIn("STOP", Lead.objects.get(name="Green Dental").pitch)

    def test_api_auth_and_update(self):
        with mock.patch("hunter.scrapers.osm_leads.fetch_leads", return_value=osm_leads.parse_elements(ELEMENTS)):
            run_leads()
        c = Client()
        self.assertEqual(c.get("/api/leads/").status_code, 401)
        self.assertEqual(c.get("/api/leads/", HTTP_AUTHORIZATION="Bearer wrong").status_code, 401)
        r = c.get("/api/leads/", HTTP_AUTHORIZATION="Bearer testkey")
        self.assertEqual(r.status_code, 200)
        first = r.json()["results"][0]
        self.assertTrue(first["whatsapp"].startswith("https://wa.me/254"))
        r = c.post(f'/api/leads/{first["id"]}/', json.dumps({"status": "contacted"}), content_type="application/json",
                   HTTP_AUTHORIZATION="Bearer testkey")
        self.assertEqual(r.status_code, 200)
        r = c.post(f'/api/leads/{first["id"]}/', json.dumps({"status": "hacked"}), content_type="application/json",
                   HTTP_AUTHORIZATION="Bearer testkey")
        self.assertEqual(r.status_code, 400)
