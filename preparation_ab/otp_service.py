import secrets
import re
import logging

from datetime import timedelta
from math import ceil

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare

from .models import CustomUser, PhoneOTP, EmailOTP


logger = logging.getLogger(__name__)


# ==========================================
# OTP CONFIGURATION
# ==========================================

OTP_LENGTH = 6
OTP_VALIDITY_SECONDS = 120
OTP_RESEND_SECONDS = 60
OTP_MAX_ATTEMPTS = 5
OTP_MAX_RESENDS = 3
OTP_RESEND_WINDOW_SECONDS = 900

PENDING_REGISTRATION_SECONDS = 900


# ==========================================
# OTP GENERATION AND SECURITY
# ==========================================

def generate_otp():
    return f"{secrets.randbelow(10 ** OTP_LENGTH):06d}"


def generate_challenge_id():
    return secrets.token_hex(32)


def hash_otp(otp, challenge_id):
    return salted_hmac(
        "placementhub.otp",
        f"{challenge_id}:{otp}",
        algorithm="sha256",
    ).hexdigest()


def verify_otp(entered_otp, stored_hash, challenge_id):
    if not re.fullmatch(r"[0-9]{6}", str(entered_otp)):
        return False

    return constant_time_compare(
        hash_otp(entered_otp, challenge_id),
        stored_hash,
    )


# ==========================================
# OTP EXPIRY AND ATTEMPT LIMITS
# ==========================================

def get_otp_expiry():
    return timezone.now() + timedelta(
        seconds=OTP_VALIDITY_SECONDS
    )


def is_otp_expired(otp_record):
    return timezone.now() >= otp_record.expires_at


def is_attempt_limit_reached(otp_record):
    return otp_record.attempts >= OTP_MAX_ATTEMPTS


# ==========================================
# OTP RESEND CONTROL
# ==========================================

def get_resend_wait_seconds(otp_record):
    elapsed = (
        timezone.now() - otp_record.last_sent_at
    ).total_seconds()

    return max(
        0,
        ceil(OTP_RESEND_SECONDS - elapsed)
    )


def is_resend_limit_reached(phone, purpose):
    window_start = timezone.now() - timedelta(
        seconds=OTP_RESEND_WINDOW_SECONDS
    )

    total_requests = PhoneOTP.objects.filter(
        phone=phone,
        purpose=purpose,
        created_at__gte=window_start
    ).count()

    return total_requests >= (1 + OTP_MAX_RESENDS)


def is_email_resend_limit_reached(email, purpose):
    window_start = timezone.now() - timedelta(
        seconds=OTP_RESEND_WINDOW_SECONDS
    )

    total_requests = EmailOTP.objects.filter(
        email__iexact=email,
        purpose=purpose,
        created_at__gte=window_start
    ).count()

    return total_requests >= (1 + OTP_MAX_RESENDS)


# ==========================================
# COMMON OTP VALIDATION
# ==========================================

def check_otp(otp_record, entered_otp):
    if otp_record.is_used:
        return False, "This OTP has already been used."

    if is_otp_expired(otp_record):
        return False, "OTP has expired. Please request a new OTP."

    if is_attempt_limit_reached(otp_record):
        return False, "Maximum attempts reached. Request a new OTP."

    if not verify_otp(
        entered_otp,
        otp_record.otp_hash,
        otp_record.challenge_id
    ):
        return False, "Invalid OTP. Please try again."

    return True, "OTP verified successfully."


def validate_and_consume_record(otp_record, entered_otp):
    # Must be called inside a transaction
    # after locking the OTP record.

    if otp_record.is_used:
        return False, "This OTP has already been used."

    if is_otp_expired(otp_record):
        return False, "OTP has expired. Please request a new OTP."

    if is_attempt_limit_reached(otp_record):
        return False, "Maximum attempts reached. Request a new OTP."

    valid, message = check_otp(
        otp_record,
        entered_otp
    )

    if not valid:
        otp_record.attempts += 1

        otp_record.save(
            update_fields=['attempts']
        )

        return False, message

    otp_record.is_used = True

    otp_record.save(
        update_fields=['is_used']
    )

    return True, "OTP verified successfully."


# ==========================================
# SECURE MOBILE OTP VERIFICATION
# ==========================================

def consume_otp(
    challenge_id,
    entered_otp,
    user_id,
    purpose,
    session_key
):
    if not session_key:
        return False, "Invalid OTP session."

    with transaction.atomic():

        otp_record = (
            PhoneOTP.objects
            .select_for_update()
            .filter(
                challenge_id=challenge_id,
                user_id=user_id,
                purpose=purpose,
                session_key=session_key
            )
            .exclude(session_key='')
            .first()
        )

        if not otp_record:
            return False, "Invalid OTP request."

        return validate_and_consume_record(
            otp_record,
            entered_otp
        )


# ==========================================
# BROWSER SESSION SECURITY
# ==========================================

def get_otp_session_key(request):
    if not request.session.session_key:
        request.session.create()

    return request.session.session_key


# ==========================================
# PENDING REGISTRATION
# ==========================================

def store_pending_registration(request, form):
    user = form.save(commit=False)

    request.session['pending_registration'] = {
        'first_name': user.first_name,
        'last_name': user.last_name,
        'username': user.username,
        'email': user.email,
        'phone': user.phone,
        'department': user.department,
        'year_of_passing': user.year_of_passing,
        'password_hash': user.password,
        'created_at': timezone.now().timestamp(),
    }

    request.session.modified = True


def get_pending_registration(request):
    pending = request.session.get(
        'pending_registration'
    )

    if not pending:
        return None

    created_at = pending.get('created_at', 0)

    elapsed = (
        timezone.now().timestamp() - created_at
    )

    if elapsed >= PENDING_REGISTRATION_SECONDS:
        clear_pending_registration(request)
        return None

    return pending


def clear_pending_registration(request):
    request.session.pop(
        'pending_registration',
        None
    )

    request.session.modified = True


# ==========================================
# INDIAN MOBILE NUMBER FORMAT
# ==========================================

def format_indian_mobile(phone):
    phone = str(phone).strip()

    if not re.fullmatch(r"[6-9][0-9]{9}", phone):
        raise ValueError(
            "Invalid Indian mobile number."
        )

    return f"+91{phone}"


# ==========================================
# EMAIL OTP DELIVERY
# ==========================================

def send_email_otp(email, otp, purpose='password_reset'):

    if purpose == 'email_verification':

        subject = "PlacementHub - Email Verification OTP"

        intro = (
            "Please verify your email address "
            "to secure your PlacementHub account."
        )

    elif purpose == 'password_reset':

        subject = "PlacementHub - Password Reset OTP"

        intro = (
            "We received a request to reset your "
            "PlacementHub account password."
        )

    else:
        raise ValueError("Invalid email OTP purpose.")

    message = (
        "Hello,\n\n"
        f"{intro}\n\n"
        f"Your verification code is: {otp}\n\n"
        "This OTP is valid for 2 minutes.\n\n"
        "Do not share this code with anyone.\n\n"
        "If you did not request this OTP, "
        "please ignore this email.\n\n"
        "Regards,\n"
        "PlacementHub Team"
    )

    sent_count = send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )

    return sent_count == 1


# ==========================================
# CREATE AND SEND EMAIL OTP
# ==========================================

def issue_email_otp(
    user_id,
    purpose,
    session_key,
    expected_email=None
):

    if not session_key:
        return False, "Invalid OTP session.", None

    if purpose not in (
        'email_verification',
        'password_reset'
    ):
        return False, "Invalid OTP purpose.", None

    # Normalize the expected email before
    # comparing it with the locked user record.

    if expected_email is not None:

        if not isinstance(expected_email, str):
            return False, "Unable to process request.", None

        expected_email = expected_email.strip().lower()

        if not expected_email:
            return False, "Unable to process request.", None

    with transaction.atomic():

        user = (
            CustomUser.objects
            .select_for_update()
            .filter(
                pk=user_id,
                is_active=True
            )
            .first()
        )

        if not user or not user.email:
            return False, "Unable to process request.", None

        email = user.email.strip().lower()

        if not email:
            return False, "Unable to process request.", None

        # SECURITY:
        # Verify the requested email against the
        # current email while holding the user lock.
        #
        # This prevents issuing an OTP for a different
        # email if the account email changed after
        # the initial eligibility lookup.

        if expected_email is not None:

            if not constant_time_compare(
                email,
                expected_email
            ):
                return False, "Unable to process request.", None

        if purpose == 'password_reset':

            if not user.email_verified:
                return False, "Unable to process request.", None

            if user.is_staff or user.is_superuser:
                return False, "Unable to process request.", None

            if not user.has_usable_password():
                return False, "Unable to process request.", None

            if CustomUser.objects.filter(
                email__iexact=email,
                email_verified=True
            ).exclude(pk=user.pk).exists():
                return False, "Unable to process request.", None

        if purpose == 'email_verification':

            if user.email_verified:
                return False, "Email is already verified.", None

        latest_otp = EmailOTP.objects.filter(
            email__iexact=email,
            purpose=purpose
        ).order_by('-created_at').first()

        if latest_otp:

            wait_seconds = get_resend_wait_seconds(
                latest_otp
            )

            if wait_seconds > 0:
                return (
                    False,
                    f"Please wait {wait_seconds} seconds.",
                    None
                )

        if is_email_resend_limit_reached(email, purpose):
            return (
                False,
                "OTP request limit reached. Please try again later.",
                None
            )

        otp = generate_otp()

        challenge_id = generate_challenge_id()

        # Invalidate previous unused OTPs.

        EmailOTP.objects.filter(
            user=user,
            purpose=purpose,
            is_used=False
        ).update(is_used=True)

        otp_record = EmailOTP.objects.create(
            challenge_id=challenge_id,
            user=user,
            email=email,
            purpose=purpose,
            session_key=session_key,
            otp_hash=hash_otp(otp, challenge_id),
            expires_at=get_otp_expiry()
        )

    # Send email after the database transaction.

    try:
        delivered = send_email_otp(
            email,
            otp,
            purpose
        )

    except Exception as exc:
        logger.warning(
            "Email OTP delivery failed: %s",
            type(exc).__name__
        )

        delivered = False

    if not delivered:

        EmailOTP.objects.filter(
            pk=otp_record.pk
        ).update(is_used=True)

        return (
            False,
            "Unable to send OTP. Please try again later.",
            None
        )

    return (
        True,
        "OTP sent successfully.",
        challenge_id
    )


# ==========================================
# SECURE EMAIL OTP VERIFICATION
# ==========================================

def consume_email_otp(
    challenge_id,
    entered_otp,
    user_id,
    purpose,
    session_key
):

    if not session_key:
        return False, "Invalid OTP session."

    if purpose not in (
        'email_verification',
        'password_reset'
    ):
        return False, "Invalid OTP purpose."

    with transaction.atomic():

        user = (
            CustomUser.objects
            .select_for_update()
            .filter(
                pk=user_id,
                is_active=True
            )
            .first()
        )

        if not user or not user.email:
            return False, "Invalid OTP request."

        if purpose == 'password_reset':

            if not user.email_verified:
                return False, "Invalid OTP request."

            if user.is_staff or user.is_superuser:
                return False, "Invalid OTP request."

            if not user.has_usable_password():
                return False, "Invalid OTP request."

            if CustomUser.objects.filter(
                email__iexact=user.email,
                email_verified=True
            ).exclude(pk=user.pk).exists():
                return False, "Invalid OTP request."

        if purpose == 'email_verification':

            if user.email_verified:
                return False, "Email is already verified."

        otp_record = (
            EmailOTP.objects
            .select_for_update()
            .filter(
                challenge_id=challenge_id,
                user_id=user_id,
                purpose=purpose,
                session_key=session_key,
                email__iexact=user.email
            )
            .exclude(session_key='')
            .first()
        )

        if not otp_record:
            return False, "Invalid OTP request."

        success, message = validate_and_consume_record(
            otp_record,
            entered_otp
        )

        if not success:
            return False, message

        # Verify email only for email verification OTP.
        # OTP consumption and email verification must
        # succeed within the same transaction.

        if purpose == 'email_verification':

            try:
                with transaction.atomic():

                    user.email_verified = True

                    user.save(
                        update_fields=['email_verified']
                    )

            except IntegrityError:

                # Roll back OTP consumption if email
                # verification violates a DB constraint.

                transaction.set_rollback(True)

                return False, "Unable to verify this email address."

        return True, message