import hashlib

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.shortcuts import render, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from ..email_otp_service import issue_challenge


def account_fingerprint(user):
    value = f"{user.pk}:{user.email}:{user.password}:{user.is_active}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@never_cache
@require_http_methods(["GET", "POST"])
def forgot_password_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Please enter a valid email address.")
            return render(
                request,
                "preparation_ab/authentication/forgot_password.html",
                {"email": email},
            )

        request.session.pop("password_reset_verified", None)
        request.session.pop("password_reset_display_deadline", None)
        request.session.pop("password_reset_challenge", None)
        request.session.cycle_key()

        User = get_user_model()

        users = list(
            User.objects.filter(email__iexact=email)[:2]
        )

        if len(users) == 1:
            user = users[0]

            if (
                user.is_active
                and user.has_usable_password()
                and not user.is_staff
                and not user.is_superuser
            ):
                payload = {
                    "user_id": user.pk,
                    "fingerprint": account_fingerprint(user),
                }

                challenge_id, message = issue_challenge(
                    request,
                    user.email,
                    "password_reset",
                    payload,
                )

                if challenge_id:
                    request.session["password_reset_challenge"] = challenge_id

        request.session["password_reset_email"] = email

        messages.info(
            request,
            "If this email is registered, a verification code will be sent."
        )

        return redirect("verify_password_reset_otp")

    return render(
        request,
        "preparation_ab/authentication/forgot_password.html",
    )

@never_cache
@require_http_methods(["GET", "POST"])
def verify_password_reset_otp_view(request):
    from datetime import timedelta
    from django.utils import timezone
    from ..models import AuthEmailChallenge
    from ..email_otp_service import consume_challenge

    if request.user.is_authenticated:
        return redirect("dashboard")

    email = request.session.get("password_reset_email")
    challenge_id = request.session.get("password_reset_challenge")

    if not email:
        return redirect("forgot_password")

    challenge = AuthEmailChallenge.objects.filter(
        challenge_id=challenge_id,
        session_key=request.session.session_key,
        purpose="password_reset",
        is_used=False,
    ).first()

    if request.method == "POST":

        if request.POST.get("action") == "resend":
            User = get_user_model()

            users = list(
                User.objects.filter(email__iexact=email)[:2]
            )

            if len(users) == 1:
                user = users[0]

                if (
                    user.is_active
                    and user.has_usable_password()
                    and not user.is_staff
                    and not user.is_superuser
                ):
                    payload = {
                        "user_id": user.pk,
                        "fingerprint": account_fingerprint(user),
                    }

                    new_id, message = issue_challenge(
                        request,
                        email,
                        "password_reset",
                        payload,
                    )

                    if new_id:
                        request.session["password_reset_challenge"] = new_id
                        request.session.pop("password_reset_display_deadline", None)

            messages.info(
                request,
                "If eligible, a new verification code will be sent."
            )
            return redirect("verify_password_reset_otp")

        otp = request.POST.get("otp", "").strip()

        payload, message = consume_challenge(
            request,
            challenge_id,
            otp,
            "password_reset",
        )

        if payload:
            User = get_user_model()

            user = User.objects.filter(
                pk=payload.get("user_id"),
                email__iexact=email,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            ).first()

            if (
                user
                and user.has_usable_password()
                and account_fingerprint(user) == payload.get("fingerprint")
            ):
                request.session.cycle_key()

                request.session["password_reset_verified"] = {
                    "user_id": user.pk,
                    "fingerprint": account_fingerprint(user),
                    "expires_at": int(
                        (timezone.now() + timedelta(minutes=5)).timestamp()
                    ),
                }

                request.session.pop("password_reset_challenge", None)
                request.session.pop("password_reset_email", None)

                messages.success(request, "Email verified successfully.")
                return redirect("reset_password")

        messages.error(request, "Invalid or expired verification code.")
        return redirect("verify_password_reset_otp")

    if "password_reset_display_deadline" not in request.session:
        request.session["password_reset_display_deadline"] = int(
            (timezone.now() + timedelta(seconds=120)).timestamp() * 1000
        )

    expiry = (
        int(challenge.expires_at.timestamp() * 1000)
        if challenge
        else request.session["password_reset_display_deadline"]
    )

    return render(
        request,
        "preparation_ab/authentication/verify_password_reset_otp.html",
        {
            "email": email,
            "otp_expires_ms": expiry,
        },
    )

@never_cache
@require_http_methods(["GET", "POST"])
def reset_password_view(request):
    import re
    from django.utils import timezone
    from django.db import transaction
    from django.contrib.auth.forms import SetPasswordForm

    if request.user.is_authenticated:
        return redirect("dashboard")

    authorization = request.session.get("password_reset_verified")

    if (
        not authorization
        or authorization.get("expires_at", 0) <= timezone.now().timestamp()
    ):
        request.session.pop("password_reset_verified", None)
        messages.error(request, "Please verify your email again.")
        return redirect("forgot_password")

    User = get_user_model()

    with transaction.atomic():
        user = User.objects.select_for_update().filter(
            pk=authorization.get("user_id"),
            is_active=True,
            is_staff=False,
            is_superuser=False,
        ).first()

        if (
            not user
            or not user.has_usable_password()
            or account_fingerprint(user) != authorization.get("fingerprint")
        ):
            request.session.pop("password_reset_verified", None)
            messages.error(request, "Password reset session is invalid.")
            return redirect("forgot_password")

        form = SetPasswordForm(
            user,
            request.POST if request.method == "POST" else None,
        )

        if request.method == "POST" and form.is_valid():
            password = form.cleaned_data["new_password1"]

            if not (
                len(password) >= 8
                and re.search(r"[A-Z]", password)
                and re.search(r"[a-z]", password)
                and re.search(r"[0-9]", password)
                and re.search(r'[!@#$%^&*(),.?":{}|<>]', password)
            ):
                form.add_error(
                    "new_password1",
                    "Password must meet all password requirements."
                )
            else:
                form.save()

                request.session.pop("password_reset_verified", None)
                request.session.pop("password_reset_challenge", None)
                request.session.pop("password_reset_email", None)
                request.session.pop("password_reset_display_deadline", None)
                request.session.cycle_key()

                messages.success(
                    request,
                    "Password reset successfully! Please log in with your new password."
                )

                return redirect("login")

    return render(
        request,
        "preparation_ab/authentication/reset_password.html",
        {"form": form},
    )
