
"""Secure email verification views."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

from ..otp_service import (
    get_otp_session_key,
    issue_email_otp,
    consume_email_otp,
)


EMAIL_VERIFICATION_CHALLENGE_KEY = (
    'email_verification_challenge_id'
)


# ==========================================
# SEND EMAIL VERIFICATION OTP
# ==========================================

@login_required(login_url='login')
@require_POST
@csrf_protect
def send_email_verification_otp(request):
    """Send an OTP to the logged-in user's email."""

    session_key = get_otp_session_key(request)

    success, message, challenge_id = issue_email_otp(
        user_id=request.user.pk,
        purpose='email_verification',
        session_key=session_key
    )

    if not success:

        messages.error(request, message)

        return redirect('profile')

    # Store challenge ID in the browser session.

    request.session[
        EMAIL_VERIFICATION_CHALLENGE_KEY
    ] = challenge_id

    request.session.modified = True

    messages.success(request, message)

    return redirect('profile')


# ==========================================
# VERIFY EMAIL OTP
# ==========================================

@login_required(login_url='login')
@require_POST
@csrf_protect
def verify_email_verification_otp(request):
    """Verify OTP and mark the user's email as verified."""

    challenge_id = request.session.get(
        EMAIL_VERIFICATION_CHALLENGE_KEY
    )

    if not challenge_id:

        messages.error(
            request,
            'Please request an email verification OTP first.'
        )

        return redirect('profile')

    entered_otp = request.POST.get(
        'otp',
        ''
    ).strip()

    if not entered_otp:

        messages.error(
            request,
            'Please enter the verification OTP.'
        )

        return redirect('profile')

    session_key = get_otp_session_key(request)

    success, message = consume_email_otp(
        challenge_id=challenge_id,
        entered_otp=entered_otp,
        user_id=request.user.pk,
        purpose='email_verification',
        session_key=session_key
    )

    if not success:

        messages.error(request, message)

        return redirect('profile')

    # Remove the challenge after successful verification.

    request.session.pop(
        EMAIL_VERIFICATION_CHALLENGE_KEY,
        None
    )

    request.session.modified = True

    messages.success(
        request,
        'Your email address has been verified successfully!'
    )

    return redirect('profile')
