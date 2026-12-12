
"""HTTP integration tests for Django admin account security."""

from datetime import timedelta

from django.forms.widgets import MultiWidget
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from .models import CustomUser, EmailOTP, PhoneOTP
from .otp_service import generate_challenge_id, hash_otp


class AdminHTTPSecurityTests(TestCase):

    OLD_EMAIL = 'verified@example.com'
    NEW_EMAIL = 'changed@example.com'

    OLD_PHONE = '9876543210'
    NEW_PHONE = '9876543211'

    TEST_OTP = '583921'

    def setUp(self):

        self.client = Client(
            HTTP_HOST='127.0.0.1'
        )

        self.admin_user = CustomUser.objects.create_superuser(
            username='http_security_admin',
            email='admin@example.com',
            password='AdminSecure@123',
        )

        self.user = CustomUser.objects.create_user(
            username='http_security_user',
            email=self.OLD_EMAIL,
            password='OriginalSecure@123',
            phone=self.OLD_PHONE,
            email_verified=True,
            phone_verified=True,
        )

        self.change_url = reverse(
            'admin:preparation_ab_customuser_change',
            args=[self.user.pk],
        )

        self.client.force_login(
            self.admin_user
        )

    # ======================================
    # TEST HELPERS
    # ======================================

    def get_admin_form_data(self):

        response = self.client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        form = response.context[
            'adminform'
        ].form

        data = {}

        for name, field in form.fields.items():

            if field.disabled:
                continue

            if name == 'profile_picture':
                continue

            bound_field = form[name]

            value = bound_field.value()

            widget = field.widget

            # Handle Django Admin split date/time
            # widgets and other MultiWidget fields.

            if isinstance(widget, MultiWidget):

                widget_context = widget.get_context(
                    bound_field.html_name,
                    value,
                    {},
                )

                subwidgets = widget_context[
                    'widget'
                ]['subwidgets']

                for subwidget in subwidgets:

                    subwidget_name = subwidget['name']

                    subwidget_value = subwidget['value']

                    data[subwidget_name] = (
                        ''
                        if subwidget_value is None
                        else subwidget_value
                    )

                continue

            # Handle ordinary form fields.

            if value is None:
                continue

            if isinstance(value, bool):

                if value:
                    data[name] = 'on'

            elif isinstance(value, (list, tuple)):

                data[name] = list(value)

            else:

                data[name] = value

        data['_save'] = 'Save'

        return data

    def admin_post(self, **changes):

        data = self.get_admin_form_data()

        data.update(changes)

        response = self.client.post(
            self.change_url,
            data=data,
        )

        self.user.refresh_from_db()

        return response

    def assert_admin_save_success(self, response):

        if response.status_code == 200:

            form = response.context[
                'adminform'
            ].form

            self.fail(
                f'Admin form was not saved. '
                f'Form errors: {form.errors.as_json()}'
            )

        self.assertEqual(
            response.status_code,
            302,
        )

    def create_email_otp(self):

        challenge_id = generate_challenge_id()

        return EmailOTP.objects.create(
            challenge_id=challenge_id,
            user=self.user,
            email=self.user.email,
            purpose='password_reset',
            session_key='admin-http-email-session',
            otp_hash=hash_otp(
                challenge_id,
                self.TEST_OTP,
            ),
            expires_at=(
                timezone.now()
                + timedelta(seconds=120)
            ),
            is_used=False,
        )

    def create_phone_otp(self):

        challenge_id = generate_challenge_id()

        return PhoneOTP.objects.create(
            challenge_id=challenge_id,
            user=self.user,
            phone=self.user.phone,
            purpose='password_reset',
            session_key='admin-http-phone-session',
            otp_hash=hash_otp(
                challenge_id,
                self.TEST_OTP,
            ),
            expires_at=(
                timezone.now()
                + timedelta(seconds=120)
            ),
            is_used=False,
        )

    # ======================================
    # ADMIN PAGE ACCESS
    # ======================================

    def test_superuser_can_access_change_page(self):

        response = self.client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

    def test_anonymous_user_cannot_access_change_page(self):

        self.client.logout()

        response = self.client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assertIn(
            reverse('admin:login'),
            response.url,
        )

    def test_normal_user_cannot_access_change_page(self):

        self.client.force_login(
            self.user
        )

        response = self.client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assertIn(
            reverse('admin:login'),
            response.url,
        )

    def test_staff_without_permission_cannot_edit_user(self):

        staff_user = CustomUser.objects.create_user(
            username='restricted_staff',
            email='staff@example.com',
            password='StaffSecure@123',
            is_staff=True,
        )

        self.client.force_login(
            staff_user
        )

        response = self.client.post(
            self.change_url,
            {
                'email': self.NEW_EMAIL,
                '_save': 'Save',
            },
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.email,
            self.OLD_EMAIL,
        )

        self.assertTrue(
            self.user.email_verified
        )

    # ======================================
    # EMAIL SECURITY
    # ======================================

    def test_http_email_change_resets_verification(self):

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            email=self.NEW_EMAIL
        )

        self.assert_admin_save_success(
            response
        )

        self.assertEqual(
            self.user.email,
            self.NEW_EMAIL,
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 1,
        )

    def test_http_email_change_invalidates_otp(self):

        otp = self.create_email_otp()

        response = self.admin_post(
            email=self.NEW_EMAIL
        )

        self.assert_admin_save_success(
            response
        )

        otp.refresh_from_db()

        self.assertTrue(
            otp.is_used
        )

    # ======================================
    # PHONE SECURITY
    # ======================================

    def test_http_phone_change_resets_verification(self):

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            phone=self.NEW_PHONE
        )

        self.assert_admin_save_success(
            response
        )

        self.assertEqual(
            self.user.phone,
            self.NEW_PHONE,
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

    def test_http_phone_change_invalidates_otp(self):

        otp = self.create_phone_otp()

        response = self.admin_post(
            phone=self.NEW_PHONE
        )

        self.assert_admin_save_success(
            response
        )

        otp.refresh_from_db()

        self.assertTrue(
            otp.is_used
        )

    # ======================================
    # COMBINED CONTACT CHANGES
    # ======================================

    def test_http_both_contact_changes_invalidate_otps(self):

        email_otp = self.create_email_otp()
        phone_otp = self.create_phone_otp()

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            email=self.NEW_EMAIL,
            phone=self.NEW_PHONE,
        )

        self.assert_admin_save_success(
            response
        )

        email_otp.refresh_from_db()
        phone_otp.refresh_from_db()

        self.assertFalse(
            self.user.email_verified
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertTrue(
            email_otp.is_used
        )

        self.assertTrue(
            phone_otp.is_used
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 1,
        )

    # ======================================
    # NORMAL PROFILE UPDATE
    # ======================================

    def test_http_profile_update_preserves_security(self):

        email_otp = self.create_email_otp()
        phone_otp = self.create_phone_otp()

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            first_name='Updated',
            bio='Updated through Django admin',
        )

        self.assert_admin_save_success(
            response
        )

        email_otp.refresh_from_db()
        phone_otp.refresh_from_db()

        self.assertEqual(
            self.user.first_name,
            'Updated',
        )

        self.assertEqual(
            self.user.bio,
            'Updated through Django admin',
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertFalse(
            email_otp.is_used
        )

        self.assertFalse(
            phone_otp.is_used
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

    # ======================================
    # FORGED SECURITY FIELDS
    # ======================================

    def test_http_forged_verification_fields_are_ignored(self):

        CustomUser.objects.filter(
            pk=self.user.pk
        ).update(
            email_verified=False,
            phone_verified=False,
        )

        self.user.refresh_from_db()

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            email_verified='on',
            phone_verified='on',
            security_version='9999',
        )

        self.assert_admin_save_success(
            response
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

    def test_http_contact_change_cannot_preserve_verification(self):

        response = self.admin_post(
            email=self.NEW_EMAIL,
            phone=self.NEW_PHONE,
            email_verified='on',
            phone_verified='on',
        )

        self.assert_admin_save_success(
            response
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertFalse(
            self.user.phone_verified
        )

    def test_http_security_fields_are_not_editable(self):

        response = self.client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        form = response.context[
            'adminform'
        ].form

        for field_name in (
            'email_verified',
            'phone_verified',
            'security_version',
        ):

            self.assertNotIn(
                field_name,
                form.fields,
            )

    # ======================================
    # INVALID FORM PROTECTION
    # ======================================

    def test_invalid_email_does_not_modify_account(self):

        otp = self.create_email_otp()

        original_version = (
            self.user.security_version
        )

        response = self.admin_post(
            email='invalid-email-address'
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        form = response.context[
            'adminform'
        ].form

        self.assertIn(
            'email',
            form.errors,
        )

        # Ensure the form is rejected only because
        # of the intentionally invalid email.

        self.assertEqual(
            set(form.errors.keys()),
            {'email'},
            msg=form.errors.as_json(),
        )

        otp.refresh_from_db()

        self.assertEqual(
            self.user.email,
            self.OLD_EMAIL,
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertFalse(
            otp.is_used
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

    # ======================================
    # CSRF PROTECTION
    # ======================================

    def test_admin_post_without_csrf_is_rejected(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='127.0.0.1',
        )

        csrf_client.force_login(
            self.admin_user
        )

        data = self.get_admin_form_data()

        data['email'] = self.NEW_EMAIL

        response = csrf_client.post(
            self.change_url,
            data=data,
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.email,
            self.OLD_EMAIL,
        )

        self.assertTrue(
            self.user.email_verified
        )

    def test_admin_post_with_valid_csrf_succeeds(self):

        csrf_client = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='127.0.0.1',
        )

        csrf_client.force_login(
            self.admin_user
        )

        response = csrf_client.get(
            self.change_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertIn(
            'csrftoken',
            csrf_client.cookies,
        )

        csrf_token = csrf_client.cookies[
            'csrftoken'
        ].value

        data = self.get_admin_form_data()

        data['email'] = self.NEW_EMAIL

        data['csrfmiddlewaretoken'] = csrf_token

        response = csrf_client.post(
            self.change_url,
            data=data,
        )

        self.assert_admin_save_success(
            response
        )

        self.user.refresh_from_db()

        self.assertEqual(
            self.user.email,
            self.NEW_EMAIL,
        )

        self.assertFalse(
            self.user.email_verified
        )
