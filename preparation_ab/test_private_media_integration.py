
"""
Database-backed integration tests for private interview recordings.

Tests real recording ownership, HTTP Range streaming,
response headers, and file handle cleanup.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from preparation_ab.models import MockInterviewSession



from unittest.mock import patch
from django.db.backends.base.base import BaseDatabaseWrapper


def close_test_response(response):
    with patch.object(
        BaseDatabaseWrapper,
        "close_if_unusable_or_obsolete",
    ):
        response.close()


User = get_user_model()


class PrivateMediaIntegrationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username="recordingowner",
            email="recordingowner@example.com",
            password="StrongTest@123",
            email_verified=True,
        )

        cls.other_user = User.objects.create_user(
            username="recordingother",
            email="recordingother@example.com",
            password="StrongTest@123",
            email_verified=True,
        )

        cls.unverified_user = User.objects.create_user(
            username="recordingunverified",
            email="recordingunverified@example.com",
            password="StrongTest@123",
            email_verified=False,
        )

        cls.owner_session = MockInterviewSession.objects.create(
            user=cls.owner,
            round_type="HR",
            status="Completed",
            title="Owner HR Interview",
            interview_token=uuid4().hex,
            recording="interview_recordings/owner.mp4",
        )

        cls.other_session = MockInterviewSession.objects.create(
            user=cls.other_user,
            round_type="Technical",
            status="Completed",
            title="Other Student Interview",
            interview_token=uuid4().hex,
            recording="interview_recordings/other.mp4",
        )

        cls.unverified_session = MockInterviewSession.objects.create(
            user=cls.unverified_user,
            round_type="HR",
            status="Completed",
            title="Unverified Student Interview",
            interview_token=uuid4().hex,
            recording="interview_recordings/unverified.mp4",
        )

    def setUp(self):
        self.temp_media = TemporaryDirectory()
        self.addCleanup(self.temp_media.cleanup)

        self.media_settings = override_settings(
            MEDIA_ROOT=self.temp_media.name
        )

        self.media_settings.enable()
        self.addCleanup(self.media_settings.disable)

        self.media_root = Path(self.temp_media.name)

        self.recording_dir = (
            self.media_root / "interview_recordings"
        )

        self.recording_dir.mkdir()

        self.recording_content = b"0123456789ABCDEFGHIJ"

        self.owner_file = (
            self.recording_dir / "owner.mp4"
        )

        self.owner_file.write_bytes(
            self.recording_content
        )

        (self.recording_dir / "other.mp4").write_bytes(
            b"Other student private recording"
        )

        (self.recording_dir / "unverified.mp4").write_bytes(
            b"Unverified student recording"
        )

    def recording_url(self, filename="owner.mp4"):
        return reverse(
            "serve_interview_recording",
            args=[filename],
        )

    def read_stream(self, response):
        try:
            return b"".join(response.streaming_content)
        finally:
            close_test_response(response)

    # ======================================================
    # ACTUAL DATABASE OWNERSHIP TESTS
    # ======================================================

    def test_actual_owner_can_access_recording(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url()
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            self.read_stream(response),
            self.recording_content,
        )

    def test_other_student_cannot_access_owner_recording(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

    def test_owner_cannot_access_other_student_recording(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url("other.mp4")
        )

        self.assertEqual(response.status_code, 404)

    def test_anonymous_recording_access_blocked(self):
        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            response.url.startswith(reverse("login"))
        )

    def test_unverified_owner_access_blocked(self):
        self.client.force_login(self.unverified_user)

        response = self.client.get(
            self.recording_url("unverified.mp4")
        )

        self.assertRedirects(
            response,
            reverse("profile"),
            fetch_redirect_response=False,
        )

    def test_recording_without_database_reference_blocked(self):
        self.client.force_login(self.owner)

        orphan_file = (
            self.recording_dir / "orphan.mp4"
        )

        orphan_file.write_bytes(
            b"Private orphan recording"
        )

        response = self.client.get(
            self.recording_url("orphan.mp4")
        )

        self.assertEqual(response.status_code, 404)

    def test_deleted_database_session_blocks_recording(self):
        self.client.force_login(self.owner)

        self.owner_session.delete()

        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

    def test_missing_physical_recording_returns_404(self):
        self.client.force_login(self.owner)

        self.owner_file.unlink()

        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

    # ======================================================
    # HTTP RANGE STREAMING TESTS
    # ======================================================

    def test_explicit_byte_range(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-4",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Range"],
            "bytes 0-4/20",
        )

        self.assertEqual(
            response["Content-Length"],
            "5",
        )

        self.assertEqual(
            self.read_stream(response),
            b"01234",
        )

    def test_open_ended_byte_range(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=5-",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Range"],
            "bytes 5-19/20",
        )

        self.assertEqual(
            response["Content-Length"],
            "15",
        )

        self.assertEqual(
            self.read_stream(response),
            self.recording_content[5:],
        )

    def test_suffix_byte_range(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=-5",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Range"],
            "bytes 15-19/20",
        )

        self.assertEqual(
            self.read_stream(response),
            b"FGHIJ",
        )

    def test_range_end_clamped_to_file_size(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=15-999",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Range"],
            "bytes 15-19/20",
        )

        self.assertEqual(
            self.read_stream(response),
            b"FGHIJ",
        )

    def test_suffix_larger_than_file(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=-999",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Range"],
            "bytes 0-19/20",
        )

        self.assertEqual(
            self.read_stream(response),
            self.recording_content,
        )

    def test_single_byte_range(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=9-9",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            response["Content-Length"],
            "1",
        )

        self.assertEqual(
            self.read_stream(response),
            b"9",
        )

    def test_invalid_byte_ranges_return_416(self):
        self.client.force_login(self.owner)

        invalid_ranges = [
            "bytes=20-",
            "bytes=100-200",
            "bytes=10-5",
            "bytes=-0",
            "bytes=-",
            "bytes=abc-def",
            "bytes=0-4,10-15",
            "items=0-4",
            "bytes=" + ("9" * 200) + "-",
        ]

        for range_header in invalid_ranges:
            with self.subTest(range_header=range_header):

                response = self.client.get(
                    self.recording_url(),
                    HTTP_RANGE=range_header,
                )

                try:
                    self.assertEqual(
                        response.status_code,
                        416,
                    )

                    self.assertEqual(
                        response["Content-Range"],
                        "bytes */20",
                    )

                    self.assertEqual(
                        response["Content-Length"],
                        "0",
                    )

                    self.assertEqual(
                        response.content,
                        b"",
                    )

                finally:
                    close_test_response(response)

    def test_empty_recording_range_returns_416(self):
        self.client.force_login(self.owner)

        self.owner_file.write_bytes(b"")

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-4",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 416)

        self.assertEqual(
            response["Content-Range"],
            "bytes */0",
        )

    def test_unauthorized_range_request_blocked(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-4",
        )

        self.assertEqual(response.status_code, 404)

    # ======================================================
    # RESPONSE HEADER TESTS
    # ======================================================

    def test_full_recording_response_headers(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url()
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Content-Type"],
            "video/mp4",
        )

        self.assertEqual(
            response["Content-Length"],
            "20",
        )

        self.assertEqual(
            response["Accept-Ranges"],
            "bytes",
        )

        self.assertIn(
            "private",
            response["Cache-Control"],
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

    def test_partial_recording_private_cache_headers(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-4",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertIn(
            "private",
            response["Cache-Control"],
        )

        self.assertIn(
            "no-store",
            response["Cache-Control"],
        )

    def test_head_request_returns_metadata_without_body(self):
        self.client.force_login(self.owner)

        response = self.client.head(
            self.recording_url()
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Content-Length"],
            "20",
        )

        self.assertEqual(
            response["Content-Type"],
            "video/mp4",
        )

        self.assertEqual(response.content, b"")

    def test_unauthorized_head_request_blocked(self):
        self.client.force_login(self.other_user)

        response = self.client.head(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

    def test_unsupported_post_method_returns_405(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 405)

        self.assertEqual(
            response["Allow"],
            "GET, HEAD",
        )

    # ======================================================
    # FILE HANDLE CLEANUP TESTS
    # ======================================================

    def test_full_stream_file_handle_cleanup(self):
        from django.test import RequestFactory
        from preparation_ab.media_streaming import private_video_response

        request = RequestFactory().get(
            self.recording_url()
        )

        response = private_video_response(
            request,
            self.owner_file,
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 200)

        file_handle = response.file_to_stream

        self.assertIsNotNone(file_handle)
        self.assertFalse(file_handle.closed)

        close_test_response(response)

        self.assertTrue(file_handle.closed)

        self.owner_file.unlink()

        self.assertFalse(self.owner_file.exists())

    def test_interrupted_partial_stream_cleanup(self):
        self.client.force_login(self.owner)

        large_content = b"A" * (256 * 1024)

        self.owner_file.write_bytes(large_content)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-200000",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        stream = iter(response.streaming_content)

        first_chunk = next(stream)

        self.assertGreater(len(first_chunk), 0)

        self.assertLess(
            len(first_chunk),
            200001,
        )

        # Simulate a client disconnect before completion.
        close_test_response(response)

        # Release the partially consumed streaming iterator.
        del stream

        self.owner_file.unlink()

        self.assertFalse(self.owner_file.exists())

    def test_completed_partial_stream_cleanup(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=0-4",
        )

        self.addCleanup(close_test_response, response)

        self.assertEqual(response.status_code, 206)

        self.assertEqual(
            self.read_stream(response),
            b"01234",
        )

        self.owner_file.unlink()

        self.assertFalse(self.owner_file.exists())

    def test_invalid_range_file_handle_cleanup(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE="bytes=999-",
        )

        self.assertEqual(response.status_code, 416)

        close_test_response(response)

        self.owner_file.unlink()

        self.assertFalse(self.owner_file.exists())
