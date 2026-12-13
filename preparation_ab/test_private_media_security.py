
"""
Automated HTTP security tests for private media files.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse



from unittest.mock import patch
from django.db.backends.base.base import BaseDatabaseWrapper


def close_test_response(response):
    with patch.object(
        BaseDatabaseWrapper,
        "close_if_unusable_or_obsolete",
    ):
        response.close()


User = get_user_model()


class PrivateMediaSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            username='mediaowner',
            email='mediaowner@example.com',
            password='StrongTest@123',
            email_verified=True,
            profile_picture='profile_pics/owner.png',
        )

        cls.other_user = User.objects.create_user(
            username='otherstudent',
            email='otherstudent@example.com',
            password='StrongTest@123',
            email_verified=True,
            profile_picture='profile_pics/other.png',
        )

        cls.unverified_user = User.objects.create_user(
            username='unverifiedmedia',
            email='unverifiedmedia@example.com',
            password='StrongTest@123',
            email_verified=False,
            profile_picture='profile_pics/unverified.png',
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

        self.picture_dir = (
            self.media_root / 'profile_pics'
        )

        self.recording_dir = (
            self.media_root / 'interview_recordings'
        )

        self.picture_dir.mkdir()
        self.recording_dir.mkdir()

        self.picture_content = b'Test profile picture content'
        self.recording_content = b'0123456789ABCDEFGHIJ'

        (self.picture_dir / 'owner.png').write_bytes(
            self.picture_content
        )

        (self.picture_dir / 'other.png').write_bytes(
            b'Other student picture'
        )

        (self.picture_dir / 'unverified.png').write_bytes(
            b'Unverified student picture'
        )

        (self.recording_dir / 'owner.mp4').write_bytes(
            self.recording_content
        )

    def picture_url(self, filename='owner.png'):
        return reverse(
            'profile_picture',
            args=[filename],
        )

    def recording_url(self, filename='owner.mp4'):
        return reverse(
            'serve_interview_recording',
            args=[filename],
        )

    # ==========================================
    # PROFILE PICTURE SECURITY
    # ==========================================

    def test_anonymous_picture_access_blocked(self):
        response = self.client.get(
            self.picture_url()
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            response.url.startswith(reverse('login'))
        )

    def test_verified_owner_picture_access_allowed(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.picture_url()
        )

        try:
            self.assertEqual(response.status_code, 200)

            self.assertEqual(
                b''.join(response.streaming_content),
                self.picture_content,
            )
        finally:
            close_test_response(response)

    def test_other_student_picture_access_denied(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            self.picture_url()
        )

        self.assertEqual(response.status_code, 404)

    def test_unverified_owner_picture_access_blocked(self):
        self.client.force_login(self.unverified_user)

        response = self.client.get(
            self.picture_url('unverified.png')
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

    def test_missing_picture_returns_404(self):
        self.client.force_login(self.owner)

        (self.picture_dir / 'owner.png').unlink()

        response = self.client.get(
            self.picture_url()
        )

        self.assertEqual(response.status_code, 404)

    def test_unknown_picture_returns_404(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            self.picture_url('unknown.png')
        )

        self.assertEqual(response.status_code, 404)

    def test_picture_path_traversal_blocked(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            '/media/profile_pics/../owner.png'
        )

        self.assertEqual(response.status_code, 404)

    # ==========================================
    # INTERVIEW RECORDING SECURITY
    # ==========================================

    def test_anonymous_recording_access_blocked(self):
        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 302)

        self.assertTrue(
            response.url.startswith(reverse('login'))
        )

    def test_unverified_recording_access_blocked(self):
        self.client.force_login(self.unverified_user)

        response = self.client.get(
            self.recording_url()
        )

        self.assertRedirects(
            response,
            reverse('profile'),
            fetch_redirect_response=False,
        )

    def test_recording_without_ownership_returns_404(self):
        self.client.force_login(self.other_user)

        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

    @patch(
        'preparation_ab.views.mock_interviews.MockInterviewSession.objects.filter'
    )
    def test_authorized_recording_streaming(self, mock_lookup):
        mock_lookup.return_value.values_list.return_value = [self.owner.pk]
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url()
        )

        try:
            self.assertEqual(response.status_code, 200)

            self.assertEqual(
                response['Content-Type'],
                'video/mp4',
            )

            self.assertEqual(
                b''.join(response.streaming_content),
                self.recording_content,
            )

            mock_lookup.assert_called_once()

            self.assertEqual(
                mock_lookup.call_args.kwargs['recording'],
                'interview_recordings/owner.mp4',
            )
        finally:
            close_test_response(response)

    @patch(
        'preparation_ab.views.mock_interviews.MockInterviewSession.objects.filter'
    )
    def test_recording_range_request(self, mock_lookup):
        mock_lookup.return_value.values_list.return_value = [self.owner.pk]
        self.client.force_login(self.owner)

        response = self.client.get(
            self.recording_url(),
            HTTP_RANGE='bytes=0-4',
        )

        try:
            self.assertEqual(response.status_code, 206)

            self.assertEqual(
                b''.join(response.streaming_content),
                b'01234',
            )

            self.assertEqual(
                response['Content-Range'],
                'bytes 0-4/20',
            )

            mock_lookup.assert_called_once()
        finally:
            close_test_response(response)

    @patch(
        'preparation_ab.views.mock_interviews.MockInterviewSession.objects.filter'
    )
    def test_missing_recording_returns_404(self, mock_lookup):
        mock_lookup.return_value.values_list.return_value = [self.owner.pk]
        self.client.force_login(self.owner)

        (self.recording_dir / 'owner.mp4').unlink()

        response = self.client.get(
            self.recording_url()
        )

        self.assertEqual(response.status_code, 404)

        mock_lookup.assert_called_once()

    @patch(
        'preparation_ab.views.mock_interviews.MockInterviewSession.objects.filter'
    )
    def test_duplicate_recording_ownership_blocked(self, mock_lookup):
        mock_lookup.return_value.values_list.return_value = [
            self.owner.pk,
            self.other_user.pk,
        ]

        for user in (self.owner, self.other_user):
            self.client.force_login(user)
            response = self.client.get(self.recording_url())
            self.assertEqual(response.status_code, 404)

    def test_recording_path_traversal_blocked(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            '/media/interview_recordings/../owner.mp4'
        )

        self.assertEqual(response.status_code, 404)

    # ==========================================
    # UNRESTRICTED MEDIA ACCESS
    # ==========================================

    def test_arbitrary_media_file_not_publicly_served(self):
        self.client.force_login(self.owner)

        (self.media_root / 'private.txt').write_bytes(
            b'Confidential test content'
        )

        response = self.client.get(
            '/media/private.txt'
        )

        self.assertEqual(response.status_code, 404)
