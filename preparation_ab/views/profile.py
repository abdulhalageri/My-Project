"""Profile views."""

from django.db import transaction

from ._shared import (
    ProfileUpdateForm,
    login_required,
    messages,
    redirect,
    render,
)

from ..models import CustomUser, PhoneOTP, EmailOTP


@login_required(login_url='login')
def profile_view(request):
    """View the student profile."""

    return render(
        request,
        'preparation_ab/profile/profile.html',
        {'user': request.user}
    )


@login_required(login_url='login')
def profile_edit_view(request):
    """Update profile details and profile picture."""

    if request.method == 'POST':

        with transaction.atomic():

            user = CustomUser.objects.select_for_update().get(
                pk=request.user.pk
            )

            old_email = user.email
            old_phone = user.phone

            form = ProfileUpdateForm(
                request.POST,
                request.FILES,
                instance=user
            )

            if form.is_valid():

                updated_user = form.save()

                if updated_user.email != old_email:
                    EmailOTP.objects.filter(
                        user=updated_user,
                        is_used=False
                    ).update(is_used=True)

                if updated_user.phone != old_phone:
                    PhoneOTP.objects.filter(
                        user=updated_user,
                        is_used=False
                    ).update(is_used=True)

                messages.success(
                    request,
                    'Profile updated successfully!'
                )

                return redirect('profile')

            else:
                messages.error(
                    request,
                    'Please correct the errors below.'
                )

    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(
        request,
        'preparation_ab/profile/profile_edit.html',
        {'form': form}
    )