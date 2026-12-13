import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.utils.crypto import salted_hmac, constant_time_compare

OTP_EXPIRY_SECONDS = 120
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60


def generate_otp():
    return f"{secrets.randbelow(1000000):06d}"


def generate_challenge_id():
    return secrets.token_hex(32)


def hash_otp(otp, challenge_id):
    return salted_hmac(
        "placementhub.email.otp",
        f"{challenge_id}:{otp}",
        algorithm="sha256",
    ).hexdigest()


def verify_otp(otp, challenge_id, stored_hash):
    if len(otp) != 6 or not otp.isascii() or not otp.isdigit():
        return False

    return constant_time_compare(
        hash_otp(otp, challenge_id),
        stored_hash,
    )


def send_email_otp(email, otp, purpose):
    if purpose not in ("registration", "password_reset"):
        raise ValueError("Invalid OTP purpose")

    if settings.EMAIL_BACKEND != "preparation_ab.brevo_email_backend.BrevoEmailBackend":
        raise RuntimeError("Email delivery is not configured")

    action = (
        "Account Registration"
        if purpose == "registration"
        else "Password Reset"
    )

    return send_mail(
        f"PlacementHub - {action} OTP",
        (
            f"Your verification code is: {otp}\n\n"
            "This code is valid for 2 minutes.\n"
            "Do not share this code with anyone.\n\n"
            "If you did not request this code, ignore this email.\n\n"
            "Team PlacementHub"
        ),
        settings.DEFAULT_FROM_EMAIL,
        [email],
        fail_silently=False,
    ) == 1


from datetime import timedelta
from django.db import connection, transaction
from django.utils import timezone
from .models import AuthEmailChallenge


@transaction.atomic
def issue_challenge(request, email, purpose, payload):
    email = email.strip().lower()

    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                [f"placementhub:otp:{purpose}:{email}"],
            )

    if not request.session.session_key:
        request.session.create()

    session_key = request.session.session_key
    now = timezone.now()

    recent = AuthEmailChallenge.objects.filter(
        email=email,
        purpose=purpose,
        created_at__gte=now - timedelta(minutes=15),
    )

    if recent.count() >= 3:
        return None, "Too many OTP requests. Try again later."

    if recent.filter(
        created_at__gte=now - timedelta(seconds=OTP_RESEND_SECONDS)
    ).exists():
        return None, "Please wait 60 seconds before requesting another OTP."

    otp = generate_otp()
    challenge_id = generate_challenge_id()

    challenge = AuthEmailChallenge.objects.create(
        challenge_id=challenge_id,
        email=email,
        purpose=purpose,
        session_key=session_key,
        otp_hash=hash_otp(otp, challenge_id),
        payload=payload,
        expires_at=now + timedelta(seconds=OTP_EXPIRY_SECONDS),
    )

    try:
        sent = send_email_otp(email, otp, purpose)
    except Exception:
        sent = False

    if not sent:
        challenge.is_used = True
        challenge.payload = {}
        challenge.save(update_fields=["is_used", "payload"])
        return None, "Unable to send OTP. Please try again later."

    AuthEmailChallenge.objects.filter(
        email=email,
        purpose=purpose,
        session_key=session_key,
        is_used=False,
    ).exclude(pk=challenge.pk).update(
        is_used=True,
        payload={},
    )

    return challenge_id, "OTP sent successfully."


@transaction.atomic
def consume_challenge(request, challenge_id, entered_otp, purpose):
    challenge = AuthEmailChallenge.objects.select_for_update().filter(
        challenge_id=challenge_id,
        purpose=purpose,
        session_key=request.session.session_key,
        is_used=False,
    ).first()

    if not challenge:
        return None, "Invalid or expired OTP."

    if (
        challenge.expires_at <= timezone.now()
        or challenge.attempts >= OTP_MAX_ATTEMPTS
    ):
        challenge.is_used = True
        challenge.payload = {}
        challenge.save(update_fields=["is_used", "payload"])
        return None, "OTP expired. Request a new OTP."

    if not verify_otp(
        entered_otp,
        challenge.challenge_id,
        challenge.otp_hash,
    ):
        challenge.attempts += 1

        if challenge.attempts >= OTP_MAX_ATTEMPTS:
            challenge.is_used = True
            challenge.payload = {}

        challenge.save(
            update_fields=["attempts", "is_used", "payload"]
        )
        return None, "Incorrect OTP."

    payload = challenge.payload.copy()

    challenge.is_used = True
    challenge.payload = {}
    challenge.save(update_fields=["is_used", "payload"])

    return payload, "OTP verified successfully."
