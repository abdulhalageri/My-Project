from unittest.mock import patch, Mock

import requests

from django.core.mail import EmailMessage
from django.test import SimpleTestCase, override_settings

from .brevo_email_backend import BrevoEmailBackend


@override_settings(
    BREVO_API_KEY="xkeysib-test-placeholder-not-real",
    DEFAULT_FROM_EMAIL="PlacementHub <sender@example.com>",
)
class BrevoEmailBackendTests(SimpleTestCase):

    def make_message(self):
        return EmailMessage(
            subject="PlacementHub OTP Test",
            body="Your test verification code is 123456.",
            from_email="PlacementHub <sender@example.com>",
            to=["student@example.com"],
        )

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_successful_email_delivery(self, post):
        post.return_value = Mock(status_code=201)

        backend = BrevoEmailBackend()

        self.assertEqual(
            backend.send_messages([self.make_message()]), 1
        )

        post.assert_called_once()

        args, kwargs = post.call_args

        self.assertEqual(
            args[0],
            "https://api.brevo.com/v3/smtp/email",
        )

        self.assertEqual(
            kwargs["headers"]["api-key"],
            "xkeysib-test-placeholder-not-real",
        )

        self.assertEqual(
            kwargs["json"]["sender"]["email"],
            "sender@example.com",
        )

        self.assertEqual(
            kwargs["json"]["to"],
            [{"email": "student@example.com"}],
        )

        self.assertEqual(
            kwargs["json"]["subject"],
            "PlacementHub OTP Test",
        )

        self.assertEqual(
            kwargs["json"]["textContent"],
            "Your test verification code is 123456.",
        )

        self.assertEqual(kwargs["timeout"], 15)
        self.assertFalse(kwargs["allow_redirects"])

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_multiple_messages(self, post):
        post.return_value = Mock(status_code=201)

        backend = BrevoEmailBackend()

        self.assertEqual(
            backend.send_messages([
                self.make_message(),
                self.make_message(),
            ]),
            2,
        )

        self.assertEqual(post.call_count, 2)

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_empty_message_list(self, post):
        self.assertEqual(
            BrevoEmailBackend().send_messages([]), 0
        )
        post.assert_not_called()

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_missing_recipients(self, post):
        message = self.make_message()
        message.to = []

        self.assertEqual(
            BrevoEmailBackend().send_messages([message]), 0
        )
        post.assert_not_called()

    @override_settings(BREVO_API_KEY="")
    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_missing_api_key(self, post):
        with self.assertRaises(RuntimeError):
            BrevoEmailBackend().send_messages([
                self.make_message()
            ])

        post.assert_not_called()

    @override_settings(BREVO_API_KEY="")
    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_missing_api_key_silent_failure(self, post):
        backend = BrevoEmailBackend(fail_silently=True)

        self.assertEqual(
            backend.send_messages([self.make_message()]), 0
        )
        post.assert_not_called()

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_api_rejection(self, post):
        for status in (400, 401, 403, 429, 500, 302):
            with self.subTest(status=status):
                post.return_value = Mock(status_code=status)

                with self.assertRaises(RuntimeError):
                    BrevoEmailBackend().send_messages([
                        self.make_message()
                    ])

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_api_rejection_silent_failure(self, post):
        post.return_value = Mock(status_code=429)

        backend = BrevoEmailBackend(fail_silently=True)

        self.assertEqual(
            backend.send_messages([self.make_message()]), 0
        )

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_network_timeout(self, post):
        post.side_effect = requests.exceptions.Timeout()

        with self.assertRaises(RuntimeError):
            BrevoEmailBackend().send_messages([
                self.make_message()
            ])

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_network_timeout_silent_failure(self, post):
        post.side_effect = requests.exceptions.Timeout()

        backend = BrevoEmailBackend(fail_silently=True)

        self.assertEqual(
            backend.send_messages([self.make_message()]), 0
        )

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_unsupported_attachment(self, post):
        message = self.make_message()
        message.attach("test.txt", "test", "text/plain")

        with self.assertRaises(RuntimeError):
            BrevoEmailBackend().send_messages([message])

        post.assert_not_called()

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_unsupported_cc_and_bcc(self, post):
        for field in ("cc", "bcc"):
            with self.subTest(field=field):
                message = self.make_message()

                setattr(message, field, ["other@example.com"])

                with self.assertRaises(RuntimeError):
                    BrevoEmailBackend().send_messages([message])

        post.assert_not_called()

    @patch("preparation_ab.brevo_email_backend.requests.post")
    def test_sensitive_error_details_not_exposed(self, post):
        post.side_effect = requests.exceptions.RequestException(
            "xkeysib-test-placeholder-not-real"
        )

        with self.assertRaises(RuntimeError) as context:
            BrevoEmailBackend().send_messages([
                self.make_message()
            ])

        self.assertNotIn(
            "xkeysib-test-placeholder-not-real",
            str(context.exception),
        )
