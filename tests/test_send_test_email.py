from io import StringIO
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

CONFIG = {"RESEND_API_KEY": "test-key", "DIGEST_FROM": "from-address", "DIGEST_TO": "to-address"}


@override_settings(**CONFIG)
@patch("requests.post")
class SendTestEmailTests(TestCase):
    def test_missing_config(self, post):
        for name in ("RESEND_API_KEY", "DIGEST_TO"):
            with self.subTest(name), override_settings(**{name: ""}):
                with self.assertRaisesMessage(CommandError, name) as ctx:
                    call_command("send_test_email", stdout=StringIO())
                self.assertEqual(ctx.exception.returncode, 1)
        post.assert_not_called()

    def test_success(self, post):
        post.return_value = Mock(status_code=200, text="")
        out = StringIO()
        call_command("send_test_email", stdout=out)
        self.assertIn("200", out.getvalue())
        post.assert_called_once()
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["subject"], "EJ Labs Scraper: test email")
        self.assertEqual(payload["to"], ["to-address"])
        self.assertIn("no runs yet", payload["html"])

    def test_failure(self, post):
        post.return_value = Mock(status_code=422, text="invalid sender")
        out = StringIO()
        with self.assertRaisesMessage(CommandError, "invalid sender") as ctx:
            call_command("send_test_email", stdout=out)
        self.assertEqual(ctx.exception.returncode, 1)
        self.assertIn("422", out.getvalue())
