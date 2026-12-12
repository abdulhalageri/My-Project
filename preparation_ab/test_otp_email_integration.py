
from django.test import TestCase
from django.core import mail
from django.core import mail as django_mail

from .otp_service import send_email_otp


class OTPEmailIntegrationTests(TestCase):

    def test_password_reset_email_delivery(self):
        result = send_email_otp(
            'student@example.com',
            '123456',
            'password_reset'
        )

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        email = mail.outbox[0]

        self.assertEqual(
            email.subject,
            'PlacementHub - Password Reset OTP'
        )

        self.assertEqual(
            email.to,
            ['student@example.com']
        )

        self.assertIn('123456', email.body)
        self.assertIn('2 minutes', email.body)

    def test_email_verification_delivery(self):
        result = send_email_otp(
            'student@example.com',
            '654321',
            'email_verification'
        )

        self.assertTrue(result)
        self.assertEqual(len(mail.outbox), 1)

        email = mail.outbox[0]

        self.assertEqual(
            email.subject,
            'PlacementHub - Email Verification OTP'
        )

        self.assertIn('654321', email.body)

    def test_invalid_purpose_is_rejected(self):
        with self.assertRaises(ValueError):
            send_email_otp(
                'student@example.com',
                '123456',
                'invalid'
            )

    
    def test_email_delivery_failure_propagates(self):
        from unittest.mock import patch

        with patch(
            'preparation_ab.otp_service.send_mail',
            side_effect=OSError('Simulated email delivery failure')
        ):
            with self.assertRaisesRegex(
                OSError,
                'Simulated email delivery failure'
            ):
                send_email_otp(
                    'student@example.com',
                    '123456',
                    'password_reset'
                )

