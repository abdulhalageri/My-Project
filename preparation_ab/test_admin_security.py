
"""Automated tests for Django admin account security."""

from unittest.mock import patch

from django.contrib.admin import AdminSite
from django.db import transaction
from django.test import TestCase, RequestFactory

from .admin import CustomUserAdmin
from .models import CustomUser, EmailOTP, PhoneOTP
from .otp_service import issue_email_otp


class AdminAccountSecurityTests(TestCase):

    OLD_PASSWORD = 'OriginalSecure@123'

    def setUp(self):

        self.admin_user = CustomUser.objects.create_superuser(
            username='security_admin',
            email='admin@example.com',
            password='AdminSecure@123',
        )

        self.user = CustomUser.objects.create_user(
            username='admin_security_test',
            email='verified@example.com',
            password=self.OLD_PASSWORD,
            phone='9876543210',
            email_verified=True,
            phone_verified=True,
        )

        self.model_admin = CustomUserAdmin(
            CustomUser,
            AdminSite(),
        )

        self.request = RequestFactory().post(
            '/admin/'
        )

        self.request.user = self.admin_user

    # ======================================
    # TEST HELPERS
    # ======================================

    def admin_update(self, **fields):

        obj = CustomUser.objects.get(
            pk=self.user.pk
        )

        for field, value in fields.items():
            setattr(obj, field, value)

        self.model_admin.save_model(
            request=self.request,
            obj=obj,
            form=None,
            change=True,
        )

        self.user.refresh_from_db()

        return obj

    def create_reset_otp(self):

        with patch(
            'preparation_ab.otp_service.send_email_otp',
            return_value=True,
        ):

            success, message, challenge_id = issue_email_otp(
                user_id=self.user.pk,
                purpose='password_reset',
                session_key='admin-security-test-session',
                expected_email=self.user.email,
            )

        self.assertTrue(success)
        self.assertIsNotNone(challenge_id)

        return EmailOTP.objects.get(
            challenge_id=challenge_id
        )

    # ======================================
    # EMAIL SECURITY
    # ======================================

    def test_email_change_resets_verification(self):

        self.admin_update(
            email='changed@example.com'
        )

        self.assertEqual(
            self.user.email,
            'changed@example.com'
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

    def test_email_change_increments_security_version(self):

        original_version = self.user.security_version

        self.admin_update(
            email='changed@example.com'
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 1
        )

    def test_email_change_invalidates_unused_otp(self):

        otp = self.create_reset_otp()

        self.assertFalse(otp.is_used)

        self.admin_update(
            email='changed@example.com'
        )

        otp.refresh_from_db()

        self.assertTrue(otp.is_used)

    def test_email_restoration_does_not_restore_verification(self):

        original_email = self.user.email
        original_version = self.user.security_version

        self.admin_update(
            email='changed@example.com'
        )

        self.admin_update(
            email=original_email
        )

        self.assertEqual(
            self.user.email,
            original_email
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 2
        )

    def test_unchanged_email_preserves_verification(self):

        self.admin_update(
            email=self.user.email
        )

        self.assertTrue(
            self.user.email_verified
        )

    def test_case_only_email_change_resets_verification(self):

        self.admin_update(
            email='VERIFIED@example.com'
        )

        self.assertFalse(
            self.user.email_verified
        )

    # ======================================
    # PHONE SECURITY
    # ======================================

    def test_phone_change_resets_verification(self):

        self.admin_update(
            phone='9876543211'
        )

        self.assertEqual(
            self.user.phone,
            '9876543211'
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertTrue(
            self.user.email_verified
        )

    def test_phone_restoration_does_not_restore_verification(self):

        original_phone = self.user.phone

        self.admin_update(
            phone='9876543211'
        )

        self.admin_update(
            phone=original_phone
        )

        self.assertEqual(
            self.user.phone,
            original_phone
        )

        self.assertFalse(
            self.user.phone_verified
        )

    def test_unchanged_phone_preserves_verification(self):

        self.admin_update(
            phone=self.user.phone
        )

        self.assertTrue(
            self.user.phone_verified
        )

    def test_phone_change_calls_otp_invalidation(self):

        with patch.object(
            PhoneOTP.objects,
            'filter',
            wraps=PhoneOTP.objects.filter,
        ) as mock_filter:

            self.admin_update(
                phone='9876543211'
            )

            mock_filter.assert_called_once_with(
                user_id=self.user.pk,
                is_used=False,
            )

    def test_phone_change_preserves_email_reset_otp(self):

        otp = self.create_reset_otp()

        self.admin_update(
            phone='9876543211'
        )

        otp.refresh_from_db()

        self.assertFalse(otp.is_used)

        self.assertTrue(
            self.user.email_verified
        )

    # ======================================
    # COMBINED CONTACT UPDATES
    # ======================================

    def test_both_contact_changes_reset_verification(self):

        original_version = self.user.security_version

        self.admin_update(
            email='changed@example.com',
            phone='9876543211',
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version + 1
        )

    # ======================================
    # NORMAL ADMIN PROFILE UPDATES
    # ======================================

    def test_profile_update_preserves_verification(self):

        self.admin_update(
            first_name='Updated',
            bio='Updated by admin',
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.first_name,
            'Updated'
        )

        self.assertEqual(
            self.user.bio,
            'Updated by admin'
        )

    def test_profile_update_preserves_security_version(self):

        original_version = self.user.security_version

        self.admin_update(
            bio='Normal admin profile edit'
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

    def test_profile_update_preserves_unused_email_otp(self):

        otp = self.create_reset_otp()

        self.admin_update(
            bio='Normal admin profile edit'
        )

        otp.refresh_from_db()

        self.assertFalse(otp.is_used)

    # ======================================
    # ACCOUNT SECURITY FIELDS
    # ======================================

    def test_security_fields_are_readonly(self):

        readonly_fields = (
            self.model_admin.get_readonly_fields(
                self.request,
                self.user,
            )
        )

        self.assertIn(
            'email_verified',
            readonly_fields
        )

        self.assertIn(
            'phone_verified',
            readonly_fields
        )

        self.assertIn(
            'security_version',
            readonly_fields
        )

    def test_security_fields_excluded_from_admin_form(self):

        form_class = self.model_admin.get_form(
            self.request,
            self.user,
        )

        self.assertNotIn(
            'email_verified',
            form_class.base_fields
        )

        self.assertNotIn(
            'phone_verified',
            form_class.base_fields
        )

        self.assertNotIn(
            'security_version',
            form_class.base_fields
        )

    def test_admin_cannot_directly_override_verification(self):

        self.admin_update(
            email_verified=False,
            phone_verified=False,
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

    def test_unverified_account_cannot_be_marked_verified(self):

        CustomUser.objects.filter(
            pk=self.user.pk
        ).update(
            email_verified=False,
            phone_verified=False,
        )

        self.user.refresh_from_db()

        self.admin_update(
            email_verified=True,
            phone_verified=True,
        )

        self.assertFalse(
            self.user.email_verified
        )

        self.assertFalse(
            self.user.phone_verified
        )

    def test_admin_cannot_override_security_version(self):

        original_version = self.user.security_version

        self.admin_update(
            security_version=9999
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

    def test_admin_object_receives_updated_security_version(self):

        original_version = self.user.security_version

        obj = self.admin_update(
            email='changed@example.com'
        )

        self.assertEqual(
            obj.security_version,
            original_version + 1
        )

        self.assertEqual(
            obj.security_version,
            self.user.security_version
        )

    # ======================================
    # NEW ACCOUNT CREATION
    # ======================================

    def test_new_admin_created_account_is_unverified(self):

        obj = CustomUser(
            username='new_admin_created_user',
            email='new-user@example.com',
            phone='9876543212',
            email_verified=True,
            phone_verified=True,
        )

        obj.set_password(
            'NewAccountSecure@456'
        )

        self.model_admin.save_model(
            request=self.request,
            obj=obj,
            form=None,
            change=False,
        )

        obj.refresh_from_db()

        self.assertIsNotNone(obj.pk)

        self.assertFalse(
            obj.email_verified
        )

        self.assertFalse(
            obj.phone_verified
        )

        self.assertEqual(
            obj.security_version,
            0
        )

    # ======================================
    # TRANSACTION ROLLBACK PROTECTION
    # ======================================

    def test_failed_otp_invalidation_rolls_back_email_change(self):

        otp = self.create_reset_otp()

        original_email = self.user.email
        original_version = self.user.security_version

        with patch.object(
            EmailOTP.objects,
            'filter',
            side_effect=RuntimeError(
                'Simulated OTP invalidation failure'
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.admin_update(
                    email='changed@example.com'
                )

        self.user.refresh_from_db()
        otp.refresh_from_db()

        self.assertEqual(
            self.user.email,
            original_email
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        self.assertFalse(otp.is_used)

    def test_transaction_rollback_restores_account_and_otp(self):

        otp = self.create_reset_otp()

        original_email = self.user.email
        original_version = self.user.security_version

        with transaction.atomic():

            self.admin_update(
                email='changed@example.com'
            )

            otp.refresh_from_db()

            self.assertTrue(otp.is_used)

            self.assertFalse(
                self.user.email_verified
            )

            transaction.set_rollback(True)

        self.user.refresh_from_db()
        otp.refresh_from_db()

        self.assertEqual(
            self.user.email,
            original_email
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version
        )

        self.assertFalse(otp.is_used)
