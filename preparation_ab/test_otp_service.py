
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from .models import CustomUser, EmailOTP
from .otp_service import issue_email_otp, consume_email_otp


# ==========================================
# EXISTING EMAIL OTP FLOW TESTS
# ==========================================

class EmailOTPTests(TestCase):

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_email_otp_flow(self, mock_send):

        mock_send.return_value = True

        user = CustomUser.objects.create_user(
            username='email_otp_test',
            email='otp_test@example.com',
            password='TestPassword@123',
            email_verified=True
        )

        session_key = 'test-session-key'

        success, message, challenge_id = issue_email_otp(
            user.pk,
            'password_reset',
            session_key
        )

        self.assertTrue(success, message)

        otp = mock_send.call_args.args[1]

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertNotEqual(record.otp_hash, otp)

        # Wrong session
        success, _ = consume_email_otp(
            challenge_id,
            otp,
            user.pk,
            'password_reset',
            'wrong-session'
        )

        self.assertFalse(success)

        # Wrong OTP
        wrong_otp = '000000' if otp != '000000' else '111111'

        success, _ = consume_email_otp(
            challenge_id,
            wrong_otp,
            user.pk,
            'password_reset',
            session_key
        )

        self.assertFalse(success)

        record.refresh_from_db()
        self.assertEqual(record.attempts, 1)

        # Correct OTP
        success, message = consume_email_otp(
            challenge_id,
            otp,
            user.pk,
            'password_reset',
            session_key
        )

        self.assertTrue(success, message)

        record.refresh_from_db()
        self.assertTrue(record.is_used)

        # Reused OTP
        success, _ = consume_email_otp(
            challenge_id,
            otp,
            user.pk,
            'password_reset',
            session_key
        )

        self.assertFalse(success)


# ==========================================
# EXISTING EMAIL OTP SECURITY TESTS
# ==========================================

class EmailOTPSecurityTests(TestCase):

    def setUp(self):

        self.user = CustomUser.objects.create_user(
            username='otp_security_test',
            email='security_test@example.com',
            password='TestPassword@123',
            email_verified=True
        )

        self.session_key = 'security-test-session'

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_expired_otp(self, mock_send):

        mock_send.return_value = True

        success, message, challenge_id = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertTrue(success, message)

        otp = mock_send.call_args.args[1]

        EmailOTP.objects.filter(
            challenge_id=challenge_id
        ).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIn('expired', message.lower())

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_maximum_attempts(self, mock_send):

        mock_send.return_value = True

        success, message, challenge_id = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertTrue(success, message)

        otp = mock_send.call_args.args[1]

        wrong_otp = '000000' if otp != '000000' else '111111'

        for _ in range(5):

            success, _ = consume_email_otp(
                challenge_id,
                wrong_otp,
                self.user.pk,
                'password_reset',
                self.session_key
            )

            self.assertFalse(success)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertEqual(record.attempts, 5)

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIn('maximum attempts', message.lower())

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_resend_cooldown(self, mock_send):

        mock_send.return_value = True

        success, message, _ = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertTrue(success, message)

        success, message, _ = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIn('wait', message.lower())
        self.assertEqual(mock_send.call_count, 1)

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_resend_limit(self, mock_send):

        mock_send.return_value = True

        for _ in range(4):

            success, message, challenge_id = issue_email_otp(
                self.user.pk,
                'password_reset',
                self.session_key
            )

            self.assertTrue(success, message)

            EmailOTP.objects.filter(
                challenge_id=challenge_id
            ).update(
                last_sent_at=timezone.now() - timedelta(seconds=61)
            )

        success, message, _ = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIn('limit', message.lower())
        self.assertEqual(mock_send.call_count, 4)

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_unverified_email_rejected(self, mock_send):

        self.user.email_verified = False

        self.user.save(
            update_fields=['email_verified']
        )

        success, _, challenge_id = issue_email_otp(
            self.user.pk,
            'password_reset',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIsNone(challenge_id)
        mock_send.assert_not_called()


# ==========================================
# NEW EMAIL VERIFICATION SECURITY TESTS
# ==========================================

class EmailVerificationTests(TestCase):

    def setUp(self):

        self.user = CustomUser.objects.create_user(
            username='email_verification_test',
            email='verification@example.com',
            password='TestPassword@123',
            email_verified=False
        )

        self.session_key = 'email-verification-session'

    def issue_verification_otp(self, mock_send):

        mock_send.return_value = True

        success, message, challenge_id = issue_email_otp(
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertTrue(success, message)
        self.assertIsNotNone(challenge_id)

        otp = mock_send.call_args.args[1]

        return challenge_id, otp

    # ======================================
    # TEST 1: SUCCESSFUL EMAIL VERIFICATION
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_successful_email_verification(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertTrue(success, message)

        self.user.refresh_from_db()

        self.assertTrue(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertTrue(record.is_used)

    # ======================================
    # TEST 2: WRONG OTP
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_wrong_otp_does_not_verify_email(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        wrong_otp = '000000' if otp != '000000' else '111111'

        success, _ = consume_email_otp(
            challenge_id,
            wrong_otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertFalse(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)
        self.assertEqual(record.attempts, 1)

    # ======================================
    # TEST 3: WRONG SESSION
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_wrong_session_cannot_verify_email(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        success, _ = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            'wrong-session-key'
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertFalse(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)
        self.assertEqual(record.attempts, 0)

    # ======================================
    # TEST 4: DUPLICATE VERIFIED EMAIL
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_duplicate_verified_email_blocked(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        existing_user = CustomUser.objects.create_user(
            username='existing_verified_user',
            email='VERIFICATION@example.com',
            password='TestPassword@123',
            email_verified=True
        )

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)

        self.assertEqual(
            message,
            "Unable to verify this email address."
        )

        self.user.refresh_from_db()
        existing_user.refresh_from_db()

        self.assertFalse(self.user.email_verified)
        self.assertTrue(existing_user.email_verified)

    # ======================================
    # TEST 5: OTP CONSUMPTION ROLLBACK
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_duplicate_verification_rolls_back_otp(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        CustomUser.objects.create_user(
            username='duplicate_verified_user',
            email=self.user.email,
            password='TestPassword@123',
            email_verified=True
        )

        success, _ = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertFalse(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)
        self.assertEqual(record.attempts, 0)

    # ======================================
    # TEST 6: ALREADY VERIFIED EMAIL
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_already_verified_email_rejected(self, mock_send):

        self.user.email_verified = True

        self.user.save(
            update_fields=['email_verified']
        )

        success, message, challenge_id = issue_email_otp(
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)
        self.assertIsNone(challenge_id)

        self.assertIn(
            'already verified',
            message.lower()
        )

        mock_send.assert_not_called()

    # ======================================
    # TEST 7: OTP REUSE PREVENTION
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_verification_otp_cannot_be_reused(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertTrue(success, message)

        success, _ = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertTrue(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertTrue(record.is_used)

    # ======================================
    # TEST 8: EMAIL CHANGED AFTER OTP ISSUE
    # ======================================

    @patch('preparation_ab.otp_service.send_email_otp')
    def test_old_otp_cannot_verify_changed_email(self, mock_send):

        challenge_id, otp = self.issue_verification_otp(
            mock_send
        )

        self.user.email = 'new-email@example.com'

        self.user.save(
            update_fields=['email']
        )

        success, _ = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            'email_verification',
            self.session_key
        )

        self.assertFalse(success)

        self.user.refresh_from_db()

        self.assertFalse(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertFalse(record.is_used)
