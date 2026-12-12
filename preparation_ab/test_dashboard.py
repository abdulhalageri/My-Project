"""Dashboard and shared placement progress integration tests."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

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
)


class DashboardTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username="dashboardstudent01",
            email="dashboard@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        cls.other_user = CustomUser.objects.create_user(
            username="dashboardstudent02",
            email="dashboardother@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

        cls.category = Category.objects.create(
            name="Quantitative Aptitude",
            description="Dashboard test category",
            time_per_question=60,
        )

        cls.problem = CodingProblem.objects.create(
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

    def setUp(self):
        self.client.force_login(self.user)

    def get_dashboard(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        return response

    def create_resume(self, user=None, **kwargs):
        data = {
            "user": user or self.user,
            "file": "resumes/dashboard_test.pdf",
            "original_filename": "dashboard_test.pdf",
            "overall_score": 75,
            "analysis_json": {"overall_score": 75},
        }
        data.update(kwargs)
        return ResumeUpload.objects.create(**data)

    def create_assessment(self, user=None, **kwargs):
        data = {
            "user": user or self.user,
            "category": self.category,
            "score": 4,
            "total_questions": 10,
            "attempted_questions": 10,
            "time_taken_seconds": 300,
        }
        data.update(kwargs)
        return AssessmentAttempt.objects.create(**data)

    def create_coding(self, user=None, **kwargs):
        data = {
            "user": user or self.user,
            "problem": self.problem,
            "title": "Addition",
            "language": "python",
            "code": "print(5)",
            "score": 100,
            "evaluation_status": "completed",
            "test_cases_passed": 5,
            "total_test_cases": 5,
        }
        data.update(kwargs)
        return CodingSubmission.objects.create(**data)

    def create_interview(
        self, round_type, user=None, **kwargs
    ):
        data = {
            "user": user or self.user,
            "round_type": round_type,
            "status": "Completed",
            "evaluation_status": "completed",
            "score": 80,
            "total_questions": 10,
            "attempted_questions": 10,
        }
        data.update(kwargs)
        return MockInterviewSession.objects.create(**data)

    def complete_all_stages(self, user=None):
        self.create_resume(user=user)
        self.create_assessment(user=user)
        self.create_coding(user=user)
        self.create_interview(
            "Technical", user=user, score=60
        )
        self.create_interview(
            "HR", user=user, score=70
        )

    def get_scores(self, response):
        return {
            stat["title"]: stat["score"]
            for stat in response.context["performance_stats"]
        }

    def test_anonymous_user_redirected_to_login(self):
        self.client.logout()

        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response,
            reverse("login") + "?next=" + reverse("dashboard"),
            fetch_redirect_response=False,
        )

    def test_new_student_has_zero_progress(self):
        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 0)
        self.assertEqual(response.context["completed_count"], 0)
        self.assertEqual(response.context["pending_count"], 5)
        self.assertEqual(response.context["total_stages"], 5)
        self.assertTrue(response.context["roadmap_locked"])

        self.assertEqual(
            response.context["recent_activities"], []
        )

        self.assertTrue(
            all(
                score is None
                for score in self.get_scores(response).values()
            )
        )

    def test_one_completed_stage_has_twenty_percent(self):
        self.create_resume()

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 20)
        self.assertEqual(response.context["completed_count"], 1)
        self.assertEqual(response.context["pending_count"], 4)

    def test_new_student_continue_button_targets_resume(self):
        response = self.get_dashboard()

        self.assertEqual(
            response.context["next_stage"]["title"],
            "Resume Analysis",
        )
        self.assertEqual(
            response.context["continue_url"],
            reverse("resume_upload"),
        )
        self.assertEqual(
            response.context["continue_label"],
            "Continue Preparation",
        )

    def test_next_stage_changes_after_resume_completion(self):
        self.create_resume()

        response = self.get_dashboard()

        self.assertEqual(
            response.context["next_stage"]["title"],
            "Aptitude Assessment",
        )
        self.assertEqual(
            response.context["continue_url"],
            reverse("assessment_list"),
        )

    def test_four_completed_stages_keep_roadmap_locked(self):
        self.create_resume()
        self.create_assessment()
        self.create_coding()
        self.create_interview("Technical")

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 80)
        self.assertTrue(response.context["roadmap_locked"])
        self.assertEqual(
            response.context["next_stage"]["title"],
            "HR Interview",
        )

    def test_all_five_stages_unlock_roadmap(self):
        self.complete_all_stages()

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 100)
        self.assertEqual(response.context["completed_count"], 5)
        self.assertEqual(response.context["pending_count"], 0)
        self.assertFalse(response.context["roadmap_locked"])
        self.assertIsNone(response.context["next_stage"])

        self.assertEqual(
            response.context["continue_url"],
            reverse("recommendations"),
        )
        self.assertEqual(
            response.context["continue_label"],
            "View Career Roadmap",
        )

    def test_performance_overview_displays_correct_scores(self):
        self.complete_all_stages()

        response = self.get_dashboard()

        self.assertEqual(
            self.get_scores(response),
            {
                "Resume ATS Score": 75,
                "Aptitude Score": 40,
                "Coding Score": 100,
                "Technical Interview": 60,
                "HR Interview": 70,
            },
        )

    def test_latest_valid_scores_are_selected(self):
        self.complete_all_stages()

        self.create_resume(overall_score=90)
        self.create_assessment(score=9)
        self.create_coding(score=80)
        self.create_interview("Technical", score=95)
        self.create_interview("HR", score=85)

        response = self.get_dashboard()

        self.assertEqual(
            self.get_scores(response),
            {
                "Resume ATS Score": 90,
                "Aptitude Score": 90,
                "Coding Score": 80,
                "Technical Interview": 95,
                "HR Interview": 85,
            },
        )

    def test_valid_zero_scores_are_not_missing_scores(self):
        self.create_resume(
            overall_score=0,
            analysis_json={"overall_score": 0},
        )
        self.create_assessment(score=0)
        self.create_coding(
            score=0,
            test_cases_passed=0,
        )
        self.create_interview("Technical", score=0)
        self.create_interview("HR", score=0)

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 100)

        for score in self.get_scores(response).values():
            self.assertIsNotNone(score)
            self.assertEqual(score, 0)

    def test_unavailable_evaluations_do_not_complete_stages(self):
        self.create_resume(analysis_json={})

        self.create_coding(
            evaluation_status="unavailable",
            score=0,
            test_cases_passed=0,
            total_test_cases=0,
        )

        self.create_interview(
            "Technical",
            evaluation_status="unavailable",
            score=0,
        )

        self.create_interview(
            "HR",
            status="Failed",
            evaluation_status="terminated",
            score=0,
        )

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 0)

        self.assertTrue(
            all(
                score is None
                for score in self.get_scores(response).values()
            )
        )

    def test_unavailable_coding_does_not_replace_valid_score(self):
        self.create_coding(score=80)

        self.create_coding(
            evaluation_status="unavailable",
            score=0,
            test_cases_passed=0,
            total_test_cases=0,
        )

        response = self.get_dashboard()

        self.assertEqual(
            self.get_scores(response)["Coding Score"], 80
        )

    def test_unavailable_activity_has_no_score(self):
        self.create_coding(
            evaluation_status="unavailable",
            score=0,
            test_cases_passed=0,
            total_test_cases=0,
        )

        response = self.get_dashboard()
        activity = response.context["recent_activities"][0]

        self.assertEqual(activity["status"], "Not Evaluated")
        self.assertIsNone(activity["score"])

    def test_terminated_interview_activity_has_no_score(self):
        self.create_interview(
            "Technical",
            status="Failed",
            evaluation_status="terminated",
            score=0,
        )

        response = self.get_dashboard()
        activity = response.context["recent_activities"][0]

        self.assertEqual(activity["status"], "Terminated")
        self.assertIsNone(activity["score"])

    def test_recent_activity_is_sorted_newest_first(self):
        now = timezone.now()

        resume = self.create_resume()
        assessment = self.create_assessment()
        coding = self.create_coding()
        interview = self.create_interview("Technical")

        ResumeUpload.objects.filter(pk=resume.pk).update(
            uploaded_at=now - timedelta(minutes=40)
        )

        AssessmentAttempt.objects.filter(pk=assessment.pk).update(
            completed_at=now - timedelta(minutes=30)
        )

        CodingSubmission.objects.filter(pk=coding.pk).update(
            submitted_at=now - timedelta(minutes=20)
        )

        MockInterviewSession.objects.filter(pk=interview.pk).update(
            created_at=now - timedelta(minutes=10)
        )

        response = self.get_dashboard()

        self.assertEqual(
            [
                activity["title"]
                for activity in response.context["recent_activities"]
            ],
            [
                "Technical Interview",
                "Coding Round",
                "Aptitude Assessment",
                "Resume Analysis",
            ],
        )

    def test_recent_activity_is_limited_to_five_records(self):
        for _ in range(7):
            self.create_assessment()

        response = self.get_dashboard()

        self.assertEqual(
            len(response.context["recent_activities"]), 5
        )

    def test_other_student_data_is_not_visible(self):
        self.complete_all_stages(user=self.other_user)

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 0)
        self.assertEqual(response.context["recent_activities"], [])

        self.assertTrue(
            all(
                score is None
                for score in self.get_scores(response).values()
            )
        )

        self.create_resume(overall_score=55)

        response = self.get_dashboard()

        self.assertEqual(response.context["progress_percent"], 20)
        self.assertEqual(
            self.get_scores(response)["Resume ATS Score"], 55
        )
        self.assertEqual(
            len(response.context["recent_activities"]), 1
        )

    def test_dashboard_and_locked_career_roadmap_are_consistent(self):
        self.create_resume()
        self.create_assessment()

        dashboard = self.get_dashboard()

        with patch(
            "preparation_ab.views.recommendations.gemini_client"
        ) as gemini, patch(
            "preparation_ab.views.recommendations.openai_client"
        ) as openai:

            career = self.client.get(reverse("recommendations"))

            self.assertEqual(career.status_code, 200)

            for key in (
                "progress_percent",
                "completed_count",
                "roadmap_locked",
                "next_stage",
                "stages",
            ):
                self.assertEqual(
                    dashboard.context[key],
                    career.context[key],
                )

            gemini.models.generate_content.assert_not_called()
            openai.with_options.assert_not_called()

    def test_dashboard_does_not_consume_ai_quota(self):
        self.complete_all_stages()

        keys = [
            build_ai_rate_limit_key(self.user.pk, feature)
            for feature in AI_RATE_LIMITS
        ]

        before = {
            key: cache.get(key)
            for key in keys
        }

        self.get_dashboard()
        self.get_dashboard()

        after = {
            key: cache.get(key)
            for key in keys
        }

        self.assertEqual(before, after)
