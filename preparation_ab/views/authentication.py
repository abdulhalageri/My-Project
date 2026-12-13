from django.views.decorators.http import require_POST
"""Authentication views."""

from django.utils.http import url_has_allowed_host_and_scheme

from ._shared import (
    CustomUser,
    LoginForm,
    RegisterForm,
    authenticate,
    login,
    logout,
    messages,
    redirect,
    render,
)


def home(request):
    return render(request, 'preparation_ab/authentication/home.html')


def login_view(request):
    next_url = request.POST.get('next') or request.GET.get('next', '')

    # Allow only safe redirect URLs
    if not url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = ''

    if request.user.is_authenticated:
        return redirect(next_url or 'dashboard')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)

        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')

            user = authenticate(
                request,
                username=username,
                password=password,
            )

            if user is not None:
                login(request, user)

                messages.success(
                    request,
                    f'Welcome back, {user.first_name or user.username}!'
                )

                return redirect(next_url or 'dashboard')

            else:
                if not CustomUser.objects.filter(username=username).exists():
                    messages.error(
                        request,
                        'User ID does not exist. Please create a new account.'
                    )
                else:
                    messages.error(
                        request,
                        'Invalid password. Please try again.'
                    )

        else:
            for field in form:
                for error in field.errors:
                    messages.error(request, error)

            for error in form.non_field_errors():
                messages.error(request, error)

    else:
        form = LoginForm()

    return render(
        request,
        'preparation_ab/authentication/login.html',
        {
            'form': form,
            'next': next_url,
        }
    )


def register_view(request):
    from django.contrib.auth import get_user_model
    from ..email_otp_service import issue_challenge

    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save(commit=False)
            user.email = user.email.strip().lower()

            if get_user_model().objects.filter(
                email__iexact=user.email
            ).exists():
                form.add_error("email", "This email is already registered.")
            else:
                payload = {
                    "username": user.username,
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "phone": user.phone,
                    "department": user.department,
                    "year_of_passing": user.year_of_passing,
                    "password": user.password,
                }

                challenge_id, message = issue_challenge(
                    request, user.email, "registration", payload
                )

                if challenge_id:
                    request.session["registration_challenge"] = challenge_id
                    messages.success(request, message)
                    return redirect("verify_registration_otp")

                messages.error(request, message)
    else:
        form = RegisterForm()

    return render(
        request,
        "preparation_ab/authentication/register.html",
        {"form": form},
    )


def verify_registration_otp_view(request):
    from django.contrib.auth import get_user_model
    from django.db import connection, transaction, IntegrityError
    from django.utils import timezone
    from ..models import AuthEmailChallenge
    from ..email_otp_service import consume_challenge, issue_challenge

    if request.user.is_authenticated:
        return redirect("dashboard")

    challenge_id = request.session.get("registration_challenge")

    challenge = AuthEmailChallenge.objects.filter(
        challenge_id=challenge_id,
        session_key=request.session.session_key,
        purpose="registration",
        is_used=False,
    ).first()

    if not challenge:
        messages.error(request, "OTP expired. Please register again.")
        return redirect("register")

    if request.method == "POST" and request.POST.get("action") == "resend":
        from datetime import timedelta

        if not challenge.payload or challenge.created_at < timezone.now() - timedelta(minutes=15):
            messages.error(request, "Please register again.")
            return redirect("register")

        new_id, message = issue_challenge(
            request,
            challenge.email,
            "registration",
            challenge.payload.copy(),
        )

        if new_id:
            request.session["registration_challenge"] = new_id
            messages.success(request, "A new OTP has been sent to your email.")
        else:
            messages.error(request, message)

        return redirect("verify_registration_otp")

    if request.method == "POST":
        otp = request.POST.get("otp", "").strip()

        try:
            with transaction.atomic():
                payload, message = consume_challenge(
                    request, challenge_id, otp, "registration"
                )

                if payload is None:
                    messages.error(request, message)
                else:
                    User = get_user_model()

                    phone = payload["phone"]

                    if connection.vendor == "postgresql":
                        keys = sorted([
                            "placementhub:register:phone:" + phone,
                            "placementhub:register:email:" + payload["email"].lower(),
                        ])

                        with connection.cursor() as cursor:
                            for key in keys:
                                cursor.execute(
                                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                                    [key],
                                )

                    variants = [
                        phone,
                        "+91" + phone,
                        "91" + phone,
                        "0" + phone,
                    ]

                    if User.objects.filter(phone__in=variants).exists():
                        request.session.pop("registration_challenge", None)
                        messages.error(request, "This mobile number is already registered.")
                        return redirect("register")

                    if User.objects.filter(
                        email__iexact=payload["email"]
                    ).exists() or User.objects.filter(
                        username=payload["username"]
                    ).exists():
                        request.session.pop("registration_challenge", None)
                        messages.error(request, "Email or username already registered.")
                        return redirect("register")

                    user = User.objects.create(**payload)

                    request.session.pop("registration_challenge", None)
                    login(request, user)

                    messages.success(
                        request,
                        "Email verified successfully. Account created successfully!"
                    )
                    return redirect("dashboard")

        except IntegrityError:
            messages.error(request, "Unable to create account. Please register again.")
            return redirect("register")

    return render(
        request,
        "preparation_ab/authentication/verify_registration_otp.html",
        {"email": challenge.email, "otp_expires_ms": int(challenge.expires_at.timestamp() * 1000)},
    )




@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')