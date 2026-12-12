
"""Database-level tests for admin phone OTP invalidation."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.admin import AdminSite
from django.db import transaction
from django.test import TestCase, RequestFactory
from django.utils import timezone

from .admin import CustomUserAdmin
from .models import CustomUser, PhoneOTP
from .otp_service import generate_challenge_id, hash_otp


class AdminPhoneOTPSecurityTests(TestCase):

    OLD_PHONE = '9876543210'
    NEW_PHONE = '9876543211'
    TEST_OTP = '583921'

    def setUp(self):

        self.admin_user = CustomUser.objects.create_superuser(
            username='phone_security_admin',
            email='admin@example.com',
            password='AdminSecure@123',
        )

        self.user = CustomUser.objects.create_user(
            username='phone_security_user',
            email='verified@example.com',
            password='OriginalSecure@123',
            phone=self.OLD_PHONE,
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

    def create_phone_otp(
        self,
        user=None,
        purpose='password_reset',
        is_used=False,
    ):

        if user is None:
            user = self.user

        challenge_id = generate_challenge_id()

        return PhoneOTP.objects.create(
            challenge_id=challenge_id,
            user=user,
            phone=user.phone,
            purpose=purpose,
            session_key='admin-phone-security-session',
            otp_hash=hash_otp(
                challenge_id,
                self.TEST_OTP,
            ),
            attempts=0,
            expires_at=(
                timezone.now()
                + timedelta(seconds=120)
            ),
            is_used=is_used,
        )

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

    # ======================================
    # PHONE OTP INVALIDATION
    # ======================================

    def test_phone_change_invalidates_unused_otp(self):

        otp = self.create_phone_otp()

        self.assertFalse(otp.is_used)

        self.admin_update(
            phone=self.NEW_PHONE
        )

        otp.refresh_from_db()

        self.assertTrue(otp.is_used)

        self.assertEqual(
            self.user.phone,
            self.NEW_PHONE
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertTrue(
            self.user.email_verified
        )

    def test_phone_change_invalidates_multiple_unused_otps(self):

        first_otp = self.create_phone_otp()

        second_otp = self.create_phone_otp()

        third_otp = self.create_phone_otp(
            purpose='registration'
        )

        self.assertEqual(
            PhoneOTP.objects.filter(
                user=self.user,
                is_used=False,
            ).count(),
            3,
        )

        self.admin_update(
            phone=self.NEW_PHONE
        )

        for otp in (
            first_otp,
            second_otp,
            third_otp,
        ):

            otp.refresh_from_db()

            self.assertTrue(otp.is_used)

        self.assertFalse(
            PhoneOTP.objects.filter(
                user=self.user,
                is_used=False,
            ).exists()
        )

    def test_already_used_otp_remains_used(self):

        otp = self.create_phone_otp(
            is_used=True
        )

        self.admin_update(
            phone=self.NEW_PHONE
        )

        otp.refresh_from_db()

        self.assertTrue(otp.is_used)

    # ======================================
    # UNCHANGED ACCOUNT STATE
    # ======================================

    def test_unchanged_phone_preserves_otp(self):

        otp = self.create_phone_otp()

        self.admin_update(
            phone=self.OLD_PHONE
        )

        otp.refresh_from_db()

        self.assertFalse(otp.is_used)

        self.assertTrue(
            self.user.phone_verified
        )

    def test_normal_profile_update_preserves_otp(self):

        otp = self.create_phone_otp()

        original_version = (
            self.user.security_version
        )

        self.admin_update(
            first_name='Updated',
            bio='Normal admin profile update',
        )

        otp.refresh_from_db()

        self.assertFalse(otp.is_used)

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

    def test_email_only_change_preserves_phone_otp(self):

        otp = self.create_phone_otp()

        self.admin_update(
            email='changed@example.com'
        )

        otp.refresh_from_db()

        self.assertFalse(otp.is_used)

        self.assertFalse(
            self.user.email_verified
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertEqual(
            self.user.phone,
            self.OLD_PHONE,
        )

    # ======================================
    # ACCOUNT ISOLATION
    # ======================================

    def test_other_users_otp_remains_unaffected(self):

        own_otp = self.create_phone_otp()

        other_user = CustomUser.objects.create_user(
            username='other_phone_user',
            email='other@example.com',
            password='OtherSecure@456',
            phone='9876543212',
            phone_verified=True,
        )

        other_otp = self.create_phone_otp(
            user=other_user
        )

        self.admin_update(
            phone=self.NEW_PHONE
        )

        own_otp.refresh_from_db()
        other_otp.refresh_from_db()
        other_user.refresh_from_db()

        self.assertTrue(
            own_otp.is_used
        )

        self.assertFalse(
            other_otp.is_used
        )

        self.assertTrue(
            other_user.phone_verified
        )

        self.assertEqual(
            other_user.phone,
            '9876543212',
        )

    # ======================================
    # PHONE RESTORATION PROTECTION
    # ======================================

    def test_restoring_old_phone_does_not_reactivate_otp(self):

        otp = self.create_phone_otp()

        self.admin_update(
            phone=self.NEW_PHONE
        )

        otp.refresh_from_db()

        self.assertTrue(otp.is_used)

        self.admin_update(
            phone=self.OLD_PHONE
        )

        otp.refresh_from_db()

        self.assertEqual(
            self.user.phone,
            self.OLD_PHONE,
        )

        self.assertFalse(
            self.user.phone_verified
        )

        self.assertTrue(
            otp.is_used
        )

    # ======================================
    # TRANSACTION ROLLBACK
    # ======================================

    def test_transaction_rollback_restores_phone_and_otp(self):

        otp = self.create_phone_otp()

        original_version = (
            self.user.security_version
        )

        with transaction.atomic():

            self.admin_update(
                phone=self.NEW_PHONE
            )

            otp.refresh_from_db()

            self.assertTrue(
                otp.is_used
            )

            self.assertFalse(
                self.user.phone_verified
            )

            self.assertEqual(
                self.user.phone,
                self.NEW_PHONE,
            )

            transaction.set_rollback(True)

        self.user.refresh_from_db()
        otp.refresh_from_db()

        self.assertEqual(
            self.user.phone,
            self.OLD_PHONE,
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

        self.assertFalse(
            otp.is_used
        )

    def test_failed_otp_invalidation_rolls_back_phone_change(self):

        otp = self.create_phone_otp()

        original_version = (
            self.user.security_version
        )

        with patch.object(
            PhoneOTP.objects,
            'filter',
            side_effect=RuntimeError(
                'Simulated phone OTP invalidation failure'
            ),
        ):

            with self.assertRaises(RuntimeError):

                self.admin_update(
                    phone=self.NEW_PHONE
                )

        self.user.refresh_from_db()
        otp.refresh_from_db()

        self.assertEqual(
            self.user.phone,
            self.OLD_PHONE,
        )

        self.assertTrue(
            self.user.phone_verified
        )

        self.assertTrue(
            self.user.email_verified
        )

        self.assertEqual(
            self.user.security_version,
            original_version,
        )

        self.assertFalse(
            otp.is_used
        )
