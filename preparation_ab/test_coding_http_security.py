
"""HTTP security integration tests for coding attempts."""

import json
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from preparation_ab.models import (
    CodingAttempt,
    CodingProblem,
    CodingSubmission,
    CustomUser,
)

from preparation_ab.coding_attempt_service import (
    get_or_create_coding_attempt,
    get_attempt_elapsed_seconds,
)


class CodingHTTPSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username="codingstudent01",
            email="codingstudent01@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        cls.other_user = CustomUser.objects.create_user(
            username="codingstudent02",
            email="codingstudent02@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        cls.unverified_user = CustomUser.objects.create_user(
            username="codingstudent03",
            email="codingstudent03@example.com",
            password="TestPassword@123",
            email_verified=False,
        )

        cls.problem = CodingProblem.objects.create(
            title="HTTP Security Test Problem",
            description="Read two integers and print their sum.",
            difficulty="Basic",
            company_tag="TCS",
            time_limit_minutes=15,
            sample_input="2 3",
            sample_output="5",
            test_cases=[
                {"input": "2 3", "expected_output": "5"},
                {"input": "4 5", "expected_output": "9"},
                {"input": "0 0", "expected_output": "0"},
                {"input": "-2 3", "expected_output": "1"},
                {"input": "10 20", "expected_output": "30"},
            ],
            is_ai_generated=False,
        )

        cls.other_problem = CodingProblem.objects.create(
            title="Another HTTP Security Problem",
            description="Print an integer.",
            difficulty="Basic",
            company_tag="TCS",
            time_limit_minutes=15,
            test_cases=[
                {"input": "5", "expected_output": "5"},
            ],
            is_ai_generated=False,
        )

    def setUp(self):
        self.client.force_login(self.user)

        self.submit_url = reverse("submit_coding_test")

        self.session_url = reverse(
            "coding_test_session",
            args=[self.problem.pk],
        )

        self.attempt = get_or_create_coding_attempt(
            self.user,
            self.problem,
        )

        self.payload = {
            "problem_id": self.problem.pk,
            "attempt_token": self.attempt.token,
            "language": "python",
            "code": "a, b = map(int, input().split())\nprint(a + b)",
            "skip": False,
            "time_taken_seconds": 1,
        }

        self.evaluator_patch = patch(
            "preparation_ab.views.coding_tests._evaluate_coding_submission"
        )

        self.mock_evaluator = self.evaluator_patch.start()

        self.addCleanup(self.evaluator_patch.stop)

        self.mock_evaluator.return_value = {
            "score": 100,
            "test_cases_passed": 5,
            "total_test_cases": 5,
            "evaluation_status": "completed",
            "ai_feedback": "Correct solution.",
            "corrected_code": self.payload["code"],
            "strengths": ["Correct logic."],
            "weaknesses": [],
            "improvement_tips": ["Continue practicing."],
        }

    def post_submission(self, **changes):
        payload = self.payload.copy()
        payload.update(changes)

        return self.client.post(
            self.submit_url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def assert_no_submission(self):
        self.assertEqual(
            CodingSubmission.objects.count(),
            0,
        )

        self.mock_evaluator.assert_not_called()

    def create_completed_submission(self):
        submission = CodingSubmission.objects.create(
            user=self.user,
            problem=self.problem,
            language="python",
            code=self.payload["code"],
            score=100,
            evaluation_status="completed",
            test_cases_passed=5,
            total_test_cases=5,
            time_taken_seconds=30,
        )

        CodingAttempt.objects.filter(
            pk=self.attempt.pk
        ).update(
            status="submitted",
            submitted_at=timezone.now(),
            submission=submission,
        )

        return submission

    # ---------------------------------------------
    # Authentication and authorization
    # ---------------------------------------------

    def test_anonymous_submission_rejected(self):
        self.client.logout()

        response = self.post_submission()

        self.assertEqual(response.status_code, 302)
        self.assert_no_submission()

    def test_unverified_user_submission_rejected(self):
        self.client.force_login(self.unverified_user)

        response = self.post_submission()

        self.assertEqual(response.status_code, 403)
        self.assert_no_submission()

    def test_other_user_token_rejected(self):
        self.client.force_login(self.other_user)

        response = self.post_submission()

        self.assertEqual(response.status_code, 404)
        self.assert_no_submission()

    def test_wrong_problem_token_rejected(self):
        response = self.post_submission(
            problem_id=self.other_problem.pk
        )

        self.assertEqual(response.status_code, 404)
        self.assert_no_submission()

    # ---------------------------------------------
    # Request validation
    # ---------------------------------------------

    def test_get_submission_rejected(self):
        response = self.client.get(self.submit_url)

        self.assertEqual(response.status_code, 405)
        self.assert_no_submission()

    def test_invalid_json_rejected(self):
        response = self.client.post(
            self.submit_url,
            data="{invalid-json",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_json_array_rejected(self):
        response = self.client.post(
            self.submit_url,
            data=json.dumps([]),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_missing_attempt_token_rejected(self):
        payload = self.payload.copy()
        payload.pop("attempt_token")

        response = self.client.post(
            self.submit_url,
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_malformed_token_rejected(self):
        response = self.post_submission(
            attempt_token="invalid-token"
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_unknown_valid_format_token_rejected(self):
        response = self.post_submission(
            attempt_token="0" * 64
        )

        self.assertEqual(response.status_code, 404)
        self.assert_no_submission()

    def test_unsupported_language_rejected(self):
        response = self.post_submission(
            language="unsupported-language"
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_non_string_code_rejected(self):
        response = self.post_submission(
            code=["invalid", "code"]
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_invalid_problem_id_rejected(self):
        response = self.post_submission(
            problem_id="invalid"
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_boolean_problem_id_rejected(self):
        response = self.post_submission(
            problem_id=True
        )

        self.assertEqual(response.status_code, 400)
        self.assert_no_submission()

    def test_oversized_code_rejected(self):
        response = self.post_submission(
            code="a" * 20481
        )

        self.assertIn(response.status_code, (400, 413))
        self.assert_no_submission()

    def test_oversized_request_rejected(self):
        response = self.post_submission(
            extra_data="a" * 131073
        )

        self.assertIn(response.status_code, (400, 413))
        self.assert_no_submission()

    # ---------------------------------------------
    # Attempt lifecycle
    # ---------------------------------------------

    def test_expired_attempt_rejected(self):
        CodingAttempt.objects.filter(
            pk=self.attempt.pk
        ).update(
            expires_at=timezone.now() - timedelta(seconds=30)
        )

        response = self.post_submission()

        self.assertEqual(response.status_code, 409)
        self.assert_no_submission()

    def test_processing_attempt_rejected(self):
        CodingAttempt.objects.filter(
            pk=self.attempt.pk
        ).update(
            status="processing",
            submitted_at=timezone.now(),
        )

        response = self.post_submission()

        self.assertEqual(response.status_code, 409)
        self.assert_no_submission()

    def test_completed_attempt_replay(self):
        submission = self.create_completed_submission()

        before = CodingSubmission.objects.count()

        response = self.post_submission()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.assertEqual(
            CodingSubmission.objects.count(),
            before,
        )

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.submission_id,
            submission.pk,
        )

        self.mock_evaluator.assert_not_called()

    def test_repeated_session_does_not_create_new_attempt(self):
        first_response = self.client.get(
            self.session_url,
            {"lang": "python"},
        )

        second_response = self.client.get(
            self.session_url,
            {"lang": "python"},
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)

        self.assertEqual(
            CodingAttempt.objects.filter(
                user=self.user,
                problem=self.problem,
            ).count(),
            1,
        )

    def test_language_switch_preserves_attempt(self):
        first_response = self.client.get(
            self.session_url,
            {"lang": "python"},
        )

        second_response = self.client.get(
            self.session_url,
            {"lang": "java"},
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)

        self.attempt.refresh_from_db()

        self.assertEqual(self.attempt.status, "active")

        self.assertEqual(
            CodingAttempt.objects.filter(
                user=self.user,
                problem=self.problem,
            ).count(),
            1,
        )

    def test_refresh_preserves_expiration_time(self):
        original_expiration = self.attempt.expires_at

        response = self.client.get(self.session_url)

        self.assertEqual(response.status_code, 200)

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.expires_at,
            original_expiration,
        )

    # ---------------------------------------------
    # Successful submission and server timing
    # ---------------------------------------------

    def test_successful_submission_finalizes_attempt(self):
        response = self.post_submission()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.attempt.refresh_from_db()

        self.assertEqual(self.attempt.status, "submitted")
        self.assertIsNotNone(self.attempt.submission_id)

        submission = self.attempt.submission

        self.assertEqual(submission.user_id, self.user.pk)
        self.assertEqual(submission.problem_id, self.problem.pk)
        self.assertEqual(submission.score, 100)
        self.assertEqual(submission.evaluation_status, "completed")

        self.assertEqual(CodingSubmission.objects.count(), 1)

        self.mock_evaluator.assert_called_once()

    def test_forged_client_time_ignored(self):
        CodingAttempt.objects.filter(
            pk=self.attempt.pk
        ).update(
            started_at=timezone.now() - timedelta(seconds=120)
        )

        response = self.post_submission(
            time_taken_seconds=1
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.attempt.refresh_from_db()

        submission = self.attempt.submission

        expected_elapsed = get_attempt_elapsed_seconds(
            self.attempt,
            self.attempt.submitted_at,
        )

        self.assertEqual(
            submission.time_taken_seconds,
            expected_elapsed,
        )

        self.assertGreaterEqual(
            submission.time_taken_seconds,
            120,
        )

    # ---------------------------------------------
    # Result ownership
    # ---------------------------------------------

    def test_owner_can_view_result(self):
        submission = self.create_completed_submission()

        response = self.client.get(
            reverse(
                "coding_test_result",
                args=[submission.pk],
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_other_user_cannot_view_result(self):
        submission = self.create_completed_submission()

        self.client.force_login(self.other_user)

        response = self.client.get(
            reverse(
                "coding_test_result",
                args=[submission.pk],
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_other_user_cannot_delete_submission(self):
        submission = self.create_completed_submission()

        self.client.force_login(self.other_user)

        response = self.client.post(
            reverse(
                "delete_coding_submission",
                args=[submission.pk],
            )
        )

        self.assertIn(response.status_code, (400, 403, 404, 302))

        self.assertTrue(
            CodingSubmission.objects.filter(
                pk=submission.pk
            ).exists()
        )

    # ---------------------------------------------
    # CSRF protection
    # ---------------------------------------------

    def test_submission_without_csrf_rejected(self):
        csrf_client = Client(enforce_csrf_checks=True)

        csrf_client.force_login(self.user)

        response = csrf_client.post(
            self.submit_url,
            data=json.dumps(self.payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 403)
        self.assert_no_submission()



    # ---------------------------------------------
    # AI rate limiting integration
    # ---------------------------------------------

    def prepare_rate_limit(self, feature):
        from django.core.cache import cache
        from preparation_ab.ai_rate_limiter import (
            build_ai_rate_limit_key,
        )

        key = build_ai_rate_limit_key(
            self.user.pk, feature
        )

        cache.delete(key)
        self.addCleanup(cache.delete, key)

        return key

    def exhaust_ai_quota(self, feature):
        from preparation_ab.ai_rate_limiter import (
            AI_RATE_LIMITS,
            check_ai_rate_limit,
        )

        key = self.prepare_rate_limit(feature)

        for _ in range(AI_RATE_LIMITS[feature]):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk, feature
                )
            )

        return key

    def test_rate_limit_returns_429(self):
        self.exhaust_ai_quota("coding_evaluation")

        response = self.post_submission()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            response.json()["code"], "ai_rate_limit"
        )
        self.assertFalse(response.json()["success"])
        self.assert_no_submission()

    def test_rate_limit_rolls_back_attempt_claim(self):
        self.exhaust_ai_quota("coding_evaluation")

        response = self.post_submission()

        self.assertEqual(response.status_code, 429)

        self.attempt.refresh_from_db()

        self.assertEqual(self.attempt.status, "active")
        self.assertIsNone(self.attempt.submitted_at)
        self.assertIsNone(self.attempt.submission_id)
        self.assert_no_submission()

    def test_rate_limit_preserves_attempt_timer(self):
        self.exhaust_ai_quota("coding_evaluation")

        original_start = self.attempt.started_at
        original_expiry = self.attempt.expires_at

        response = self.post_submission()

        self.assertEqual(response.status_code, 429)

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.started_at, original_start
        )
        self.assertEqual(
            self.attempt.expires_at, original_expiry
        )

    def test_submission_allowed_after_quota_reset(self):
        from django.core.cache import cache

        key = self.exhaust_ai_quota(
            "coding_evaluation"
        )

        blocked = self.post_submission()
        self.assertEqual(blocked.status_code, 429)
        self.mock_evaluator.assert_not_called()

        cache.delete(key)

        response = self.post_submission()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])

        self.attempt.refresh_from_db()

        self.assertEqual(
            self.attempt.status, "submitted"
        )
        self.assertEqual(
            CodingSubmission.objects.count(), 1
        )
        self.mock_evaluator.assert_called_once()

    def test_completed_replay_bypasses_exhausted_quota(self):
        from django.core.cache import cache

        submission = self.create_completed_submission()

        key = self.exhaust_ai_quota(
            "coding_evaluation"
        )

        original_count = cache.get(key)

        response = self.post_submission()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["submission_id"],
            submission.pk,
        )
        self.assertEqual(
            cache.get(key), original_count
        )
        self.assertEqual(
            CodingSubmission.objects.count(), 1
        )
        self.mock_evaluator.assert_not_called()

    def test_invalid_payload_does_not_consume_quota(self):
        from django.core.cache import cache

        key = self.prepare_rate_limit(
            "coding_evaluation"
        )

        response = self.post_submission(
            language="invalid-language"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(cache.get(key))
        self.assert_no_submission()

    def test_invalid_attempt_does_not_consume_quota(self):
        from django.core.cache import cache

        key = self.prepare_rate_limit(
            "coding_evaluation"
        )

        response = self.post_submission(
            attempt_token="0" * 64
        )

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(cache.get(key))
        self.assert_no_submission()

    def test_successful_evaluation_consumes_one_quota(self):
        from django.core.cache import cache

        key = self.prepare_rate_limit(
            "coding_evaluation"
        )

        response = self.post_submission()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(key), 1)
        self.mock_evaluator.assert_called_once()

    def test_ai_generation_blocked_when_quota_exhausted(self):
        self.exhaust_ai_quota("coding_generation")

        before = CodingProblem.objects.count()

        with patch(
            "preparation_ab.views.coding_tests.gemini_client"
        ) as mock_client:

            response = self.client.get(
                reverse("generate_coding_problem"),
                {"company": "TCS"},
            )

            self.assertRedirects(
                response,
                reverse("coding_test_list"),
                fetch_redirect_response=False,
            )

            mock_client.models.generate_content.assert_not_called()

        self.assertEqual(
            CodingProblem.objects.count(), before
        )

    def test_beginner_selection_bypasses_generation_quota(self):
        from django.core.cache import cache

        key = self.exhaust_ai_quota(
            "coding_generation"
        )

        original_count = cache.get(key)

        with patch(
            "preparation_ab.views.coding_tests.gemini_client"
        ) as mock_client:

            response = self.client.get(
                reverse("generate_coding_problem"),
                {"next": "1", "lang": "python"},
            )

            self.assertEqual(response.status_code, 302)

            self.assertTrue(
                response.url.startswith("/coding/session/")
            )

            mock_client.models.generate_content.assert_not_called()

        self.assertEqual(
            cache.get(key), original_count
        )
