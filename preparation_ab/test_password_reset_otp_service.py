
"""Additional password reset OTP security tests."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from .models import CustomUser, EmailOTP

from .otp_service import (
    issue_email_otp,
    consume_email_otp,
    OTP_RESEND_SECONDS,
)

from .views.password_reset import RESET_REQUEST_KEY


class PasswordResetOTPServiceSecurityTests(TestCase):

    def setUp(self):

        self.email = 'security-test@example.com'
        self.session_key = 'security-test-session'
        self.purpose = 'password_reset'

        self.user = CustomUser.objects.create_user(
            username='otp_security_test',
            email=self.email,
            password='SecureTestPassword@123',
            email_verified=True,
        )

        self.delivery_patcher = patch(
            'preparation_ab.otp_service.send_email_otp',
            return_value=True,
        )

        self.mock_send = self.delivery_patcher.start()

        self.addCleanup(
            self.delivery_patcher.stop
        )

        cache.clear()
        self.addCleanup(cache.clear)

    # ==========================================
    # TEST HELPERS
    # ==========================================

    def issue(self, **overrides):

        arguments = {
            'user_id': self.user.pk,
            'purpose': self.purpose,
            'session_key': self.session_key,
            'expected_email': self.email,
        }

        arguments.update(overrides)

        return issue_email_otp(**arguments)

    def consume(
        self,
        challenge_id,
        otp,
        **overrides
    ):

        arguments = {
            'challenge_id': challenge_id,
            'entered_otp': otp,
            'user_id': self.user.pk,
            'purpose': self.purpose,
            'session_key': self.session_key,
        }

        arguments.update(overrides)

        return consume_email_otp(**arguments)

    def issue_valid_otp(self):

        success, message, challenge_id = self.issue()

        self.assertTrue(success, message)
        self.assertIsNotNone(challenge_id)

        otp = self.mock_send.call_args.args[1]

        return challenge_id, otp

    def assert_issue_rejected(self, **overrides):

        success, message, challenge_id = self.issue(
            **overrides
        )

        self.assertFalse(success)
        self.assertIsNone(challenge_id)

        self.mock_send.assert_not_called()

        self.assertFalse(
            EmailOTP.objects.filter(
                user=self.user
            ).exists()
        )

    # ==========================================
    # 1. EXPECTED EMAIL SECURITY
    # ==========================================

    def test_expected_email_mismatch_rejected(self):

        self.assert_issue_rejected(
            expected_email='different@example.com'
        )

    def test_expected_email_normalization(self):

        success, message, challenge_id = self.issue(
            expected_email='  SECURITY-TEST@EXAMPLE.COM  '
        )

        self.assertTrue(success, message)
        self.assertIsNotNone(challenge_id)

        self.mock_send.assert_called_once()

        self.assertEqual(
            self.mock_send.call_args.args[0],
            self.email
        )

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertEqual(
            record.email,
            self.email
        )

    def test_empty_expected_email_rejected(self):

        self.assert_issue_rejected(
            expected_email='   '
        )

    def test_invalid_expected_email_type_rejected(self):

        self.assert_issue_rejected(
            expected_email=12345
        )

    def test_legacy_call_without_expected_email(self):

        success, message, challenge_id = issue_email_otp(
            user_id=self.user.pk,
            purpose=self.purpose,
            session_key=self.session_key,
        )

        self.assertTrue(success, message)
        self.assertIsNotNone(challenge_id)

        self.mock_send.assert_called_once()

    # ==========================================
    # 2. ACCOUNT ELIGIBILITY SECURITY
    # ==========================================

    def test_inactive_user_cannot_receive_reset_otp(self):

        self.user.is_active = False

        self.user.save(
            update_fields=['is_active']
        )

        self.assert_issue_rejected()

    def test_staff_user_cannot_receive_reset_otp(self):

        self.user.is_staff = True

        self.user.save(
            update_fields=['is_staff']
        )

        self.assert_issue_rejected()

    def test_superuser_cannot_receive_reset_otp(self):

        self.user.is_superuser = True

        self.user.save(
            update_fields=['is_superuser']
        )

        self.assert_issue_rejected()

    def test_unusable_password_blocks_otp_issuance(self):

        self.user.set_unusable_password()

        self.user.save(
            update_fields=['password']
        )

        self.assert_issue_rejected()

    def test_unusable_password_blocks_otp_consumption(self):

        challenge_id, otp = self.issue_valid_otp()

        self.user.set_unusable_password()

        self.user.save(
            update_fields=['password']
        )

        success, message = self.consume(
            challenge_id,
            otp
        )

        self.assertFalse(success)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)

    # ==========================================
    # 3. EMAIL CHANGE SECURITY
    # ==========================================

    def test_email_change_before_issuance_rejected(self):

        self.user.email = 'changed@example.com'

        self.user.save(
            update_fields=['email']
        )

        # Keep the original expected email.
        # Simulate an account email change after
        # the initial eligibility lookup.

        self.assert_issue_rejected()

    def test_email_change_after_issuance_rejected(self):

        challenge_id, otp = self.issue_valid_otp()

        self.user.email = 'changed@example.com'

        self.user.save(
            update_fields=['email']
        )

        success, message = self.consume(
            challenge_id,
            otp
        )

        self.assertFalse(success)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertEqual(
            record.email,
            self.email
        )

        self.assertFalse(record.is_used)

    # ==========================================
    # 4. OTP REPLACEMENT SECURITY
    # ==========================================

    def test_new_otp_invalidates_previous_otp(self):

        old_challenge, old_otp = self.issue_valid_otp()

        EmailOTP.objects.filter(
            challenge_id=old_challenge
        ).update(
            last_sent_at=timezone.now() - timedelta(
                seconds=OTP_RESEND_SECONDS + 1
            )
        )

        new_challenge, new_otp = self.issue_valid_otp()

        self.assertNotEqual(
            old_challenge,
            new_challenge
        )

        old_record = EmailOTP.objects.get(
            challenge_id=old_challenge
        )

        self.assertTrue(old_record.is_used)

        success, message = self.consume(
            old_challenge,
            old_otp
        )

        self.assertFalse(success)

        success, message = self.consume(
            new_challenge,
            new_otp
        )

        self.assertTrue(success, message)

    # ==========================================
    # 5. EMAIL DELIVERY FAILURE SECURITY
    # ==========================================

    def test_failed_email_delivery_invalidates_otp(self):

        self.mock_send.return_value = False

        success, message, challenge_id = self.issue()

        self.assertFalse(success)
        self.assertIsNone(challenge_id)

        record = EmailOTP.objects.get(
            user=self.user,
            purpose=self.purpose,
        )

        self.assertTrue(record.is_used)

        otp = self.mock_send.call_args.args[1]

        success, message = self.consume(
            record.challenge_id,
            otp
        )

        self.assertFalse(success)

    def test_email_delivery_exception_invalidates_otp(self):

        self.mock_send.side_effect = RuntimeError(
            'Simulated email delivery failure'
        )

        with self.assertLogs(
            'preparation_ab.otp_service',
            level='WARNING'
        ):

            success, message, challenge_id = self.issue()

        self.assertFalse(success)
        self.assertIsNone(challenge_id)

        record = EmailOTP.objects.get(
            user=self.user,
            purpose=self.purpose,
        )

        self.assertTrue(record.is_used)

    # ==========================================
    # 6. CROSS-PURPOSE SECURITY
    # ==========================================

    def test_reset_otp_cannot_verify_email(self):

        challenge_id, otp = self.issue_valid_otp()

        self.user.email_verified = False

        self.user.save(
            update_fields=['email_verified']
        )

        success, message = self.consume(
            challenge_id,
            otp,
            purpose='email_verification',
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertFalse(
            self.user.email_verified
        )

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)

    def test_verification_otp_cannot_reset_password(self):

        self.user.email_verified = False

        self.user.save(
            update_fields=['email_verified']
        )

        success, message, challenge_id = self.issue(
            purpose='email_verification'
        )

        self.assertTrue(success, message)

        otp = self.mock_send.call_args.args[1]

        self.user.email_verified = True

        self.user.save(
            update_fields=['email_verified']
        )

        success, message = self.consume(
            challenge_id,
            otp,
            purpose='password_reset',
        )

        self.assertFalse(success)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)

    # ==========================================
    # 7. SESSION SECURITY
    # ==========================================

    def test_empty_session_blocks_otp_issuance(self):

        self.assert_issue_rejected(
            session_key=''
        )

    def test_empty_session_blocks_otp_consumption(self):

        challenge_id, otp = self.issue_valid_otp()

        success, message = self.consume(
            challenge_id,
            otp,
            session_key=''
        )

        self.assertFalse(success)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)

    # ==========================================
    # 8. PASSWORD RESET VIEW INTEGRATION
    # ==========================================

    def test_email_change_between_lookup_and_issuance(self):

        client = Client(
            HTTP_HOST='127.0.0.1'
        )

        original_email = self.email

        def simulate_email_change(**kwargs):

            # Simulate a verified email change after
            # the view has fetched the eligible user
            # but before the OTP service fetches it.

            CustomUser.objects.filter(
                pk=self.user.pk
            ).update(
                email='race-changed@example.com',
                email_verified=True,
            )

            self.assertEqual(
                kwargs.get('expected_email'),
                original_email
            )

            # Call the actual OTP service.

            return issue_email_otp(**kwargs)

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp',
            side_effect=simulate_email_change,
        ) as mock_issue:

            response = client.post(
                reverse('forgot_password'),
                {'email': original_email},
            )

        mock_issue.assert_called_once()

        self.assertRedirects(
            response,
            reverse('verify_password_reset_otp'),
            fetch_redirect_response=False,
        )

        self.mock_send.assert_not_called()

        self.assertFalse(
            EmailOTP.objects.filter(
                user=self.user,
                purpose='password_reset',
            ).exists()
        )

        pending = client.session.get(
            RESET_REQUEST_KEY
        )

        self.assertIsNotNone(pending)

        self.assertIsNone(
            pending['user_id']
        )

        self.assertEqual(
            pending['email'],
            original_email
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.email,
            'race-changed@example.com'
        )
