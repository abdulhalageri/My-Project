from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from preparation_ab.models import (
    CustomUser,
    CodingProblem,
    CodingAttempt,
    CodingSubmission,
)

from preparation_ab.coding_attempt_service import (
    CodingAttemptError,
    get_or_create_coding_attempt,
    get_attempt_remaining_seconds,
    get_attempt_total_seconds,
    get_attempt_elapsed_seconds,
    is_attempt_expired,
    claim_coding_attempt,
    finalize_coding_attempt,
    recover_stale_coding_attempts,
    SUBMISSION_GRACE_SECONDS,
    PROCESSING_TIMEOUT_SECONDS,
)


class CodingAttemptServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username='codingstudent',
            password='TestPassword@123',
            email='coding@example.com',
            email_verified=True,
        )

        cls.other_user = CustomUser.objects.create_user(
            username='otherstudent',
            password='TestPassword@123',
            email='other@example.com',
            email_verified=True,
        )

        cls.problem = CodingProblem.objects.create(
            title='Test Coding Problem',
            description='Print Hello World',
            difficulty='Basic',
            company_tag='TCS',
            time_limit_minutes=15,
            test_cases=[
                {
                    'input': '',
                    'expected_output': 'Hello World',
                }
            ],
        )

        cls.other_problem = CodingProblem.objects.create(
            title='Second Coding Problem',
            description='Print a number',
            difficulty='Basic',
            company_tag='Infosys',
            time_limit_minutes=15,
        )

    def create_attempt(self):
        return get_or_create_coding_attempt(
            self.user,
            self.problem,
        )

    def create_submission(self, user=None, problem=None):
        return CodingSubmission.objects.create(
            user=user or self.user,
            problem=problem or self.problem,
            language='python',
            code='print("Hello World")',
            score=100,
            evaluation_status='completed',
            test_cases_passed=1,
            total_test_cases=1,
        )

    def expire_attempt(self, attempt):
        CodingAttempt.objects.filter(
            pk=attempt.pk
        ).update(
            expires_at=timezone.now() - timedelta(
                seconds=SUBMISSION_GRACE_SECONDS + 30
            )
        )

        attempt.refresh_from_db()

    def claim_attempt(self, attempt):
        return claim_coding_attempt(
            self.user,
            self.problem.pk,
            attempt.token,
        )

    # ==========================================
    # ATTEMPT CREATION
    # ==========================================

    def test_create_active_attempt(self):
        attempt = self.create_attempt()

        self.assertEqual(attempt.user_id, self.user.pk)
        self.assertEqual(attempt.problem_id, self.problem.pk)
        self.assertEqual(attempt.status, 'active')
        self.assertGreater(
            attempt.expires_at,
            attempt.started_at,
        )

    def test_secure_token_format(self):
        attempt = self.create_attempt()

        self.assertRegex(
            attempt.token,
            r'^[0-9a-f]{64}$',
        )

    def test_active_attempt_is_reused(self):
        first = self.create_attempt()
        second = self.create_attempt()

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(first.token, second.token)
        self.assertEqual(
            first.expires_at,
            second.expires_at,
        )
        self.assertEqual(
            CodingAttempt.objects.count(),
            1,
        )

    def test_different_users_get_different_attempts(self):
        first = self.create_attempt()

        second = get_or_create_coding_attempt(
            self.other_user,
            self.problem,
        )

        self.assertNotEqual(first.pk, second.pk)
        self.assertNotEqual(first.token, second.token)

    def test_different_problems_get_different_attempts(self):
        first = self.create_attempt()

        second = get_or_create_coding_attempt(
            self.user,
            self.other_problem,
        )

        self.assertNotEqual(first.pk, second.pk)

    def test_expired_attempt_is_replaced(self):
        first = self.create_attempt()

        self.expire_attempt(first)

        second = self.create_attempt()

        first.refresh_from_db()

        self.assertEqual(first.status, 'expired')
        self.assertEqual(second.status, 'active')
        self.assertNotEqual(first.pk, second.pk)
        self.assertNotEqual(first.token, second.token)

    # ==========================================
    # DATABASE CONSTRAINTS
    # ==========================================

    def test_duplicate_active_attempt_rejected(self):
        first = self.create_attempt()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CodingAttempt.objects.create(
                    user=self.user,
                    problem=self.problem,
                    token='a' * 64,
                    status='active',
                    expires_at=first.expires_at,
                )

    def test_duplicate_token_rejected(self):
        first = self.create_attempt()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CodingAttempt.objects.create(
                    user=self.other_user,
                    problem=self.problem,
                    token=first.token,
                    status='active',
                    expires_at=first.expires_at,
                )

    def test_processing_attempt_blocks_new_active_attempt(self):
        first = self.create_attempt()

        self.claim_attempt(first)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CodingAttempt.objects.create(
                    user=self.user,
                    problem=self.problem,
                    token='b' * 64,
                    status='active',
                    expires_at=first.expires_at,
                )

    # ==========================================
    # SERVER-SIDE TIMER
    # ==========================================

    def test_total_duration(self):
        attempt = self.create_attempt()

        self.assertEqual(
            get_attempt_total_seconds(attempt),
            900,
        )

    def test_remaining_time(self):
        attempt = self.create_attempt()

        remaining = get_attempt_remaining_seconds(
            attempt
        )

        self.assertGreaterEqual(remaining, 895)
        self.assertLessEqual(remaining, 900)

    def test_expired_remaining_time_is_zero(self):
        attempt = self.create_attempt()

        self.expire_attempt(attempt)

        self.assertEqual(
            get_attempt_remaining_seconds(attempt),
            0,
        )

    def test_elapsed_time_is_server_controlled(self):
        attempt = self.create_attempt()

        now = attempt.started_at + timedelta(
            seconds=120
        )

        self.assertEqual(
            get_attempt_elapsed_seconds(attempt, now),
            120,
        )

    def test_elapsed_time_is_capped(self):
        attempt = self.create_attempt()

        now = attempt.started_at + timedelta(
            hours=5
        )

        self.assertEqual(
            get_attempt_elapsed_seconds(attempt, now),
            900,
        )

    def test_elapsed_time_cannot_be_negative(self):
        attempt = self.create_attempt()

        now = attempt.started_at - timedelta(
            seconds=30
        )

        self.assertEqual(
            get_attempt_elapsed_seconds(attempt, now),
            0,
        )

    def test_submission_grace_period(self):
        attempt = self.create_attempt()

        now = attempt.expires_at + timedelta(
            seconds=SUBMISSION_GRACE_SECONDS
        )

        self.assertFalse(
            is_attempt_expired(attempt, now)
        )

    def test_expiry_after_grace_period(self):
        attempt = self.create_attempt()

        now = attempt.expires_at + timedelta(
            seconds=SUBMISSION_GRACE_SECONDS + 1
        )

        self.assertTrue(
            is_attempt_expired(attempt, now)
        )

    # ==========================================
    # ATOMIC SUBMISSION CLAIM
    # ==========================================

    def test_valid_attempt_claim(self):
        attempt = self.create_attempt()

        claimed, should_evaluate = self.claim_attempt(
            attempt
        )

        self.assertTrue(should_evaluate)
        self.assertEqual(claimed.status, 'processing')
        self.assertIsNotNone(claimed.submitted_at)

    def test_invalid_token_rejected(self):
        self.create_attempt()

        with self.assertRaises(CodingAttemptError) as ctx:
            claim_coding_attempt(
                self.user,
                self.problem.pk,
                'invalid-token',
            )

        self.assertEqual(
            ctx.exception.code,
            'invalid_attempt',
        )
        self.assertEqual(ctx.exception.status, 404)

    def test_other_user_cannot_claim_attempt(self):
        attempt = self.create_attempt()

        with self.assertRaises(CodingAttemptError) as ctx:
            claim_coding_attempt(
                self.other_user,
                self.problem.pk,
                attempt.token,
            )

        self.assertEqual(
            ctx.exception.code,
            'invalid_attempt',
        )

    def test_wrong_problem_rejected(self):
        attempt = self.create_attempt()

        with self.assertRaises(CodingAttemptError) as ctx:
            claim_coding_attempt(
                self.user,
                self.other_problem.pk,
                attempt.token,
            )

        self.assertEqual(
            ctx.exception.code,
            'invalid_attempt',
        )

    def test_expired_attempt_cannot_be_claimed(self):
        attempt = self.create_attempt()

        self.expire_attempt(attempt)

        with self.assertRaises(CodingAttemptError) as ctx:
            self.claim_attempt(attempt)

        self.assertEqual(
            ctx.exception.code,
            'attempt_expired',
        )

    def test_duplicate_processing_claim_rejected(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        with self.assertRaises(CodingAttemptError) as ctx:
            self.claim_attempt(attempt)

        self.assertEqual(
            ctx.exception.code,
            'already_processing',
        )

    def test_processing_attempt_is_reused(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        resumed = self.create_attempt()

        self.assertEqual(resumed.pk, attempt.pk)
        self.assertEqual(resumed.status, 'processing')

    # ==========================================
    # SUBMISSION FINALIZATION
    # ==========================================

    def test_finalize_valid_submission(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        submission = self.create_submission()

        finalized = finalize_coding_attempt(
            attempt.pk,
            submission,
        )

        self.assertEqual(finalized.status, 'submitted')
        self.assertEqual(
            finalized.submission_id,
            submission.pk,
        )

    def test_submitted_attempt_returns_existing_result(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        submission = self.create_submission()

        finalize_coding_attempt(
            attempt.pk,
            submission,
        )

        existing, should_evaluate = self.claim_attempt(
            attempt
        )

        self.assertFalse(should_evaluate)
        self.assertEqual(
            existing.submission_id,
            submission.pk,
        )

    def test_active_attempt_cannot_be_finalized(self):
        attempt = self.create_attempt()

        submission = self.create_submission()

        with self.assertRaises(CodingAttemptError) as ctx:
            finalize_coding_attempt(
                attempt.pk,
                submission,
            )

        self.assertEqual(
            ctx.exception.code,
            'invalid_attempt_state',
        )

    def test_wrong_submission_owner_rejected(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        submission = self.create_submission(
            user=self.other_user
        )

        with self.assertRaises(CodingAttemptError) as ctx:
            finalize_coding_attempt(
                attempt.pk,
                submission,
            )

        self.assertEqual(
            ctx.exception.code,
            'submission_mismatch',
        )

    def test_wrong_submission_problem_rejected(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        submission = self.create_submission(
            problem=self.other_problem
        )

        with self.assertRaises(CodingAttemptError) as ctx:
            finalize_coding_attempt(
                attempt.pk,
                submission,
            )

        self.assertEqual(
            ctx.exception.code,
            'submission_mismatch',
        )

    def test_deleted_submission_cannot_be_replayed(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        submission = self.create_submission()

        finalize_coding_attempt(
            attempt.pk,
            submission,
        )

        submission.delete()

        with self.assertRaises(CodingAttemptError) as ctx:
            self.claim_attempt(attempt)

        self.assertEqual(
            ctx.exception.code,
            'already_submitted',
        )

    # ==========================================
    # INTERRUPTED PROCESSING RECOVERY
    # ==========================================

    def make_processing_stale(self, attempt):
        CodingAttempt.objects.filter(
            pk=attempt.pk
        ).update(
            submitted_at=timezone.now() - timedelta(
                seconds=PROCESSING_TIMEOUT_SECONDS + 30
            )
        )

        attempt.refresh_from_db()

    def test_recent_processing_attempt_not_recovered(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)

        recovered = recover_stale_coding_attempts(
            self.user,
            self.problem,
        )

        attempt.refresh_from_db()

        self.assertEqual(recovered, 0)
        self.assertEqual(attempt.status, 'processing')

    def test_stale_processing_attempt_recovered(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)
        self.make_processing_stale(attempt)

        recovered = recover_stale_coding_attempts(
            self.user,
            self.problem,
        )

        attempt.refresh_from_db()

        self.assertEqual(recovered, 1)
        self.assertEqual(attempt.status, 'expired')

    def test_recovery_does_not_affect_other_users(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)
        self.make_processing_stale(attempt)

        recovered = recover_stale_coding_attempts(
            self.other_user,
            self.problem,
        )

        attempt.refresh_from_db()

        self.assertEqual(recovered, 0)
        self.assertEqual(attempt.status, 'processing')

    def test_fresh_attempt_after_recovery(self):
        first = self.create_attempt()

        self.claim_attempt(first)
        self.make_processing_stale(first)

        recover_stale_coding_attempts(
            self.user,
            self.problem,
        )

        second = self.create_attempt()

        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(second.status, 'active')

    def test_late_finalization_after_recovery_rejected(self):
        attempt = self.create_attempt()

        self.claim_attempt(attempt)
        self.make_processing_stale(attempt)

        recover_stale_coding_attempts(
            self.user,
            self.problem,
        )

        submission = self.create_submission()

        with self.assertRaises(CodingAttemptError) as ctx:
            finalize_coding_attempt(
                attempt.pk,
                submission,
            )

        self.assertEqual(
            ctx.exception.code,
            'invalid_attempt_state',
        )