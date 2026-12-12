
"""Security version and password reset regression tests."""

from unittest.mock import patch

from django.core.cache import cache
from django.db import transaction
from django.test import TestCase, Client
from django.urls import reverse

from .models import CustomUser, EmailOTP
from .views.password_reset import (
    RESET_REQUEST_KEY,
    RESET_AUTH_KEY,
    account_fingerprint,
)


# ==========================================
# DATABASE SECURITY VERSION TESTS
# ==========================================

class AccountSecurityVersionTests(TestCase):

    def setUp(self):

        self.user = CustomUser.objects.create_user(
            username='security_version_test',
            email='version-test@example.com',
            password='OriginalSecure@123',
        )

    def update_user(self, **fields):

        CustomUser.objects.filter(
            pk=self.user.pk
        ).update(**fields)

        self.user.refresh_from_db()

    def test_initial_security_version(self):

        self.assertEqual(
            self.user.security_version,
            0
        )

    def test_email_change_increments_version(self):

        self.update_user(
            email='changed@example.com'
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

    def test_email_change_and_restore(self):

        original_email = self.user.email

        self.update_user(
            email='changed@example.com'
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            email=original_email
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

    def test_email_verification_increments_version(self):

        self.update_user(
            email_verified=True
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            email_verified=False
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

    def test_password_change_increments_version(self):

        self.user.set_password(
            'ChangedSecure@456'
        )

        self.user.save(
            update_fields=['password']
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.security_version,
            1
        )

    def test_active_status_change_increments_version(self):

        self.update_user(
            is_active=False
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            is_active=True
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

    def test_staff_status_change_increments_version(self):

        self.update_user(
            is_staff=True
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            is_staff=False
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

    def test_superuser_status_change_increments_version(self):

        self.update_user(
            is_superuser=True
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            is_superuser=False
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

    def test_multiple_security_fields_increment_once(self):

        self.update_user(
            is_staff=True,
            is_superuser=True,
            is_active=False,
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

    def test_unchanged_security_fields_preserve_version(self):

        self.update_user(
            email=self.user.email,
            email_verified=self.user.email_verified,
            password=self.user.password,
            is_active=self.user.is_active,
            is_staff=self.user.is_staff,
            is_superuser=self.user.is_superuser,
        )

        self.assertEqual(
            self.user.security_version,
            0
        )

    def test_normal_profile_update_preserves_version(self):

        self.update_user(
            email_verified=True
        )

        original_version = self.user.security_version

        self.user.bio = 'Updated profile bio'

        self.user.save(
            update_fields=['bio']
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        self.assertEqual(
            self.user.bio,
            'Updated profile bio'
        )

    def test_stale_model_save_cannot_reduce_version(self):

        stale_user = CustomUser.objects.get(
            pk=self.user.pk
        )

        self.update_user(
            is_active=False
        )

        self.update_user(
            is_active=True
        )

        self.assertEqual(
            self.user.security_version,
            2
        )

        stale_user.bio = 'Stale model profile update'
        stale_user.save()

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.security_version,
            2
        )

        self.assertEqual(
            self.user.bio,
            'Stale model profile update'
        )

    def test_direct_version_decrease_is_blocked(self):

        self.update_user(
            email_verified=True
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

        self.update_user(
            security_version=0
        )

        self.assertEqual(
            self.user.security_version,
            1
        )

    def test_transaction_rollback_restores_version(self):

        original_email = self.user.email
        original_version = self.user.security_version

        with transaction.atomic():

            self.update_user(
                email='rollback@example.com'
            )

            self.assertEqual(
                self.user.security_version,
                original_version + 1
            )

            transaction.set_rollback(True)

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.email,
            original_email
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

    def test_fingerprint_changes_after_state_restoration(self):

        original_fingerprint = account_fingerprint(
            self.user
        )

        original_email = self.user.email

        self.update_user(
            email='changed@example.com'
        )

        self.update_user(
            email=original_email
        )

        self.assertNotEqual(
            account_fingerprint(self.user),
            original_fingerprint
        )

    def test_profile_update_preserves_fingerprint(self):

        original_fingerprint = account_fingerprint(
            self.user
        )

        self.update_user(
            bio='Normal profile update'
        )

        self.assertEqual(
            account_fingerprint(self.user),
            original_fingerprint
        )


# ==========================================
# PASSWORD RESET SECURITY VERSION TESTS
# ==========================================

class PasswordResetSecurityVersionTests(TestCase):

    OLD_PASSWORD = 'OriginalSecure@123'
    NEW_PASSWORD = 'ReplacementSecure@456'

    def setUp(self):

        cache.clear()
        self.addCleanup(cache.clear)

        self.client = Client(
            HTTP_HOST='127.0.0.1'
        )

        self.email = 'reset-version@example.com'

        self.user = CustomUser.objects.create_user(
            username='reset_version_test',
            email=self.email,
            password=self.OLD_PASSWORD,
            email_verified=True,
        )

        self.forgot_url = reverse(
            'forgot_password'
        )

        self.verify_url = reverse(
            'verify_password_reset_otp'
        )

        self.reset_url = reverse(
            'reset_password'
        )

        self.login_url = reverse(
            'login'
        )

        self.send_patcher = patch(
            'preparation_ab.otp_service.send_email_otp',
            return_value=True,
        )

        self.mock_send = self.send_patcher.start()

        self.addCleanup(
            self.send_patcher.stop
        )

    # ======================================
    # TEST HELPERS
    # ======================================

    def update_user(self, **fields):

        CustomUser.objects.filter(
            pk=self.user.pk
        ).update(**fields)

        self.user.refresh_from_db()

    def request_otp(self):

        response = self.client.post(
            self.forgot_url,
            {'email': self.email}
        )

        self.assertRedirects(
            response,
            self.verify_url,
            fetch_redirect_response=False,
        )

        self.mock_send.assert_called_once()

        pending = self.client.session.get(
            RESET_REQUEST_KEY
        )

        self.assertIsNotNone(pending)

        self.assertEqual(
            pending['user_id'],
            self.user.pk
        )

        self.assertTrue(
            EmailOTP.objects.filter(
                user=self.user,
                purpose='password_reset',
                challenge_id=pending['challenge_id'],
                is_used=False,
            ).exists()
        )

        return self.mock_send.call_args.args[1]

    def verify_otp(self, otp):

        return self.client.post(
            self.verify_url,
            {'otp': otp}
        )

    def authorize_reset(self):

        otp = self.request_otp()

        response = self.verify_otp(otp)

        self.assertRedirects(
            response,
            self.reset_url,
            fetch_redirect_response=False,
        )

        self.assertIn(
            RESET_AUTH_KEY,
            self.client.session
        )

        self.assertNotIn(
            RESET_REQUEST_KEY,
            self.client.session
        )

    def submit_new_password(self):

        return self.client.post(
            self.reset_url,
            {
                'password1': self.NEW_PASSWORD,
                'password2': self.NEW_PASSWORD,
            }
        )

    def assert_password_unchanged(self):

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

        self.assertFalse(
            self.user.check_password(
                self.NEW_PASSWORD
            )
        )

    def assert_authorization_rejected(self):

        response = self.submit_new_password()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            self.client.session
        )

        self.assert_password_unchanged()

    def assert_otp_rejected(self, otp):

        response = self.verify_otp(otp)

        self.assertEqual(
            response.status_code,
            200
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            self.client.session
        )

        self.assert_password_unchanged()

    # ======================================
    # PENDING OTP PROTECTION
    # ======================================

    def test_email_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        self.update_user(
            email='changed@example.com'
        )

        self.update_user(
            email=self.email
        )

        self.assert_otp_rejected(otp)

    def test_active_status_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        self.update_user(
            is_active=False
        )

        self.update_user(
            is_active=True
        )

        self.assert_otp_rejected(otp)

    def test_staff_status_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        self.update_user(
            is_staff=True
        )

        self.update_user(
            is_staff=False
        )

        self.assert_otp_rejected(otp)

    def test_superuser_status_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        self.update_user(
            is_superuser=True
        )

        self.update_user(
            is_superuser=False
        )

        self.assert_otp_rejected(otp)

    def test_verification_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        self.update_user(
            email_verified=False
        )

        self.update_user(
            email_verified=True
        )

        self.assert_otp_rejected(otp)

    def test_password_restoration_invalidates_pending_otp(self):

        otp = self.request_otp()

        original_password_hash = self.user.password

        self.user.set_password(
            'IntermediateSecure@789'
        )

        self.user.save(
            update_fields=['password']
        )

        self.update_user(
            password=original_password_hash
        )

        self.assert_otp_rejected(otp)

    # ======================================
    # RESET AUTHORIZATION PROTECTION
    # ======================================

    def test_email_restoration_invalidates_authorization(self):

        self.authorize_reset()

        self.update_user(
            email='changed@example.com'
        )

        self.update_user(
            email=self.email
        )

        self.assert_authorization_rejected()

    def test_active_status_restoration_invalidates_authorization(self):

        self.authorize_reset()

        self.update_user(
            is_active=False
        )

        self.update_user(
            is_active=True
        )

        self.assert_authorization_rejected()

    def test_staff_status_restoration_invalidates_authorization(self):

        self.authorize_reset()

        self.update_user(
            is_staff=True
        )

        self.update_user(
            is_staff=False
        )

        self.assert_authorization_rejected()

    def test_superuser_status_restoration_invalidates_authorization(self):

        self.authorize_reset()

        self.update_user(
            is_superuser=True
        )

        self.update_user(
            is_superuser=False
        )

        self.assert_authorization_rejected()

    def test_verification_restoration_invalidates_authorization(self):

        self.authorize_reset()

        self.update_user(
            email_verified=False
        )

        self.update_user(
            email_verified=True
        )

        self.assert_authorization_rejected()

    def test_password_restoration_invalidates_authorization(self):

        self.authorize_reset()

        original_password_hash = self.user.password

        self.user.set_password(
            'IntermediateSecure@789'
        )

        self.user.save(
            update_fields=['password']
        )

        self.update_user(
            password=original_password_hash
        )

        self.assert_authorization_rejected()

    # ======================================
    # NORMAL PROFILE UPDATE PROTECTION
    # ======================================

    def test_profile_update_preserves_pending_otp(self):

        otp = self.request_otp()

        original_version = self.user.security_version

        self.update_user(
            bio='Updated during OTP verification'
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        response = self.verify_otp(otp)

        self.assertRedirects(
            response,
            self.reset_url,
            fetch_redirect_response=False,
        )

        self.assertIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def test_profile_update_preserves_authorization(self):

        self.authorize_reset()

        original_version = self.user.security_version

        self.update_user(
            bio='Updated during password reset'
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        response = self.submit_new_password()

        self.assertRedirects(
            response,
            self.login_url,
            fetch_redirect_response=False,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.NEW_PASSWORD
            )
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 1
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def test_rolled_back_change_preserves_authorization(self):

        self.authorize_reset()

        original_version = self.user.security_version

        with transaction.atomic():

            self.update_user(
                is_active=False
            )

            transaction.set_rollback(True)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.is_active
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        response = self.submit_new_password()

        self.assertRedirects(
            response,
            self.login_url,
            fetch_redirect_response=False,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.NEW_PASSWORD
            )
        )
