"""Owner-only access to uploaded profile pictures."""
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404

@login_required(login_url="login")
def profile_picture(request, filename):
    picture = request.user.profile_picture
    if not picture or picture.name != f"profile_pics/{filename}":
        raise Http404("Picture not found")
    try:
        return FileResponse(picture.open("rb"))
    except (FileNotFoundError, OSError):
        raise Http404("Picture not found")
