
"""Mock interview AI rate limiting integration tests."""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from preparation_ab.models import (
    CustomUser,
    MockInterviewSession,
)

from preparation_ab.ai_rate_limiter import (
    AI_RATE_LIMITS,
    build_ai_rate_limit_key,
    check_ai_rate_limit,
)


class InterviewAIRateLimitTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username="interviewstudent01",
            email="interview@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

    def setUp(self):
        self.client.force_login(self.user)

        self.feature = "interview_evaluation"

        self.key = build_ai_rate_limit_key(
            self.user.pk,
            self.feature,
        )

        cache.delete(self.key)
        self.addCleanup(cache.delete, self.key)

        self.token = uuid.uuid4().hex

        self.questions = [
            {
                "id": i,
                "text": f"Interview question {i}",
            }
            for i in range(1, 11)
        ]

        session = self.client.session

        session["active_mock_interview"] = {
            "token": self.token,
            "round_type": "HR",
            "language": "General",
            "questions": self.questions,
        }

        session.save()

        self.payload = {
            "interview_token": self.token,
            "status": "Completed",
            "warnings": 0,
            "violation_reason": "",
            "metrics": {
                "wpm": 100,
                "confidence": 80,
                "filler_count": 0,
            },
            "answers": [
                {
                    "question_id": 1,
                    "answer": "My sample interview answer.",
                }
            ],
        }

        self.gemini_patch = patch(
            "preparation_ab.views.mock_interviews.gemini_client"
        )

        self.mock_gemini = self.gemini_patch.start()
        self.addCleanup(self.gemini_patch.stop)

        self.mock_generate = (
            self.mock_gemini.models.generate_content
        )

        self.mock_generate.return_value = SimpleNamespace(
            text=json.dumps({
                "evaluations": [
                    {
                        "question_id": 1,
                        "marks": 10,
                        "feedback": "Good answer.",
                        "expected_answer": "Sample answer.",
                    }
                ],
                "overall_feedback": "Good performance.",
                "strengths": ["Clear answer"],
                "areas_for_improvement": [
                    "Attempt remaining questions"
                ],
            })
        )

    def submit_interview(self, **changes):
        payload = dict(self.payload)
        payload.update(changes)

        return self.client.post(
            reverse("process_mock_interview"),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def exhaust_quota(self):
        for _ in range(AI_RATE_LIMITS[self.feature]):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk,
                    self.feature,
                )
            )

    def get_saved_session(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["status"], "success"
        )

        return MockInterviewSession.objects.get(
            pk=response.json()["session_id"],
            user=self.user,
        )

    def test_available_quota_allows_evaluation(self):
        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertEqual(
            session.evaluation_status, "completed"
        )
        self.assertEqual(session.score, 10)
        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

    def test_exhausted_quota_blocks_ai_call(self):
        self.exhaust_quota()

        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertEqual(
            session.evaluation_status, "unavailable"
        )
        self.assertEqual(session.status, "Completed")
        self.mock_generate.assert_not_called()

    def test_blocked_evaluation_preserves_answers(self):
        self.exhaust_quota()

        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertEqual(session.attempted_questions, 1)
        self.assertEqual(session.unanswered_questions, 9)
        self.assertEqual(session.total_questions, 10)

        answer = session.answer_details[0]

        self.assertEqual(
            answer["answer"],
            "My sample interview answer.",
        )
        self.assertIsNone(answer["marks"])
        self.assertEqual(
            answer["result"], "Not Evaluated"
        )
        self.assertIn(
            "My sample interview answer.",
            session.transcript,
        )

        self.mock_generate.assert_not_called()

    def test_blocked_evaluation_has_no_assigned_marks(self):
        self.exhaust_quota()

        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertEqual(session.score, 0)
        self.assertEqual(session.correct_answers, 0)
        self.assertEqual(session.incorrect_answers, 0)
        self.assertEqual(
            session.partially_correct_answers, 0
        )
        self.assertIn(
            "no performance score",
            session.feedback,
        )

    def test_completed_replay_does_not_consume_quota(self):
        response = self.submit_interview()
        original = self.get_saved_session(response)

        original_count = cache.get(self.key)

        replay = self.submit_interview()
        repeated = self.get_saved_session(replay)

        self.assertEqual(original.pk, repeated.pk)
        self.assertEqual(
            cache.get(self.key), original_count
        )
        self.assertEqual(
            MockInterviewSession.objects.count(), 1
        )
        self.mock_generate.assert_called_once()

    def test_invalid_token_does_not_consume_quota(self):
        response = self.submit_interview(
            interview_token=uuid.uuid4().hex
        )

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(cache.get(self.key))
        self.assertEqual(
            MockInterviewSession.objects.count(), 0
        )
        self.mock_generate.assert_not_called()

    def test_terminated_interview_does_not_consume_quota(self):
        response = self.submit_interview(
            status="Failed",
            warnings=1,
        )

        session = self.get_saved_session(response)

        self.assertEqual(
            session.evaluation_status, "terminated"
        )
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_empty_answers_do_not_consume_quota(self):
        response = self.submit_interview(answers=[])
        session = self.get_saved_session(response)

        self.assertEqual(session.attempted_questions, 0)
        self.assertEqual(session.unanswered_questions, 10)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_missing_gemini_client_preserves_interview(self):
        with patch(
            "preparation_ab.views.mock_interviews.gemini_client",
            None,
        ):
            response = self.submit_interview()

        session = self.get_saved_session(response)

        self.assertEqual(
            session.evaluation_status, "unavailable"
        )
        self.assertEqual(session.attempted_questions, 1)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_cache_failure_preserves_interview(self):
        with patch(
            "preparation_ab.ai_rate_limiter.cache.add",
            side_effect=ConnectionError("Cache unavailable"),
        ):
            with self.assertLogs(
                "preparation_ab.ai_rate_limiter",
                level="ERROR",
            ):
                response = self.submit_interview()

        session = self.get_saved_session(response)

        self.assertEqual(
            session.evaluation_status, "unavailable"
        )
        self.assertEqual(session.attempted_questions, 1)
        self.mock_generate.assert_not_called()


    def test_ai_prompt_contains_authoritative_coverage(self):
        response = self.submit_interview()
        self.get_saved_session(response)

        self.mock_generate.assert_called_once()

        prompt = self.mock_generate.call_args.kwargs["contents"]

        self.assertIn("Total questions: 10", prompt)
        self.assertIn("Attempted questions: 1", prompt)
        self.assertIn("Unanswered questions: 9", prompt)

    def test_completed_feedback_contains_coverage(self):
        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertIn(
            "Interview coverage: 1 out of 10 questions attempted.",
            session.feedback,
        )
        self.assertIn(
            "9 questions unanswered.",
            session.feedback,
        )
        self.assertIn("Good performance.", session.feedback)
        self.assertEqual(session.score, 10)

    def test_unavailable_feedback_contains_coverage(self):
        self.exhaust_quota()

        response = self.submit_interview()
        session = self.get_saved_session(response)

        self.assertEqual(session.evaluation_status, "unavailable")
        self.assertIn(
            "Interview coverage: 1 out of 10 questions attempted.",
            session.feedback,
        )
        self.assertIn("9 questions unanswered.", session.feedback)
        self.mock_generate.assert_not_called()

    def test_empty_interview_feedback_contains_coverage(self):
        response = self.submit_interview(answers=[])
        session = self.get_saved_session(response)

        self.assertIn(
            "Interview coverage: 0 out of 10 questions attempted.",
            session.feedback,
        )
        self.assertIn("10 questions unanswered.", session.feedback)
        self.mock_generate.assert_not_called()

    def test_terminated_interview_has_no_completed_coverage_summary(self):
        response = self.submit_interview(
            status="Failed",
            warnings=1,
        )
        session = self.get_saved_session(response)

        self.assertEqual(session.evaluation_status, "terminated")
        self.assertNotIn("Interview coverage:", session.feedback)
        self.mock_generate.assert_not_called()

    def test_result_template_uses_answer_coverage(self):
        from django.template.loader import get_template

        response = self.submit_interview()
        session = self.get_saved_session(response)

        template = get_template(
            "preparation_ab/mock_interviews/mock_interview_result.html"
        )

        template_source = template.template.source

        self.assertIn("Answer Coverage", template_source)
        self.assertIn(
            "{{ session.attempted_questions }}/{{ session.total_questions }}",
            template_source,
        )
        self.assertNotIn("Estimated Fluency", template_source)
        self.assertNotIn(
            "{{ session.confidence_score }}",
            template_source,
        )
        self.assertEqual(session.attempted_questions, 1)
        self.assertEqual(session.total_questions, 10)

