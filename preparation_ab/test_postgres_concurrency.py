import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from preparation_ab.models import (
    CustomUser,
    CodingProblem,
    CodingAttempt,
    CodingSubmission,
)

from preparation_ab.coding_attempt_service import (
    CodingAttemptError,
    get_or_create_coding_attempt,
    claim_coding_attempt,
    finalize_coding_attempt,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Requires PostgreSQL row-level locking",
)
class PostgreSQLCodingConcurrencyTests(TransactionTestCase):

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="concurrency_student",
            email="concurrency@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        self.problem = CodingProblem.objects.create(
            title="Concurrency Test Problem",
            description="Print Hello World",
            difficulty="Basic",
            company_tag="TCS",
            time_limit_minutes=15,
            test_cases=[
                {
                    "input": "",
                    "expected_output": "Hello World",
                }
            ],
        )

    def run_parallel(self, operation, workers=4):
        barrier = threading.Barrier(workers)

        def worker():
            try:
                barrier.wait(timeout=15)
                return operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [
                executor.submit(worker)
                for _ in range(workers)
            ]

            return [
                future.result(timeout=30)
                for future in futures
            ]

    def create_submission(self):
        return CodingSubmission.objects.create(
            user=self.user,
            problem=self.problem,
            language="python",
            code='print("Hello World")',
            score=100,
            evaluation_status="completed",
            test_cases_passed=1,
            total_test_cases=1,
        )

    def test_concurrent_attempt_creation(self):
        def operation():
            attempt = get_or_create_coding_attempt(
                self.user,
                self.problem,
            )
            return attempt.pk

        results = self.run_parallel(operation)

        self.assertEqual(len(set(results)), 1)

        self.assertEqual(
            CodingAttempt.objects.filter(
                user=self.user,
                problem=self.problem,
                status="active",
            ).count(),
            1,
        )

    def test_concurrent_submission_claim(self):
        attempt = get_or_create_coding_attempt(
            self.user,
            self.problem,
        )

        def operation():
            try:
                claimed, should_evaluate = claim_coding_attempt(
                    self.user,
                    self.problem.pk,
                    attempt.token,
                )
                return ("claimed", should_evaluate)
            except CodingAttemptError as exc:
                return (exc.code, exc.status)

        results = self.run_parallel(operation)

        self.assertEqual(
            results.count(("claimed", True)),
            1,
        )

        self.assertEqual(
            results.count(("already_processing", 409)),
            3,
        )

        attempt.refresh_from_db()

        self.assertEqual(attempt.status, "processing")
        self.assertIsNotNone(attempt.submitted_at)

    def test_concurrent_finalization(self):
        attempt = get_or_create_coding_attempt(
            self.user,
            self.problem,
        )

        claim_coding_attempt(
            self.user,
            self.problem.pk,
            attempt.token,
        )

        submission = self.create_submission()

        def operation():
            try:
                finalized = finalize_coding_attempt(
                    attempt.pk,
                    submission,
                )
                return ("finalized", finalized.submission_id)
            except CodingAttemptError as exc:
                return (exc.code, exc.status)

        results = self.run_parallel(operation)

        self.assertEqual(
            results.count(("finalized", submission.pk)),
            1,
        )

        self.assertEqual(
            results.count(("invalid_attempt_state", 409)),
            3,
        )

        attempt.refresh_from_db()

        self.assertEqual(attempt.status, "submitted")
        self.assertEqual(
            attempt.submission_id,
            submission.pk,
        )

    def test_concurrent_completed_replay(self):
        attempt = get_or_create_coding_attempt(
            self.user,
            self.problem,
        )

        claim_coding_attempt(
            self.user,
            self.problem.pk,
            attempt.token,
        )

        submission = self.create_submission()

        finalize_coding_attempt(
            attempt.pk,
            submission,
        )

        def operation():
            replayed, should_evaluate = claim_coding_attempt(
                self.user,
                self.problem.pk,
                attempt.token,
            )

            return (
                replayed.submission_id,
                should_evaluate,
            )

        results = self.run_parallel(operation)

        self.assertEqual(
            results,
            [(submission.pk, False)] * 4,
        )

        self.assertEqual(
            CodingSubmission.objects.filter(
                user=self.user,
                problem=self.problem,
            ).count(),
            1,
        )


from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from preparation_ab.models import EmailOTP

from preparation_ab.otp_service import (
    issue_email_otp,
    consume_email_otp,
    OTP_MAX_ATTEMPTS,
    OTP_RESEND_SECONDS,
)


@skipUnless(
    connection.vendor == "postgresql",
    "Requires PostgreSQL row-level locking",
)
class PostgreSQLOTPConcurrencyTests(TransactionTestCase):

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username="otp_concurrency_student",
            email="otp_concurrency@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        self.session_key = "otp-concurrency-session"

    def run_parallel(self, operation, workers=4):
        barrier = threading.Barrier(workers)

        def worker():
            try:
                barrier.wait(timeout=15)
                return operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [
                executor.submit(worker)
                for _ in range(workers)
            ]

            return [
                future.result(timeout=30)
                for future in futures
            ]

    def issue_otp(self, purpose="password_reset"):
        with patch(
            "preparation_ab.otp_service.send_email_otp",
            return_value=True,
        ) as mock_send:

            success, message, challenge_id = issue_email_otp(
                self.user.pk,
                purpose,
                self.session_key,
            )

            self.assertTrue(success, message)

            otp = mock_send.call_args.args[1]

        return challenge_id, otp

    def test_concurrent_password_reset_consumption(self):
        challenge_id, otp = self.issue_otp()

        def operation():
            success, message = consume_email_otp(
                challenge_id,
                otp,
                self.user.pk,
                "password_reset",
                self.session_key,
            )
            return success

        results = self.run_parallel(operation)

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 3)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertTrue(record.is_used)

    def test_concurrent_email_verification(self):
        self.user.email_verified = False

        self.user.save(
            update_fields=["email_verified"]
        )

        challenge_id, otp = self.issue_otp(
            "email_verification"
        )

        def operation():
            success, message = consume_email_otp(
                challenge_id,
                otp,
                self.user.pk,
                "email_verification",
                self.session_key,
            )
            return success

        results = self.run_parallel(operation)

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 3)

        self.user.refresh_from_db()

        self.assertTrue(self.user.email_verified)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertTrue(record.is_used)

    def test_concurrent_otp_issuance(self):
        def operation():
            success, message, challenge_id = issue_email_otp(
                self.user.pk,
                "password_reset",
                self.session_key,
            )
            return success

        with patch(
            "preparation_ab.otp_service.send_email_otp",
            return_value=True,
        ) as mock_send:

            results = self.run_parallel(operation)

            self.assertEqual(mock_send.call_count, 1)

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 3)

        self.assertEqual(
            EmailOTP.objects.filter(
                user=self.user,
                purpose="password_reset",
            ).count(),
            1,
        )

    def test_concurrent_incorrect_otp_attempts(self):
        challenge_id, otp = self.issue_otp()

        wrong_otp = (
            "000000" if otp != "000000" else "111111"
        )

        def operation():
            success, message = consume_email_otp(
                challenge_id,
                wrong_otp,
                self.user.pk,
                "password_reset",
                self.session_key,
            )
            return success

        results = self.run_parallel(
            operation,
            workers=8,
        )

        self.assertEqual(results.count(False), 8)

        record = EmailOTP.objects.get(
            challenge_id=challenge_id
        )

        self.assertEqual(
            record.attempts,
            OTP_MAX_ATTEMPTS,
        )

        self.assertFalse(record.is_used)

        success, message = consume_email_otp(
            challenge_id,
            otp,
            self.user.pk,
            "password_reset",
            self.session_key,
        )

        self.assertFalse(success)
        self.assertIn("maximum attempts", message.lower())

    def test_concurrent_otp_resend(self):
        old_challenge_id, otp = self.issue_otp()

        EmailOTP.objects.filter(
            challenge_id=old_challenge_id
        ).update(
            last_sent_at=timezone.now() - timedelta(
                seconds=OTP_RESEND_SECONDS + 1
            )
        )

        def operation():
            success, message, challenge_id = issue_email_otp(
                self.user.pk,
                "password_reset",
                self.session_key,
            )
            return success

        with patch(
            "preparation_ab.otp_service.send_email_otp",
            return_value=True,
        ) as mock_send:

            results = self.run_parallel(operation)

            self.assertEqual(mock_send.call_count, 1)

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 3)

        records = EmailOTP.objects.filter(
            user=self.user,
            purpose="password_reset",
        )

        self.assertEqual(records.count(), 2)

        self.assertEqual(
            records.filter(is_used=False).count(),
            1,
        )

        old_record = records.get(
            challenge_id=old_challenge_id
        )

        self.assertTrue(old_record.is_used)

