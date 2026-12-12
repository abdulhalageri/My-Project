
"""
Automated security tests for email verification middleware.
"""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


User = get_user_model()


class EmailVerificationMiddlewareTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.unverified_user = User.objects.create_user(
            username='unverifiedstudent',
            email='unverified@example.com',
            password='StrongTest@123',
            email_verified=False,
            phone_verified=False,
        )

        cls.verified_user = User.objects.create_user(
            username='verifiedstudent',
            email='verified@example.com',
            password='StrongTest@123',
            email_verified=True,
            phone_verified=False,
        )

        cls.admin_user = User.objects.create_superuser(
            username='middlewareadmin',
            email='admin@example.com',
            password='StrongAdmin@123',
            email_verified=False,
        )

    def login_unverified(self):
        self.client.force_login(self.unverified_user)

    def login_verified(self):
        self.client.force_login(self.verified_user)

    # ==========================================
    # DASHBOARD ACCESS
    # ==========================================

    def test_unverified_dashboard_access_blocked(self):
        self.login_unverified()

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

    def test_verified_dashboard_access_allowed(self):
        self.login_verified()

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertEqual(response.status_code, 200)

    # ==========================================
    # ACCOUNT MANAGEMENT
    # ==========================================

    def test_unverified_profile_access_allowed(self):
        self.login_unverified()

        response = self.client.get(
            reverse('profile')
        )

        self.assertEqual(response.status_code, 200)

    def test_unverified_profile_edit_allowed(self):
        self.login_unverified()

        response = self.client.get(
            reverse('profile_edit')
        )

        self.assertEqual(response.status_code, 200)

    @patch(
        'preparation_ab.views.email_verification.issue_email_otp'
    )
    def test_unverified_send_email_otp_allowed(
        self,
        mock_issue_otp,
    ):
        self.login_unverified()

        mock_issue_otp.return_value = (
            True,
            'OTP sent successfully.',
            'test-challenge-id',
        )

        response = self.client.post(
            reverse('send_email_verification_otp')
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

        mock_issue_otp.assert_called_once()

        self.assertEqual(
            self.client.session.get(
                'email_verification_challenge_id'
            ),
            'test-challenge-id',
        )

    @patch(
        'preparation_ab.views.email_verification.consume_email_otp'
    )
    def test_unverified_verify_email_otp_allowed(
        self,
        mock_consume_otp,
    ):
        self.login_unverified()

        session = self.client.session

        session['email_verification_challenge_id'] = (
            'test-challenge-id'
        )

        session.save()

        mock_consume_otp.return_value = (
            True,
            'Email verified successfully.',
        )

        response = self.client.post(
            reverse('verify_email_verification_otp'),
            {'otp': '123456'},
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

        mock_consume_otp.assert_called_once()

        self.assertNotIn(
            'email_verification_challenge_id',
            self.client.session,
        )

    # ==========================================
    # PROTECTED MODULES
    # ==========================================

    def test_unverified_protected_modules_blocked(self):
        self.login_unverified()

        protected_urls = [
            'resume_upload',
            'assessment_list',
            'recommendations',
            'mock_interview_list',
            'coding_test_list',
            'coding_test_history',
            'interview_history',
            'legacy_interview_start',
        ]

        for url_name in protected_urls:

            with self.subTest(url_name=url_name):

                response = self.client.get(
                    reverse(url_name)
                )

                self.assertRedirects(
                    response,
                    reverse('profile'),
                    fetch_redirect_response=False,
                )

    def test_unverified_direct_object_urls_blocked(self):
        self.login_unverified()

        protected_urls = [
            ('take_assessment', [1]),
            ('assessment_result', [1]),
            ('coding_test_session', [1]),
            ('coding_test_result', [1]),
            ('mock_interview_result', [1]),
        ]

        for url_name, args in protected_urls:

            with self.subTest(url_name=url_name):

                response = self.client.get(
                    reverse(url_name, args=args)
                )

                self.assertRedirects(
                    response,
                    reverse('profile'),
                    fetch_redirect_response=False,
                )

    # ==========================================
    # API SECURITY
    # ==========================================

    def test_unverified_protected_apis_blocked(self):
        self.login_unverified()

        api_urls = [
            'process_mock_interview',
            'upload_interview_video',
            'proctor_frame',
            'tts_api',
            'submit_coding_test',
            'generate_coding_problem',
        ]

        for url_name in api_urls:

            with self.subTest(url_name=url_name):

                response = self.client.post(
                    reverse(url_name),
                    data='{}',
                    content_type='application/json',
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

                self.assertEqual(
                    response.json()['code'],
                    'email_verification_required',
                )

    def test_unverified_api_get_blocked(self):
        self.login_unverified()

        response = self.client.get(
            reverse('generate_coding_problem')
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            response.json()['code'],
            'email_verification_required',
        )

    def test_unverified_ajax_request_blocked(self):
        self.login_unverified()

        response = self.client.get(
            reverse('dashboard'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 403)

    def test_unverified_json_request_blocked(self):
        self.login_unverified()

        response = self.client.get(
            reverse('dashboard'),
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 403)

    def test_unverified_delete_requests_blocked(self):
        self.login_unverified()

        delete_urls = [
            'delete_resume',
            'delete_mock_interview',
            'delete_coding_submission',
        ]

        for url_name in delete_urls:

            with self.subTest(url_name=url_name):

                response = self.client.post(
                    reverse(url_name, args=[1])
                )

                self.assertEqual(
                    response.status_code,
                    403,
                )

                self.assertEqual(
                    response.json()['code'],
                    'email_verification_required',
                )

    # ==========================================
    # ANONYMOUS ACCESS
    # ==========================================

    def test_anonymous_dashboard_requires_login(self):

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            response.url.startswith(reverse('login'))
        )

    def test_anonymous_registration_allowed(self):

        response = self.client.get(
            reverse('register')
        )

        self.assertEqual(response.status_code, 200)

    def test_anonymous_login_allowed(self):

        response = self.client.get(
            reverse('login')
        )

        self.assertEqual(response.status_code, 200)

    # ==========================================
    # ADMIN SECURITY
    # ==========================================

    def test_unverified_admin_access_preserved(self):

        self.client.force_login(self.admin_user)

        response = self.client.get(
            reverse('admin:index')
        )

        self.assertEqual(response.status_code, 200)

    def test_unverified_student_admin_access_denied(self):
        self.login_unverified()

        response = self.client.get(
            reverse('admin:index')
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

    # ==========================================
    # LOGOUT
    # ==========================================

    def test_unverified_logout_allowed(self):
        self.login_unverified()

        response = self.client.post(
            reverse('logout')
        )

        self.assertRedirects(
            response,
            reverse('login'),
            fetch_redirect_response=False,
        )

        self.assertNotIn(
            '_auth_user_id',
            self.client.session,
        )

    # ==========================================
    # VERIFICATION STATE CHANGES
    # ==========================================

    def test_access_allowed_after_email_verification(self):
        self.login_unverified()

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertEqual(response.status_code, 302)

        User.objects.filter(
            pk=self.unverified_user.pk
        ).update(email_verified=True)

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertEqual(response.status_code, 200)

    def test_access_blocked_after_verification_reset(self):
        self.login_verified()

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertEqual(response.status_code, 200)

        User.objects.filter(
            pk=self.verified_user.pk
        ).update(email_verified=False)

        response = self.client.get(
            reverse('dashboard')
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )
