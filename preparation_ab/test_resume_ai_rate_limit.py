
"""Resume AI rate limiting integration tests."""

import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from preparation_ab.models import CustomUser, ResumeUpload

from preparation_ab.ai_rate_limiter import (
    AI_RATE_LIMITS,
    build_ai_rate_limit_key,
    check_ai_rate_limit,
)


class ResumeAIRateLimitTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create_user(
            username="resumestudent01",
            email="resume@example.com",
            password="TestPassword@123",
            email_verified=True,
        )

    def setUp(self):
        self.client.force_login(self.user)

        self.feature = "resume_analysis"

        self.key = build_ai_rate_limit_key(
            self.user.pk,
            self.feature,
        )

        cache.delete(self.key)
        self.addCleanup(cache.delete, self.key)

        self.media_dir = TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)

        self.media_override = override_settings(
            MEDIA_ROOT=self.media_dir.name
        )

        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.gemini_patch = patch(
            "preparation_ab.views.resume_analysis.gemini_client"
        )

        self.mock_gemini = self.gemini_patch.start()
        self.addCleanup(self.gemini_patch.stop)

        self.mock_generate = (
            self.mock_gemini.models.generate_content
        )

        self.analysis_response = SimpleNamespace(
            text=json.dumps({
                "personal_info": {
                    "name": "Test Student",
                },
                "executive_summary": "Python developer.",
                "qualifications": [],
                "experience": [],
                "certifications": [],
                "skills_assessment": {
                    "technical_skills": ["Python"],
                    "recommended_skills": ["Django"],
                },
                "ats_metrics": {
                    "overall_score": 75,
                    "breakdown": [],
                    "missing_keywords": [],
                },
                "suggestions": ["Improve project details."],
                "recommended_roles": [],
            })
        )

        self.mock_generate.return_value = (
            self.analysis_response
        )

        self.pdf_patch = patch(
            "preparation_ab.views.resume_analysis.PdfReader"
        )

        self.mock_pdf = self.pdf_patch.start()
        self.addCleanup(self.pdf_patch.stop)

        self.mock_pdf.return_value.pages = [
            SimpleNamespace(
                extract_text=lambda: "Python developer resume."
            )
        ]

    def upload_resume(
        self,
        filename="resume.pdf",
        content=b"Test resume content",
        content_type="application/pdf",
    ):
        resume = SimpleUploadedFile(
            filename,
            content,
            content_type=content_type,
        )

        return self.client.post(
            reverse("resume_upload"),
            {"resume": resume},
        )

    def exhaust_quota(self):
        for _ in range(AI_RATE_LIMITS[self.feature]):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk,
                    self.feature,
                )
            )

    def assert_no_saved_analysis(self):
        self.assertEqual(
            ResumeUpload.objects.filter(
                user=self.user
            ).count(),
            0,
        )

    def assert_blocked(self, response):
        self.assertRedirects(
            response,
            reverse("resume_upload"),
            fetch_redirect_response=False,
        )

        self.assert_no_saved_analysis()

    def test_normal_pdf_consumes_one_quota(self):
        response = self.upload_resume()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

        saved = ResumeUpload.objects.get(user=self.user)

        self.assertEqual(saved.overall_score, 75)
        self.assertEqual(
            saved.analysis_json["overall_score"],
            75,
        )

    def test_exhausted_quota_blocks_pdf_analysis(self):
        self.exhaust_quota()

        response = self.upload_resume()

        self.assert_blocked(response)
        self.mock_generate.assert_not_called()

    def test_scanned_pdf_consumes_two_quota(self):
        self.mock_pdf.return_value.pages = [
            SimpleNamespace(extract_text=lambda: "")
        ]

        self.mock_generate.side_effect = [
            SimpleNamespace(
                text="Extracted scanned resume text."
            ),
            self.analysis_response,
        ]

        response = self.upload_resume()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 2)
        self.assertEqual(
            self.mock_generate.call_count, 2
        )

        self.assertEqual(
            ResumeUpload.objects.filter(
                user=self.user
            ).count(),
            1,
        )

    def test_image_consumes_two_quota(self):
        self.mock_generate.side_effect = [
            SimpleNamespace(
                text="Extracted image resume text."
            ),
            self.analysis_response,
        ]

        response = self.upload_resume(
            filename="resume.png",
            content_type="image/png",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 2)
        self.assertEqual(
            self.mock_generate.call_count, 2
        )

        self.assertEqual(
            ResumeUpload.objects.filter(
                user=self.user
            ).count(),
            1,
        )

    def test_exhausted_quota_blocks_image_extraction(self):
        self.exhaust_quota()

        response = self.upload_resume(
            filename="resume.jpg",
            content_type="image/jpeg",
        )

        self.assert_blocked(response)
        self.mock_generate.assert_not_called()

    def test_exhausted_quota_blocks_scanned_pdf(self):
        self.exhaust_quota()

        self.mock_pdf.return_value.pages = [
            SimpleNamespace(extract_text=lambda: "")
        ]

        response = self.upload_resume()

        self.assert_blocked(response)
        self.mock_generate.assert_not_called()

    def test_quota_exhausted_after_extraction(self):
        for _ in range(
            AI_RATE_LIMITS[self.feature] - 1
        ):
            self.assertTrue(
                check_ai_rate_limit(
                    self.user.pk,
                    self.feature,
                )
            )

        self.mock_generate.return_value = (
            SimpleNamespace(
                text="Extracted resume text."
            )
        )

        response = self.upload_resume(
            filename="resume.png",
            content_type="image/png",
        )

        self.assert_blocked(response)
        self.mock_generate.assert_called_once()

    def test_invalid_extension_does_not_consume_quota(self):
        response = self.upload_resume(
            filename="resume.exe",
            content_type="application/octet-stream",
        )

        self.assert_blocked(response)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_oversized_file_does_not_consume_quota(self):
        response = self.upload_resume(
            content=b"x" * (5 * 1024 * 1024 + 1)
        )

        self.assert_blocked(response)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_missing_file_does_not_consume_quota(self):
        response = self.client.post(
            reverse("resume_upload"),
            {},
        )

        self.assert_blocked(response)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_get_page_does_not_consume_quota(self):
        response = self.client.get(
            reverse("resume_upload")
        )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_missing_gemini_client_blocks_analysis(self):
        with patch(
            "preparation_ab.views.resume_analysis.gemini_client",
            None,
        ):
            response = self.upload_resume()

        self.assert_blocked(response)
        self.assertIsNone(cache.get(self.key))
        self.mock_generate.assert_not_called()

    def test_cache_failure_blocks_analysis(self):
        with patch(
            "preparation_ab.ai_rate_limiter.cache.add",
            side_effect=ConnectionError(
                "Cache unavailable"
            ),
        ):
            with self.assertLogs(
                "preparation_ab.ai_rate_limiter",
                level="ERROR",
            ):
                response = self.upload_resume()

        self.assert_blocked(response)
        self.mock_generate.assert_not_called()

    def test_quota_reset_allows_analysis(self):
        self.exhaust_quota()

        cache.delete(self.key)

        response = self.upload_resume()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(cache.get(self.key), 1)
        self.mock_generate.assert_called_once()

        self.assertEqual(
            ResumeUpload.objects.filter(
                user=self.user
            ).count(),
            1,
        )
