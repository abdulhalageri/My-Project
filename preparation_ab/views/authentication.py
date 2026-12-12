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
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)

            messages.success(
                request,
                'Account created successfully! Welcome aboard.'
            )

            return redirect('dashboard')

        else:
            messages.error(request, 'Please correct the errors below.')

    else:
        form = RegisterForm()

    return render(
        request,
        'preparation_ab/authentication/register.html',
        {'form': form}
    )


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out.')
    return redirect('login')