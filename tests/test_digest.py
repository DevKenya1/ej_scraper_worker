from unittest import mock

from django.test import TestCase, override_settings

from hunter.models import Lead
from hunter.services.digest import send_digest


@override_settings(RESEND_API_KEY="test-key", DIGEST_TO="to-address")
class DigestTests(TestCase):
    def test_people_asking_get_their_own_section(self):
        Lead.objects.create(source="osm", source_id="1", name="Green Dental", phone="254722123456")
        Lead.objects.create(source="hackernews", source_id="2", name="HN acme", url="https://news.test/item?id=2")
        with mock.patch("requests.post") as post:
            self.assertEqual(send_digest(), "sent: 2 leads, 0 jobs")
        html = post.call_args.kwargs["json"]["html"]
        top, asking = html.split("<h3>People asking for a developer</h3>")
        self.assertIn("Green Dental", top)
        self.assertNotIn("HN acme", top)
        self.assertIn('<a href="https://news.test/item?id=2">HN acme</a>', asking)
        self.assertFalse(Lead.objects.filter(digest_sent=False).exists())
