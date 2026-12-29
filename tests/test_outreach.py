from unittest import mock

import requests
from django.test import TestCase, override_settings

from hunter.models import Job, Lead
from hunter.services.outreach import PROPOSAL_PROMPT, draft_pitch, draft_proposal
from hunter.services.runner import run_leads

AI_TEXT = "Habari, I saw you bake wedding cakes. Fancy a quick chat? Reply STOP to opt out."


def reply(text):
    return mock.Mock(**{"json.return_value": {"content": [{"type": "text", "text": text}]}})


@override_settings(ANTHROPIC_API_KEY="", PORTFOLIO_URL="https://portfolio.test")
class TemplateTests(TestCase):
    def test_template_used_without_a_key(self):
        with mock.patch("requests.post") as post:
            for offer in ("website", "consulting", "security", "ai"):
                text = draft_pitch("Mama Cakes", offer=offer)
                for part in ("Mama Cakes", "STOP", "https://portfolio.test"):
                    self.assertIn(part, text)
        post.assert_not_called()


@override_settings(ANTHROPIC_API_KEY="test-key", ANTHROPIC_MODEL="claude-haiku-5-5")
class AiPitchTests(TestCase):
    def test_ai_text_used(self):
        with mock.patch("requests.post", return_value=reply(AI_TEXT)) as post:
            self.assertEqual(draft_pitch("Mama Cakes", description="Wedding cakes", offer="ai"), AI_TEXT)
        sent = post.call_args.kwargs
        self.assertEqual(sent["json"]["model"], "claude-haiku-5-5")
        self.assertEqual((sent["json"]["max_tokens"], sent["timeout"]), (400, 40))
        self.assertEqual(sent["headers"]["anthropic-version"], "2023-06-01")
        self.assertIn("Wedding cakes", sent["json"]["messages"][0]["content"])
        self.assertIn("practical automation", sent["json"]["messages"][0]["content"])

    def test_fallback_on_failure_empty_or_no_opt_out(self):
        for outcome in ({"side_effect": requests.ConnectionError("down")}, {"return_value": reply("")},
                        {"return_value": reply("Hi, want a website?")}):
            with mock.patch("requests.post", **outcome), self.assertLogs("hunter.services.outreach", "WARNING"):
                text = draft_pitch("Mama Cakes")
            self.assertIn("Mama Cakes", text)
            self.assertIn("STOP", text)

    def test_scrape_only_writes_pitches_for_new_leads(self):
        item = dict(source="osm", source_id="node/1", name="Green Dental", category="dentist", area="", address="",
                    phone="254722123456", email="", score=50)
        with mock.patch("hunter.scrapers.osm_leads.fetch_leads", return_value=[item]), \
             mock.patch("requests.post", return_value=reply(AI_TEXT)) as post:
            run_leads()
            run_leads()
        self.assertEqual(post.call_count, 1)
        self.assertEqual(Lead.objects.get().pitch, AI_TEXT)


JOB = ("Django developer", "Acme", "Rebuild our booking system.", "python, django")
PROPOSAL = "Hello Acme, your booking system rebuild caught my eye. Shall we have a short call?"


@override_settings(ANTHROPIC_API_KEY="", PORTFOLIO_URL="https://portfolio.test", SCRAPER_API_KEY="testkey")
class ProposalTests(TestCase):
    def test_template_without_a_key(self):
        with mock.patch("requests.post") as post:
            text = draft_proposal(*JOB)
        post.assert_not_called()
        for part in ("Django developer", "Acme", "https://portfolio.test", "UTC+3"):
            self.assertIn(part, text)

    @override_settings(ANTHROPIC_API_KEY="test-key", ANTHROPIC_MODEL="claude-haiku-5-5")
    def test_ai_text_used(self):
        with mock.patch("requests.post", return_value=reply(PROPOSAL)) as post:
            self.assertEqual(draft_proposal(*JOB), PROPOSAL)
        sent = post.call_args.kwargs["json"]
        self.assertEqual((sent["model"], sent["system"]), ("claude-haiku-5-5", PROPOSAL_PROMPT))
        for part in JOB:
            self.assertIn(part, sent["messages"][0]["content"])

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_fallback_on_failure_or_empty(self):
        for outcome in ({"side_effect": requests.ConnectionError("down")}, {"return_value": reply("")}):
            with mock.patch("requests.post", **outcome), self.assertLogs("hunter.services.outreach", "WARNING"):
                self.assertIn("https://portfolio.test", draft_proposal(*JOB))

    def test_endpoint_saves_and_returns_the_job(self):
        job = Job.objects.create(source="x", url="https://x/1", title="Django developer", company="Acme", kind="contract")
        path = f"/api/jobs/{job.pk}/proposal/"
        self.assertEqual(self.client.post(path).status_code, 401)
        auth = {"HTTP_AUTHORIZATION": "Bearer testkey"}
        r = self.client.post(path, **auth)
        job.refresh_from_db()
        self.assertEqual(r.status_code, 200)
        self.assertIn("Django developer", job.proposal)
        self.assertEqual(r.json()["proposal"], job.proposal)
        self.assertEqual(self.client.post("/api/jobs/999999/proposal/", **auth).status_code, 404)


@override_settings(SCRAPER_API_KEY="testkey", ANTHROPIC_API_KEY="")
class LeadApiTests(TestCase):
    def post(self, path, body, **headers):
        headers.setdefault("HTTP_AUTHORIZATION", "Bearer testkey")
        return self.client.post(path, body, content_type="application/json", **headers)

    def test_create_lead(self):
        r = self.post("/api/leads/", {"name": "Mama Cakes", "description": "Wedding cakes", "phone": "0712 345 678"})
        self.assertEqual(r.status_code, 201)
        data = r.json()
        self.assertEqual((data["phone"], data["score"], data["offer"], data["source"]),
                         ("254712345678", 70, "website", "manual"))
        self.assertIn("STOP", data["pitch"])
        self.assertTrue(data["whatsapp"].startswith("https://wa.me/254712345678?text="))

        r = self.post(f"/api/leads/{data['id']}/pitch/", {"offer": "security"})
        self.assertEqual((r.status_code, r.json()["offer"]), (200, "security"))
        self.assertIn("security check", r.json()["pitch"])

        self.post(f"/api/leads/{data['id']}/", {"description": "x" * 3000, "pitch": "My own words"})
        lead = Lead.objects.get()
        self.assertEqual((len(lead.description), lead.pitch), (2000, "My own words"))

    def test_bad_requests(self):
        base = {"name": "Mama Cakes", "description": "Wedding cakes"}
        r = self.post("/api/leads/", {**base, "phone": "020 2222 222"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Kenyan mobile", r.json()["error"])
        for body in ({"name": "No description"}, {**base, "offer": "x"}, {**base, "source": "x"},
                     {**base, "url": "javascript:alert(1)"}, "[]", "nope"):
            self.assertEqual(self.post("/api/leads/", body).status_code, 400, body)
        self.assertEqual(self.post("/api/leads/", base, HTTP_AUTHORIZATION="Bearer wrong").status_code, 401)
        self.assertEqual(Lead.objects.count(), 0)
