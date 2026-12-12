
"""Automated functional and security tests for password reset."""

from unittest.mock import patch
from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from .models import CustomUser, EmailOTP
from .views.password_reset import (
    RESET_REQUEST_KEY,
    RESET_AUTH_KEY,
    RATE_LIMIT_WINDOW_SECONDS,
    EMAIL_REQUEST_LIMIT,
    IP_REQUEST_LIMIT,
    SESSION_REQUEST_LIMIT,
    build_rate_limit_key,
    increment_rate_limit,
)


class PasswordResetTests(TestCase):

    OLD_PASSWORD = 'OldSecure!Pass7842'
    NEW_PASSWORD = 'NewSecure!Pass9631'
    TEST_EMAIL = 'reset-test@example.com'

    def setUp(self):

        cache.clear()

        self.client = Client(
            HTTP_HOST='127.0.0.1'
        )

        self.user = CustomUser.objects.create_user(
            username='passwordresettest',
            email=self.TEST_EMAIL,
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

        self.login_url = reverse('login')

        self.test_otp = '583921'

        self.addCleanup(cache.clear)

    # ==========================================
    # TEST HELPERS
    # ==========================================

    def request_otp(self, email=None):

        return self.client.post(
            self.forgot_url,
            {
                'email': email or self.TEST_EMAIL
            }
        )

    def verify_otp(self, otp=None):

        return self.client.post(
            self.verify_url,
            {
                'otp': otp or self.test_otp
            }
        )

    def mock_otp_request(self):

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp',
            return_value=(
                True,
                'OTP sent',
                'test-challenge-id',
            ),
        ):

            return self.request_otp()

    def authorize_reset(self):

        self.mock_otp_request()

        with patch(
            'preparation_ab.views.password_reset.consume_email_otp',
            return_value=(
                True,
                'OTP verified',
            ),
        ):

            response = self.verify_otp()

        self.assertRedirects(
            response,
            self.reset_url,
            fetch_redirect_response=False,
        )

        self.assertIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def reset_password(
        self,
        password1=None,
        password2=None,
    ):

        return self.client.post(
            self.reset_url,
            {
                'password1': (
                    self.NEW_PASSWORD
                    if password1 is None
                    else password1
                ),
                'password2': (
                    self.NEW_PASSWORD
                    if password2 is None
                    else password2
                ),
            }
        )

    # ==========================================
    # PAGE ACCESS TESTS
    # ==========================================

    def test_forgot_password_page_accessible(self):

        response = self.client.get(
            self.forgot_url
        )

        self.assertEqual(
            response.status_code,
            200
        )

    def test_direct_otp_page_access_blocked(self):

        response = self.client.get(
            self.verify_url
        )

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    def test_direct_reset_page_access_blocked(self):

        response = self.client.get(
            self.reset_url
        )

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    def test_unauthorized_reset_post_blocked(self):

        response = self.reset_password()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    # ==========================================
    # EMAIL ELIGIBILITY TESTS
    # ==========================================

    def test_verified_email_otp_request(self):

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp',
            return_value=(
                True,
                'OTP sent',
                'test-challenge-id',
            ),
        ) as mocked_issue:

            response = self.request_otp()

        self.assertRedirects(
            response,
            self.verify_url,
            fetch_redirect_response=False,
        )

        mocked_issue.assert_called_once()

        pending = self.client.session[
            RESET_REQUEST_KEY
        ]

        self.assertEqual(
            pending['user_id'],
            self.user.pk
        )

    def test_unknown_email_generic_response(self):

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp'
        ) as mocked_issue:

            response = self.request_otp(
                'unknown@example.com'
            )

        mocked_issue.assert_not_called()

        self.assertRedirects(
            response,
            self.verify_url,
            fetch_redirect_response=False,
        )

        pending = self.client.session[
            RESET_REQUEST_KEY
        ]

        self.assertIsNone(
            pending['user_id']
        )

    def test_unverified_email_rejected(self):

        self.user.email_verified = False

        self.user.save(
            update_fields=['email_verified']
        )

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp'
        ) as mocked_issue:

            response = self.request_otp()

        mocked_issue.assert_not_called()

        self.assertRedirects(
            response,
            self.verify_url,
            fetch_redirect_response=False,
        )

        self.assertIsNone(
            self.client.session[
                RESET_REQUEST_KEY
            ]['user_id']
        )

    def test_inactive_account_rejected(self):

        self.user.is_active = False

        self.user.save(
            update_fields=['is_active']
        )

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp'
        ) as mocked_issue:

            self.request_otp()

        mocked_issue.assert_not_called()

    def test_staff_account_rejected(self):

        self.user.is_staff = True

        self.user.save(
            update_fields=['is_staff']
        )

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp'
        ) as mocked_issue:

            self.request_otp()

        mocked_issue.assert_not_called()

    def test_superuser_account_rejected(self):

        self.user.is_superuser = True

        self.user.save(
            update_fields=['is_superuser']
        )

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp'
        ) as mocked_issue:

            self.request_otp()

        mocked_issue.assert_not_called()

    def test_invalid_email_format(self):

        response = self.request_otp(
            'invalid-email'
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.assertNotIn(
            RESET_REQUEST_KEY,
            self.client.session
        )

    # ==========================================
    # OTP VERIFICATION TESTS
    # ==========================================

    def test_correct_otp_creates_authorization(self):

        self.authorize_reset()

        self.assertNotIn(
            RESET_REQUEST_KEY,
            self.client.session
        )

    def test_wrong_otp_rejected(self):

        self.mock_otp_request()

        with patch(
            'preparation_ab.views.password_reset.consume_email_otp',
            return_value=(
                False,
                'Invalid OTP',
            ),
        ):

            response = self.verify_otp(
                '111111'
            )

        self.assertEqual(
            response.status_code,
            200
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def test_expired_otp_request_rejected(self):

        self.mock_otp_request()

        session = self.client.session

        pending = session[
            RESET_REQUEST_KEY
        ]

        pending['created_at'] = (
            timezone.now()
            - timedelta(seconds=121)
        ).timestamp()

        session[RESET_REQUEST_KEY] = pending
        session.save()

        with patch(
            'preparation_ab.views.password_reset.consume_email_otp'
        ) as mocked_consume:

            response = self.verify_otp()

        mocked_consume.assert_not_called()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    def test_otp_request_cannot_be_reused(self):

        self.authorize_reset()

        with patch(
            'preparation_ab.views.password_reset.consume_email_otp'
        ) as mocked_consume:

            response = self.verify_otp()

        mocked_consume.assert_not_called()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    def test_cross_session_otp_rejected(self):

        self.mock_otp_request()

        other_client = Client(
            HTTP_HOST='127.0.0.1'
        )

        response = other_client.post(
            self.verify_url,
            {'otp': self.test_otp}
        )

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            other_client.session
        )

    def test_resend_preserves_pending_request(self):

        self.mock_otp_request()

        original_pending = dict(
            self.client.session[
                RESET_REQUEST_KEY
            ]
        )

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp',
            return_value=(
                False,
                'Please wait before requesting another OTP.',
                None,
            ),
        ):

            response = self.request_otp()

        self.assertRedirects(
            response,
            self.verify_url,
            fetch_redirect_response=False,
        )

        self.assertEqual(
            self.client.session[
                RESET_REQUEST_KEY
            ],
            original_pending,
        )

    def test_session_rotated_after_verification(self):

        self.mock_otp_request()

        original_session_key = (
            self.client.session.session_key
        )

        with patch(
            'preparation_ab.views.password_reset.consume_email_otp',
            return_value=(
                True,
                'OTP verified',
            ),
        ):

            self.verify_otp()

        self.assertNotEqual(
            original_session_key,
            self.client.session.session_key,
        )

    # ==========================================
    # PASSWORD RESET TESTS
    # ==========================================

    def test_successful_password_reset(self):

        self.authorize_reset()

        response = self.reset_password()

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

        self.assertFalse(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

        self.assertNotIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def test_password_mismatch_rejected(self):

        self.authorize_reset()

        response = self.reset_password(
            password1=self.NEW_PASSWORD,
            password2='Different!Password783',
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    def test_weak_password_rejected(self):

        self.authorize_reset()

        response = self.reset_password(
            password1='123',
            password2='123',
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    def test_same_password_rejected(self):

        self.authorize_reset()

        response = self.reset_password(
            password1=self.OLD_PASSWORD,
            password2=self.OLD_PASSWORD,
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.assertIn(
            RESET_AUTH_KEY,
            self.client.session
        )

    def test_empty_password_rejected(self):

        self.authorize_reset()

        response = self.reset_password(
            password1='',
            password2='',
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    def test_password_length_limit(self):

        self.authorize_reset()

        long_password = 'A' * 129

        response = self.reset_password(
            password1=long_password,
            password2=long_password,
        )

        self.assertEqual(
            response.status_code,
            200
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    def test_expired_authorization_rejected(self):

        self.authorize_reset()

        session = self.client.session

        authorization = session[
            RESET_AUTH_KEY
        ]

        authorization['created_at'] = (
            timezone.now()
            - timedelta(seconds=301)
        ).timestamp()

        session[RESET_AUTH_KEY] = authorization
        session.save()

        response = self.reset_password()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.OLD_PASSWORD
            )
        )

    def test_authorization_cannot_be_reused(self):

        self.authorize_reset()

        self.reset_password()

        response = self.reset_password(
            password1='AnotherSecure!Pass891',
            password2='AnotherSecure!Pass891',
        )

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(
                self.NEW_PASSWORD
            )
        )

    def test_email_change_invalidates_authorization(self):

        self.authorize_reset()

        self.user.email = 'changed@example.com'
        self.user.email_verified = False

        self.user.save(
            update_fields=[
                'email',
                'email_verified',
            ]
        )

        response = self.reset_password()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    def test_password_change_invalidates_authorization(self):

        self.authorize_reset()

        self.user.set_password(
            'ExternallyChanged!Pass783'
        )

        self.user.save(
            update_fields=['password']
        )

        response = self.reset_password()

        self.assertRedirects(
            response,
            self.forgot_url,
            fetch_redirect_response=False,
        )

    # ==========================================
    # RATE LIMITING TESTS
    # ==========================================

    def test_email_rate_limit(self):

        with patch(
            'preparation_ab.views.password_reset.issue_email_otp',
            return_value=(
                False,
                'OTP unavailable',
                None,
            ),
        ) as mocked_issue:

            for _ in range(
                EMAIL_REQUEST_LIMIT + 1
            ):

                self.request_otp()

        self.assertEqual(
            mocked_issue.call_count,
            EMAIL_REQUEST_LIMIT,
        )

    def test_ip_rate_limit(self):

        for _ in range(IP_REQUEST_LIMIT):

            self.assertTrue(
                increment_rate_limit(
                    'request_ip',
                    '127.0.0.1',
                    IP_REQUEST_LIMIT,
                )
            )

        self.assertFalse(
            increment_rate_limit(
                'request_ip',
                '127.0.0.1',
                IP_REQUEST_LIMIT,
            )
        )

    def test_session_rate_limit(self):

        for _ in range(
            SESSION_REQUEST_LIMIT
        ):

            self.assertTrue(
                increment_rate_limit(
                    'request_session',
                    'test-session',
                    SESSION_REQUEST_LIMIT,
                )
            )

        self.assertFalse(
            increment_rate_limit(
                'request_session',
                'test-session',
                SESSION_REQUEST_LIMIT,
            )
        )

    def test_rate_limit_identifiers_are_isolated(self):

        self.assertTrue(
            increment_rate_limit(
                'request_email',
                'first@example.com',
                1,
            )
        )

        self.assertFalse(
            increment_rate_limit(
                'request_email',
                'first@example.com',
                1,
            )
        )

        self.assertTrue(
            increment_rate_limit(
                'request_email',
                'second@example.com',
                1,
            )
        )

    # ==========================================
    # CSRF PROTECTION TESTS
    # ==========================================

    def test_forgot_password_requires_csrf(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='127.0.0.1',
        )

        response = csrf_client.post(
            self.forgot_url,
            {'email': self.TEST_EMAIL}
        )

        self.assertEqual(
            response.status_code,
            403
        )

    def test_otp_verification_requires_csrf(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='127.0.0.1',
        )

        response = csrf_client.post(
            self.verify_url,
            {'otp': self.test_otp}
        )

        self.assertEqual(
            response.status_code,
            403
        )

    def test_password_reset_requires_csrf(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='127.0.0.1',
        )

        response = csrf_client.post(
            self.reset_url,
            {
                'password1': self.NEW_PASSWORD,
                'password2': self.NEW_PASSWORD,
            }
        )

        self.assertEqual(
            response.status_code,
            403
        )
