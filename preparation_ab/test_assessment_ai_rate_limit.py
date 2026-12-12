
"""AI rate limiting tests for assessment feedback."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase

from preparation_ab.ai_rate_limiter import (
    AI_RATE_LIMITS,
    build_ai_rate_limit_key,
    check_ai_rate_limit,
)

from preparation_ab.views.assessments import (
    _assessment_feedback,
)


class AssessmentAIRateLimitTests(SimpleTestCase):

    def setUp(self):
        self.user_id = 1001
        self.feature = "assessment_feedback"

        self.category = SimpleNamespace(
            name="Quantitative Aptitude"
        )

        self.details = [
            {"status": "correct"},
            {"status": "correct"},
            {"status": "incorrect"},
            {"status": "unattempted"},
        ]

        self.key = build_ai_rate_limit_key(
            self.user_id,
            self.feature,
        )

        cache.delete(self.key)
        self.addCleanup(cache.delete, self.key)

        self.client_patch = patch(
            "preparation_ab.views.assessments.gemini_client"
        )

        self.mock_gemini = self.client_patch.start()
        self.addCleanup(self.client_patch.stop)

        self.mock_generate = (
            self.mock_gemini.models.generate_content
        )

        self.mock_generate.return_value = SimpleNamespace(
            text="Good performance. Practice incorrect answers.",
            candidates=[
                SimpleNamespace(finish_reason="STOP")
            ],
        )

    def get_feedback(self):
        return _assessment_feedback(
            self.category,
            self.details,
            60,
            self.user_id,
        )

    def exhaust_quota(self):
        for _ in range(AI_RATE_LIMITS[self.feature]):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user_id,
                    self.feature,
                )
            )

    def test_ai_feedback_allowed_with_available_quota(self):
        feedback, source = self.get_feedback()

        self.assertEqual(source, "gemini")
        self.assertTrue(feedback)
        self.mock_generate.assert_called_once()

    def test_successful_feedback_consumes_one_quota(self):
        self.get_feedback()

        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

    def test_exhausted_quota_returns_rule_based_feedback(self):
        self.exhaust_quota()

        feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.assertTrue(feedback)
        self.mock_generate.assert_not_called()

    def test_fallback_contains_correct_assessment_metrics(self):
        self.exhaust_quota()

        feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.assertIn("2 of 4", feedback)
        self.assertIn("Incorrect: 1", feedback)
        self.assertIn("unattempted: 1", feedback)

        self.mock_generate.assert_not_called()

    def test_cache_failure_returns_rule_based_feedback(self):
        with patch(
            "preparation_ab.ai_rate_limiter.cache.add",
            side_effect=ConnectionError("Cache unavailable"),
        ):
            with self.assertLogs(
                "preparation_ab.ai_rate_limiter",
                level="ERROR",
            ):
                feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.assertTrue(feedback)
        self.mock_generate.assert_not_called()

    def test_missing_gemini_client_does_not_consume_quota(self):
        with patch(
            "preparation_ab.views.assessments.gemini_client",
            None,
        ):
            feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.assertTrue(feedback)
        self.assertIsNone(cache.get(self.key))

    def test_gemini_failure_returns_rule_based_feedback(self):
        self.mock_generate.side_effect = RuntimeError(
            "Simulated Gemini failure"
        )

        feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.assertTrue(feedback)
        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

    def test_feedback_allowed_after_quota_reset(self):
        self.exhaust_quota()

        feedback, source = self.get_feedback()

        self.assertEqual(source, "rule_based")
        self.mock_generate.assert_not_called()

        cache.delete(self.key)

        feedback, source = self.get_feedback()

        self.assertEqual(source, "gemini")
        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

    def test_other_user_unaffected_by_exhausted_quota(self):
        self.exhaust_quota()

        other_user_id = 1002

        other_key = build_ai_rate_limit_key(
            other_user_id,
            self.feature,
        )

        cache.delete(other_key)
        self.addCleanup(cache.delete, other_key)

        feedback, source = _assessment_feedback(
            self.category,
            self.details,
            60,
            other_user_id,
        )

        self.assertEqual(source, "gemini")
        self.assertEqual(cache.get(other_key), 1)
        self.mock_generate.assert_called_once()

    def test_other_ai_feature_unaffected(self):
        self.exhaust_quota()

        other_feature = "coding_evaluation"

        other_key = build_ai_rate_limit_key(
            self.user_id,
            other_feature,
        )

        cache.delete(other_key)
        self.addCleanup(cache.delete, other_key)

        self.assertTrue(
            check_ai_rate_limit(
                self.user_id,
                other_feature,
            )
        )

        self.assertEqual(cache.get(other_key), 1)
