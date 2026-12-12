
"""Career recommendations AI rate limiting integration tests."""

import json
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from preparation_ab.models import (
    CustomUser,
    ResumeUpload,
    Category,
    AssessmentAttempt,
    CodingProblem,
    CodingSubmission,
    MockInterviewSession,
)

from preparation_ab.ai_rate_limiter import (
    AI_RATE_LIMITS,
    build_ai_rate_limit_key,
    check_ai_rate_limit,
)


class RecommendationAIRateLimitTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username="careerstudent01",
            email="career@example.com",
            password="TestPassword@123",
            email_verified=True,
            skills="Python, Django, SQL",
        )

        cls.locked_user = CustomUser.objects.create_user(
            username="careerstudent02",
            email="careerlocked@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        ResumeUpload.objects.create(
            user=cls.user,
            file="resumes/test_resume.pdf",
            original_filename="test_resume.pdf",
            overall_score=80,
            analysis_json={"overall_score": 80},
        )

        category = Category.objects.create(
            name="Quantitative Aptitude",
            description="Test category",
            time_per_question=60,
        )

        AssessmentAttempt.objects.create(
            user=cls.user,
            category=category,
            score=8,
            total_questions=10,
            attempted_questions=10,
            time_taken_seconds=300,
        )

        problem = CodingProblem.objects.create(
            title="Addition",
            description="Add two numbers.",
            difficulty="Basic",
            company_tag="TCS",
            time_limit_minutes=15,
            sample_input="2 3",
            sample_output="5",
            test_cases=[
                {"input": "2 3", "output": "5"}
            ],
        )

        CodingSubmission.objects.create(
            user=cls.user,
            problem=problem,
            title="Addition",
            language="python",
            code="print(sum(map(int, input().split())))",
            score=100,
            evaluation_status="completed",
            test_cases_passed=5,
            total_test_cases=5,
            ai_feedback="Correct solution.",
        )

        for round_type in ["Technical", "HR"]:
            MockInterviewSession.objects.create(
                user=cls.user,
                round_type=round_type,
                status="Completed",
                evaluation_status="completed",
                score=80,
                total_questions=10,
                attempted_questions=10,
                correct_answers=8,
                incorrect_answers=2,
            )

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

        self.client.force_login(self.user)

        self.feature = "career_recommendations"

        self.key = build_ai_rate_limit_key(
            self.user.pk,
            self.feature,
        )

        self.gemini_patch = patch(
            "preparation_ab.views.recommendations.gemini_client"
        )

        self.mock_gemini = self.gemini_patch.start()
        self.addCleanup(self.gemini_patch.stop)

        self.openai_patch = patch(
            "preparation_ab.views.recommendations.openai_client"
        )

        self.mock_openai = self.openai_patch.start()
        self.addCleanup(self.openai_patch.stop)

        self.mock_gemini_generate = (
            self.mock_gemini.models.generate_content
        )

        self.mock_openai_generate = (
            self.mock_openai.with_options.return_value
            .chat.completions.create
        )

        self.ai_data = {
            "job_recommendations": [
                {
                    "title": "Junior Python Developer",
                    "reason": "Matches Python skills.",
                    "skill_level": "Beginner",
                }
            ],
            "test_recommendations": [],
            "career_paths": [],
        }

        self.mock_gemini_generate.return_value = (
            SimpleNamespace(
                text=json.dumps(self.ai_data)
            )
        )

        self.mock_openai_generate.return_value = (
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(self.ai_data)
                        )
                    )
                ]
            )
        )

    def get_recommendations(self):
        return self.client.get(
            reverse("recommendations")
        )

    def exhaust_quota(self):
        for _ in range(AI_RATE_LIMITS[self.feature]):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk,
                    self.feature,
                )
            )

    def assert_no_provider_calls(self):
        self.mock_gemini_generate.assert_not_called()
        self.mock_openai_generate.assert_not_called()

    def assert_offline_recommendations(self, response):
        self.assertEqual(response.status_code, 200)

        recommendations = response.context["recoms"]

        self.assertTrue(recommendations)

        self.assertTrue(
            any(
                item["title"] == "Python Backend Developer"
                for item in recommendations
            )
        )

    def test_locked_roadmap_does_not_consume_quota(self):
        self.client.force_login(self.locked_user)

        response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["roadmap_locked"])
        self.assertEqual(
            response.context["completed_count"], 0
        )

        locked_key = build_ai_rate_limit_key(
            self.locked_user.pk,
            self.feature,
        )

        self.assertIsNone(cache.get(locked_key))
        self.assert_no_provider_calls()

    def test_gemini_success_consumes_one_quota(self):
        response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 1)

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_not_called()

        self.assertEqual(
            response.context["recoms"][0]["title"],
            "Job: Junior Python Developer (Beginner)",
        )

    def test_cached_result_does_not_consume_extra_quota(self):
        first = self.get_recommendations()
        second = self.get_recommendations()

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)

        self.assertEqual(
            first.context["recoms"],
            second.context["recoms"],
        )

        self.assertEqual(cache.get(self.key), 1)
        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_not_called()

    def test_exhausted_quota_uses_offline_recommendations(self):
        self.exhaust_quota()

        response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assert_no_provider_calls()

    def test_gemini_failure_uses_openai_fallback(self):
        self.mock_gemini_generate.side_effect = (
            RuntimeError("Gemini unavailable")
        )

        with self.assertLogs(level="WARNING"):
            response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 2)

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_called_once()

        self.assertEqual(
            response.context["recoms"][0]["title"],
            "Job: Junior Python Developer (Beginner)",
        )

    def test_openai_fallback_blocked_when_quota_exhausted(self):
        for _ in range(
            AI_RATE_LIMITS[self.feature] - 1
        ):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk,
                    self.feature,
                )
            )

        self.mock_gemini_generate.side_effect = (
            RuntimeError("Gemini unavailable")
        )

        with self.assertLogs(level="WARNING"):
            response = self.get_recommendations()

        self.assert_offline_recommendations(response)

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_not_called()

    def test_missing_gemini_uses_openai_only(self):
        with patch(
            "preparation_ab.views.recommendations.gemini_client",
            None,
        ):
            response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 1)

        self.mock_gemini_generate.assert_not_called()
        self.mock_openai_generate.assert_called_once()

    def test_both_providers_missing_uses_no_quota(self):
        with patch(
            "preparation_ab.views.recommendations.gemini_client",
            None,
        ), patch(
            "preparation_ab.views.recommendations.openai_client",
            None,
        ):
            response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assertIsNone(cache.get(self.key))
        self.assert_no_provider_calls()

    def test_both_providers_fail_uses_offline_recommendations(self):
        self.mock_gemini_generate.side_effect = (
            RuntimeError("Gemini unavailable")
        )

        self.mock_openai_generate.side_effect = (
            RuntimeError("OpenAI unavailable")
        )

        with self.assertLogs(level="WARNING"):
            response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assertEqual(cache.get(self.key), 2)

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_called_once()

    def test_cache_read_failure_blocks_provider_calls(self):
        with patch(
            "preparation_ab.views.recommendations.cache.get",
            side_effect=ConnectionError("Cache unavailable"),
        ):
            with self.assertLogs(level="WARNING"):
                response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assert_no_provider_calls()
        self.assertIsNone(cache.get(self.key))

    def test_rate_limiter_cache_failure_blocks_providers(self):
        with patch(
            "preparation_ab.ai_rate_limiter.cache.add",
            side_effect=ConnectionError("Cache unavailable"),
        ):
            with self.assertLogs(
                "preparation_ab.ai_rate_limiter",
                level="ERROR",
            ):
                response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assert_no_provider_calls()

    def test_cache_write_failure_still_displays_ai_result(self):
        with patch(
            "preparation_ab.views.recommendations.cache.set",
            side_effect=ConnectionError("Cache unavailable"),
        ):
            with self.assertLogs(level="WARNING"):
                response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["recoms"][0]["title"],
            "Job: Junior Python Developer (Beginner)",
        )

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_not_called()

    def test_cached_offline_result_avoids_provider_calls(self):
        self.exhaust_quota()

        first = self.get_recommendations()
        count_after_first = cache.get(self.key)

        second = self.get_recommendations()

        self.assert_offline_recommendations(first)
        self.assert_offline_recommendations(second)

        self.assertEqual(
            cache.get(self.key),
            count_after_first,
        )

        self.assert_no_provider_calls()

    def test_quota_and_cache_reset_allows_ai_again(self):
        self.exhaust_quota()

        first = self.get_recommendations()
        self.assert_offline_recommendations(first)

        cache.clear()

        second = self.get_recommendations()

        self.assertEqual(second.status_code, 200)
        self.assertEqual(cache.get(self.key), 1)

        self.mock_gemini_generate.assert_called_once()
        self.mock_openai_generate.assert_not_called()


    def test_gemini_result_has_ai_source(self):
        response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["recommendation_source"], "ai"
        )
        self.assertContains(response, "AI Reasoning")
        self.assertNotContains(response, "Rule-Based Reasoning")

    def test_openai_result_has_ai_source(self):
        self.mock_gemini_generate.side_effect = RuntimeError(
            "Gemini unavailable"
        )

        with self.assertLogs(level="WARNING"):
            response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["recommendation_source"], "ai"
        )
        self.mock_openai_generate.assert_called_once()

    def test_offline_result_has_rule_based_source(self):
        self.exhaust_quota()

        response = self.get_recommendations()

        self.assert_offline_recommendations(response)
        self.assertEqual(
            response.context["recommendation_source"],
            "rule_based",
        )
        self.assertContains(response, "Rule-Based Roadmap")
        self.assertContains(response, "Rule-Based Reasoning")
        self.assertContains(
            response,
            "AI recommendations are currently unavailable.",
        )
        self.assertNotContains(response, "AI Reasoning")

    def test_cached_ai_source_is_preserved(self):
        first = self.get_recommendations()
        second = self.get_recommendations()

        for response in (first, second):
            self.assertEqual(
                response.context["recommendation_source"],
                "ai",
            )

        self.assertEqual(
            first.context["recoms"],
            second.context["recoms"],
        )
        self.assertEqual(cache.get(self.key), 1)
        self.mock_gemini_generate.assert_called_once()

    def test_cached_rule_based_source_is_preserved(self):
        self.exhaust_quota()

        first = self.get_recommendations()
        count = cache.get(self.key)

        second = self.get_recommendations()

        for response in (first, second):
            self.assertEqual(
                response.context["recommendation_source"],
                "rule_based",
            )
            self.assertContains(response, "Rule-Based Reasoning")

        self.assertEqual(
            first.context["recoms"],
            second.context["recoms"],
        )
        self.assertEqual(cache.get(self.key), count)
        self.assert_no_provider_calls()

    def test_invalid_assessment_excluded_from_prompt(self):
        category = Category.objects.create(
            name="Invalid Assessment Fixture",
            description="Invalid assessment",
            time_per_question=60,
        )

        AssessmentAttempt.objects.create(
            user=self.user,
            category=category,
            score=0,
            total_questions=0,
            attempted_questions=0,
            time_taken_seconds=0,
        )

        response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)

        prompt = self.mock_gemini_generate.call_args.kwargs[
            "contents"
        ]

        self.assertNotIn("Invalid Assessment Fixture", prompt)
        self.assertIn(
            "Assessment (Quantitative Aptitude): 8/10",
            prompt,
        )

    def test_unavailable_coding_excluded_from_prompt(self):
        problem = CodingProblem.objects.create(
            title="Unavailable Coding Fixture",
            description="Unavailable evaluation",
            difficulty="Basic",
            company_tag="TCS",
            time_limit_minutes=15,
            sample_input="1",
            sample_output="1",
            test_cases=[{"input": "1", "output": "1"}],
        )

        CodingSubmission.objects.create(
            user=self.user,
            problem=problem,
            title=problem.title,
            language="python",
            code="print(1)",
            score=0,
            evaluation_status="unavailable",
            test_cases_passed=0,
            total_test_cases=1,
        )

        response = self.get_recommendations()

        self.assertEqual(response.status_code, 200)

        prompt = self.mock_gemini_generate.call_args.kwargs[
            "contents"
        ]

        self.assertNotIn("Unavailable Coding Fixture", prompt)
        self.assertIn("Coding (Addition): Score 100%", prompt)

    def test_recommendation_actions_have_real_navigation(self):
        self.exhaust_quota()

        response = self.get_recommendations()

        self.assert_offline_recommendations(response)

        self.assertContains(response, "Explore Assessments")
        self.assertContains(response, "Explore Preparation")
        self.assertContains(
            response,
            f'href="{reverse("assessment_list")}"',
        )
        self.assertContains(
            response,
            f'href="{reverse("dashboard")}"',
        )
        self.assertNotContains(response, "Launch Module")

