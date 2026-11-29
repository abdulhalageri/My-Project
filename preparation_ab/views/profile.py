"""Profile views."""
from ._shared import (
    ProfileUpdateForm,
    login_required,
    messages,
    redirect,
    render,
)


@login_required(login_url='login')
def profile_view(request):
    """View the student profile."""
    return render(request, 'preparation_ab/profile/profile.html', {'user': request.user})



@login_required(login_url='login')
def profile_edit_view(request):
    """Update profile details and profile picture."""
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully!')
            return redirect('profile')
        else:
            messages.error(request, 'Please correct the errors below.')
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, 'preparation_ab/profile/profile_edit.html', {'form': form})

