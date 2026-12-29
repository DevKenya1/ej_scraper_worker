import time
from unittest import mock

from django.test import TestCase

from hunter.models import Lead
from hunter.scrapers import opportunities as opp
from hunter.services.pipeline import TASKS
from hunter.services.runner import run_opportunities

HN_STORIES = {"hits": [
    {"objectID": "200", "title": "Ask HN: Who is hiring?"},
    {"objectID": "100", "title": "Ask HN: Freelancer? Seeking freelancer?", "created_at_i": int(time.time())},
    {"objectID": "50", "title": "Ask HN: Freelancer? Seeking freelancer?"},
]}
HN_COMMENTS = {"hits": [
    {"objectID": "1", "parent_id": 100, "author": "acme",
     "comment_text": "SEEKING FREELANCER | Acme | Remote<p>We need a Django developer." + " more" * 300},
    {"objectID": "2", "parent_id": 100, "author": "dev", "comment_text": "SEEKING WORK | React and Django"},
    {"objectID": "3", "parent_id": 1, "author": "reply", "comment_text": "Is the website role open?"},
    {"objectID": "4", "parent_id": 100, "author": "other", "comment_text": "SEEKING FREELANCER | Need a plumber"},
    {"objectID": "5", "parent_id": 100, "author": "shop", "comment_text": "SEEKING CLIENTS | I build websites"},
]}


class OpportunityParserTests(TestCase):
    def test_hn(self):
        thread = opp.find_hn_thread(HN_STORIES)
        self.assertEqual(thread, "100")
        [lead] = opp.parse_hn(HN_COMMENTS, thread)
        self.assertEqual((lead["source"], lead["source_id"], lead["offer"]), ("hackernews", "1", "consulting"))
        self.assertEqual(lead["name"], "HN acme: SEEKING FREELANCER | Acme | Remote")
        self.assertEqual(lead["url"], "https://news.ycombinator.com/item?id=1")
        self.assertEqual(len(lead["description"]), 700)
        self.assertEqual((lead["score"], lead["pitch"]), (60, ""))

    def test_old_or_missing_thread_is_not_current(self):
        old = {"hits": [{"objectID": "9", "title": "Ask HN: Freelancer? Seeking freelancer?", "created_at_i": 0}]}
        for data in (old, {"hits": []}):
            with self.assertRaises(opp.NoCurrentThread):
                opp.find_hn_thread(data)


class RunOpportunitiesTests(TestCase):
    def test_saves_new_leads_once(self):
        found = opp.parse_hn(HN_COMMENTS, "100")
        with mock.patch.object(opp, "fetch_hn", return_value=found):
            run = run_opportunities()
            again = run_opportunities()
        self.assertTrue(run.ok)
        self.assertEqual((run.new_items, again.new_items, Lead.objects.count()), (1, 0, 1))
        self.assertIn("opportunities", TASKS)

    def test_stale_thread_is_ok(self):
        with mock.patch.object(opp, "fetch_hn", side_effect=opp.NoCurrentThread("no current freelancer thread")):
            run = run_opportunities()
        self.assertEqual((run.ok, run.message), (True, "no current freelancer thread"))

    def test_fetch_error_is_failed(self):
        with mock.patch.object(opp, "fetch_hn", side_effect=RuntimeError("down")):
            run = run_opportunities()
        self.assertFalse(run.ok)
        self.assertIn("hackernews: down", run.message)
