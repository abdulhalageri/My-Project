
"""Secure email-based password reset views."""

import secrets

from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from ..models import CustomUser, EmailOTP
from ..otp_service import (
    get_otp_session_key,
    issue_email_otp,
    consume_email_otp,
)


# ==========================================
# PASSWORD RESET CONFIGURATION
# ==========================================

RESET_REQUEST_KEY = 'password_reset_request'
RESET_AUTH_KEY = 'password_reset_authorization'

RESET_AUTH_VALIDITY_SECONDS = 300
RESET_REQUEST_VALIDITY_SECONDS = 120

RATE_LIMIT_WINDOW_SECONDS = 900

IP_REQUEST_LIMIT = 20
EMAIL_REQUEST_LIMIT = 8
SESSION_REQUEST_LIMIT = 10

IP_VERIFY_LIMIT = 60
SESSION_VERIFY_LIMIT = 20

GENERIC_OTP_MESSAGE = (
    'If an eligible account exists with this email, '
    'a password reset OTP has been sent.'
)

GENERIC_INVALID_OTP_MESSAGE = (
    'Invalid or expired OTP. Please try again '
    'or request a new OTP.'
)

FORGOT_TEMPLATE = (
    'preparation_ab/authentication/forgot_password.html'
)

VERIFY_TEMPLATE = (
    'preparation_ab/authentication/verify_password_reset_otp.html'
)

RESET_TEMPLATE = (
    'preparation_ab/authentication/reset_password.html'
)


# ==========================================
# RATE LIMITING
# ==========================================

def get_client_ip(request):
    # Do not trust arbitrary forwarded headers.
    return request.META.get('REMOTE_ADDR') or 'unknown'


def build_rate_limit_key(scope, identifier):

    digest = salted_hmac(
        'placementhub.password_reset.rate_limit',
        f'{scope}:{identifier}',
        algorithm='sha256',
    ).hexdigest()

    return f'placementhub:password_reset:{digest}'


def increment_rate_limit(scope, identifier, limit):

    key = build_rate_limit_key(
        scope,
        identifier
    )

    if cache.add(
        key,
        1,
        timeout=RATE_LIMIT_WINDOW_SECONDS
    ):
        return True

    try:

        count = cache.incr(key)

    except ValueError:

        if cache.add(
            key,
            1,
            timeout=RATE_LIMIT_WINDOW_SECONDS
        ):
            return True

        try:

            count = cache.incr(key)

        except ValueError:
            return False

    return count <= limit


def allow_otp_request(request, email, session_key):

    ip_allowed = increment_rate_limit(
        'request_ip',
        get_client_ip(request),
        IP_REQUEST_LIMIT,
    )

    email_allowed = increment_rate_limit(
        'request_email',
        email,
        EMAIL_REQUEST_LIMIT,
    )

    session_allowed = increment_rate_limit(
        'request_session',
        session_key,
        SESSION_REQUEST_LIMIT,
    )

    return (
        ip_allowed
        and email_allowed
        and session_allowed
    )


def allow_otp_verification(request, session_key):

    ip_allowed = increment_rate_limit(
        'verify_ip',
        get_client_ip(request),
        IP_VERIFY_LIMIT,
    )

    session_allowed = increment_rate_limit(
        'verify_session',
        session_key,
        SESSION_VERIFY_LIMIT,
    )

    return ip_allowed and session_allowed


# ==========================================
# PASSWORD RESET SESSION HELPERS
# ==========================================

def clear_password_reset_session(request):

    request.session.pop(
        RESET_REQUEST_KEY,
        None
    )

    request.session.pop(
        RESET_AUTH_KEY,
        None
    )

    request.session.modified = True


def password_fingerprint(user):

    return salted_hmac(
        'placementhub.password_reset',
        user.password,
        algorithm='sha256',
    ).hexdigest()


def account_fingerprint(user):

    # Include the database-managed security version.
    # This prevents old reset requests and authorizations
    # from becoming valid again after account state restoration.

    account_state = (
        f'{user.pk}:'
        f'{user.email.strip().lower()}:'
        f'{user.email_verified}:'
        f'{user.is_active}:'
        f'{user.is_staff}:'
        f'{user.is_superuser}:'
        f'{user.security_version}:'
        f'{user.password}'
    )

    return salted_hmac(
        'placementhub.password_reset.account',
        account_state,
        algorithm='sha256',
    ).hexdigest()

def get_eligible_user(email):

    users = CustomUser.objects.filter(
        email__iexact=email,
        email_verified=True,
    )

    if users.count() != 1:
        return None

    user = users.filter(
        is_active=True,
        is_staff=False,
        is_superuser=False,
    ).first()

    if not user or not user.has_usable_password():
        return None

    return user


def is_session_data_valid(
    request,
    data,
    validity_seconds
):

    if not isinstance(data, dict):
        return False

    if not request.session.session_key:
        return False

    if data.get('session_key') != request.session.session_key:
        return False

    created_at = data.get('created_at', 0)

    if not isinstance(created_at, (int, float)):
        return False

    elapsed = (
        timezone.now().timestamp()
        - created_at
    )

    return 0 <= elapsed < validity_seconds


def get_reset_request(request):

    pending = request.session.get(
        RESET_REQUEST_KEY
    )

    if not is_session_data_valid(
        request,
        pending,
        RESET_REQUEST_VALIDITY_SECONDS,
    ):

        request.session.pop(
            RESET_REQUEST_KEY,
            None
        )

        return None

    return pending


def get_reset_authorization(request):

    authorization = request.session.get(
        RESET_AUTH_KEY
    )

    if not is_session_data_valid(
        request,
        authorization,
        RESET_AUTH_VALIDITY_SECONDS,
    ):

        request.session.pop(
            RESET_AUTH_KEY,
            None
        )

        return None

    return authorization


def create_pending_request(email, session_key):

    return {
        'email': email,
        'user_id': None,
        'challenge_id': secrets.token_hex(32),
        'password_fingerprint': '',
        'account_fingerprint': '',
        'session_key': session_key,
        'created_at': timezone.now().timestamp(),
    }


# ==========================================
# STEP 1: REQUEST PASSWORD RESET OTP
# ==========================================

@never_cache
@require_http_methods(['GET', 'POST'])
@csrf_protect
def forgot_password_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':

        email = request.POST.get(
            'email', ''
        ).strip().lower()

        try:

            if len(email) > 254:
                raise ValidationError(
                    'Invalid email address.'
                )

            validate_email(email)

        except ValidationError:

            messages.error(
                request,
                'Please enter a valid email address.'
            )

            return render(
                request,
                FORGOT_TEMPLATE,
                {'email': email}
            )

        session_key = get_otp_session_key(request)

        # Preserve an existing pending request for
        # the same email during resend cooldown.

        previous_pending = get_reset_request(request)

        if (
            previous_pending
            and previous_pending.get('email') != email
        ):
            previous_pending = None

        # A new OTP request cancels any previous
        # password reset authorization.

        request.session.pop(
            RESET_AUTH_KEY,
            None
        )

        pending = (
            previous_pending
            or create_pending_request(
                email,
                session_key
            )
        )

        if allow_otp_request(
            request,
            email,
            session_key,
        ):

            user = get_eligible_user(email)

            if user:

                fingerprint = password_fingerprint(user)

                state_fingerprint = account_fingerprint(user)

                # SECURITY:
                # Pass the requested email to the OTP service.
                # The service checks it against the current
                # user email while holding the database lock.

                success, message, challenge_id = issue_email_otp(
                    user_id=user.pk,
                    purpose='password_reset',
                    session_key=session_key,
                    expected_email=email,
                )

                if success and challenge_id:

                    pending = {
                        'email': email,
                        'user_id': user.pk,
                        'challenge_id': challenge_id,
                        'password_fingerprint': fingerprint,
                        'account_fingerprint': state_fingerprint,
                        'session_key': session_key,
                        'created_at': timezone.now().timestamp(),
                    }

        request.session[RESET_REQUEST_KEY] = pending
        request.session.modified = True

        # Do not reveal whether the email exists,
        # is verified, or is eligible for recovery.

        messages.info(
            request,
            GENERIC_OTP_MESSAGE
        )

        return redirect(
            'verify_password_reset_otp'
        )

    return render(
        request,
        FORGOT_TEMPLATE
    )


# ==========================================
# STEP 2: VERIFY PASSWORD RESET OTP
# ==========================================

@never_cache
@require_http_methods(['GET', 'POST'])
@csrf_protect
def verify_password_reset_otp_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    pending = get_reset_request(request)

    if not pending:

        messages.error(
            request,
            'Password reset request expired. '
            'Please request a new OTP.'
        )

        return redirect('forgot_password')

    if request.method == 'POST':

        entered_otp = request.POST.get(
            'otp', ''
        ).strip()

        if not allow_otp_verification(
            request,
            pending['session_key'],
        ):

            messages.error(
                request,
                GENERIC_INVALID_OTP_MESSAGE
            )

            return render(
                request,
                VERIFY_TEMPLATE,
                {'email': pending['email']}
            )

        authorization = None

        if pending.get('user_id'):

            with transaction.atomic():

                user = (
                    CustomUser.objects
                    .select_for_update()
                    .filter(
                        pk=pending['user_id'],
                        email__iexact=pending['email'],
                        email_verified=True,
                        is_active=True,
                        is_staff=False,
                        is_superuser=False,
                    )
                    .first()
                )

                if (
                    user
                    and user.has_usable_password()
                    and is_session_data_valid(
                        request,
                        pending,
                        RESET_REQUEST_VALIDITY_SECONDS,
                    )
                    and constant_time_compare(
                        password_fingerprint(user),
                        pending.get(
                            'password_fingerprint',
                            ''
                        ),
                    )
                    and constant_time_compare(
                        account_fingerprint(user),
                        pending.get(
                            'account_fingerprint',
                            ''
                        ),
                    )
                ):

                    success, message = consume_email_otp(
                        challenge_id=pending['challenge_id'],
                        entered_otp=entered_otp,
                        user_id=user.pk,
                        purpose='password_reset',
                        session_key=pending['session_key'],
                    )

                    if success:

                        authorization = {
                            'user_id': user.pk,
                            'email': user.email.strip().lower(),
                            'password_fingerprint': password_fingerprint(user),
                            'account_fingerprint': account_fingerprint(user),
                            'created_at': timezone.now().timestamp(),
                        }

        if authorization:

            clear_password_reset_session(request)

            # Rotate session after successful OTP verification.

            request.session.cycle_key()

            authorization['session_key'] = (
                get_otp_session_key(request)
            )

            request.session[RESET_AUTH_KEY] = authorization
            request.session.modified = True

            messages.success(
                request,
                'OTP verified successfully. '
                'Set your new password.'
            )

            return redirect('reset_password')

        messages.error(
            request,
            GENERIC_INVALID_OTP_MESSAGE
        )

    return render(
        request,
        VERIFY_TEMPLATE,
        {'email': pending['email']}
    )


# ==========================================
# STEP 3: SET NEW PASSWORD
# ==========================================

@never_cache
@require_http_methods(['GET', 'POST'])
@csrf_protect
def reset_password_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    authorization = get_reset_authorization(request)

    if not authorization:

        messages.error(
            request,
            'Password reset authorization expired. '
            'Please verify your email again.'
        )

        return redirect('forgot_password')

    if request.method == 'POST':

        password1 = request.POST.get(
            'password1', ''
        )

        password2 = request.POST.get(
            'password2', ''
        )

        if not password1 or not password2:

            messages.error(
                request,
                'Please enter and confirm your new password.'
            )

            return render(
                request,
                RESET_TEMPLATE
            )

        if password1 != password2:

            messages.error(
                request,
                'Passwords do not match.'
            )

            return render(
                request,
                RESET_TEMPLATE
            )

        if len(password1) > 128:

            messages.error(
                request,
                'Password must not exceed 128 characters.'
            )

            return render(
                request,
                RESET_TEMPLATE
            )

        with transaction.atomic():

            user = (
                CustomUser.objects
                .select_for_update()
                .filter(
                    pk=authorization['user_id'],
                    email__iexact=authorization['email'],
                    email_verified=True,
                    is_active=True,
                    is_staff=False,
                    is_superuser=False,
                )
                .first()
            )

            if (
                not user
                or not user.has_usable_password()
                or not is_session_data_valid(
                    request,
                    authorization,
                    RESET_AUTH_VALIDITY_SECONDS,
                )
                or not constant_time_compare(
                    password_fingerprint(user),
                    authorization.get(
                        'password_fingerprint',
                        ''
                    ),
                )
                or not constant_time_compare(
                    account_fingerprint(user),
                    authorization.get(
                        'account_fingerprint',
                        ''
                    ),
                )
                or CustomUser.objects.filter(
                    email__iexact=authorization['email'],
                    email_verified=True,
                ).exclude(
                    pk=authorization['user_id']
                ).exists()
            ):

                clear_password_reset_session(request)

                messages.error(
                    request,
                    'Password reset request is no longer valid.'
                )

                return redirect('forgot_password')

            try:

                validate_password(
                    password1,
                    user=user
                )

            except ValidationError as exc:

                for error in exc.messages:

                    messages.error(
                        request,
                        error
                    )

                return render(
                    request,
                    RESET_TEMPLATE
                )

            # Check the existing password without
            # triggering an automatic hash upgrade.

            if check_password(
                password1,
                user.password,
            ):

                messages.error(
                    request,
                    'New password must be different '
                    'from your current password.'
                )

                return render(
                    request,
                    RESET_TEMPLATE
                )

            # Recheck expiry immediately before saving.

            if not is_session_data_valid(
                request,
                authorization,
                RESET_AUTH_VALIDITY_SECONDS,
            ):

                clear_password_reset_session(request)

                messages.error(
                    request,
                    'Password reset authorization expired.'
                )

                return redirect('forgot_password')

            user.set_password(password1)

            user.save(
                update_fields=['password']
            )

            # Invalidate remaining password reset OTPs.

            EmailOTP.objects.filter(
                user=user,
                purpose='password_reset',
                is_used=False,
            ).update(
                is_used=True
            )

        # Remove the used authorization and rotate
        # the browser session.

        clear_password_reset_session(request)

        request.session.cycle_key()

        messages.success(
            request,
            'Password reset successfully. '
            'Please log in with your new password.'
        )

        return redirect('login')

    return render(
        request,
        RESET_TEMPLATE
    )
