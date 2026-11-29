"""Dashboard views."""
from ._shared import (
    ResumeUpload,
    login_required,
    render,
)


@login_required(login_url='login')
def dashboard_view(request):
    latest_resume = ResumeUpload.objects.filter(
        user=request.user
    ).order_by('-uploaded_at').first()

    return render(request, 'preparation_ab/dashboard/dashboard.html', {
        'user': request.user,
        'latest_resume': latest_resume,
    })

