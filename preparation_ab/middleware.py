
"""
Server-side email verification enforcement.
"""

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin


class EmailVerificationMiddleware(MiddlewareMixin):

    ALLOWED_URL_NAMES = frozenset({
        'home',
        'login',
        'register',
        'logout',
        'profile',
        'profile_edit',
        'send_email_verification_otp',
        'verify_email_verification_otp',
        'forgot_password',
        'verify_password_reset_otp',
        'reset_password',
    })

    API_URL_NAMES = frozenset({
        'process_mock_interview',
        'upload_interview_video',
        'proctor_frame',
        'tts_api',
        'submit_coding_test',
        'generate_coding_problem',
    })

    def process_view(
        self,
        request,
        view_func,
        view_args,
        view_kwargs
    ):
        user = request.user

        # Anonymous users remain subject to existing
        # authentication checks.
        if not user.is_authenticated:
            return None

        # Verified users retain normal access.
        if user.email_verified:
            return None

        resolver_match = request.resolver_match

        url_name = (
            resolver_match.url_name
            if resolver_match else None
        )

        namespaces = (
            resolver_match.namespaces
            if resolver_match else []
        )

        # Preserve authorized Django admin access.
        # Django admin still enforces its own permissions.
        if 'admin' in namespaces:
            if user.is_staff and user.is_active:
                return None

        # Allow account management and verification.
        if url_name in self.ALLOWED_URL_NAMES:
            return None

        # Return a proper forbidden response for APIs
        # and non-safe HTTP requests.
        if (
            url_name in self.API_URL_NAMES
            or request.method not in ('GET', 'HEAD')
            or request.headers.get(
                'X-Requested-With'
            ) == 'XMLHttpRequest'
            or 'application/json' in request.headers.get(
                'Accept', ''
            )
        ):
            return JsonResponse(
                {
                    'success': False,
                    'error': 'Email verification required.',
                    'code': 'email_verification_required',
                },
                status=403,
            )

        # Redirect unverified users to their profile.
        messages.warning(
            request,
            'Please verify your email address '
            'before accessing PlacementHub features.'
        )

        return redirect('profile')
