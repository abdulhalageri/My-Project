"""Dashboard views."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse

from preparation_ab.models import (
    ResumeUpload,
    AssessmentAttempt,
    CodingSubmission,
    MockInterviewSession,
)

from preparation_ab.placement_progress import get_placement_progress


@login_required(login_url="login")
def dashboard_view(request):
    user = request.user

    progress = get_placement_progress(user)

    latest_resume = (
        ResumeUpload.objects.filter(
            user=user,
            overall_score__isnull=False,
            analysis_json__isnull=False,
        )
        .exclude(analysis_json={})
        .order_by("-uploaded_at", "-pk")
        .first()
    )

    latest_assessment = (
        AssessmentAttempt.objects.filter(
            user=user,
            total_questions__gt=0,
        )
        .select_related("category")
        .order_by("-pk")
        .first()
    )

    latest_coding = (
        CodingSubmission.objects.filter(
            user=user,
            evaluation_status="completed",
            total_test_cases__gt=0,
        )
        .order_by("-submitted_at", "-pk")
        .first()
    )

    completed_interviews = MockInterviewSession.objects.filter(
        user=user,
        status="Completed",
        evaluation_status="completed",
        attempted_questions__gt=0,
    )

    latest_technical = (
        completed_interviews.filter(
            round_type__iexact="Technical",
        )
        .order_by("-created_at", "-pk")
        .first()
    )

    latest_hr = (
        completed_interviews.filter(
            round_type__iexact="HR",
        )
        .order_by("-created_at", "-pk")
        .first()
    )

    assessment_score = None

    if latest_assessment is not None:
        assessment_score = round(
            latest_assessment.score
            * 100
            / latest_assessment.total_questions,
            1,
        )

    performance_stats = [
        {
            "title": "Resume ATS Score",
            "score": (
                latest_resume.overall_score
                if latest_resume is not None else None
            ),
            "icon": "lucide:file-search",
            "url": reverse("resume_upload"),
        },
        {
            "title": "Aptitude Score",
            "score": assessment_score,
            "icon": "lucide:clipboard-check",
            "url": reverse("assessment_list"),
        },
        {
            "title": "Coding Score",
            "score": (
                latest_coding.score
                if latest_coding is not None else None
            ),
            "icon": "lucide:code",
            "url": reverse("coding_test_history"),
        },
        {
            "title": "Technical Interview",
            "score": (
                latest_technical.score
                if latest_technical is not None else None
            ),
            "icon": "lucide:laptop",
            "url": reverse("interview_history"),
        },
        {
            "title": "HR Interview",
            "score": (
                latest_hr.score
                if latest_hr is not None else None
            ),
            "icon": "lucide:users",
            "url": reverse("interview_history"),
        },
    ]

    next_stage = progress["next_stage"]

    continue_url = (
        next_stage["url"]
        if next_stage is not None
        else reverse("recommendations")
    )

    continue_label = (
        "Continue Preparation"
        if next_stage is not None
        else "View Career Roadmap"
    )

    # Collect recent student activities.
    recent_activities = []

    for resume in ResumeUpload.objects.filter(
        user=user,
    ).order_by("-uploaded_at", "-pk")[:5]:

        analyzed = (
            resume.overall_score is not None
            and bool(resume.analysis_json)
        )

        recent_activities.append({
            "title": "Resume Analysis",
            "description": resume.original_filename,
            "timestamp": resume.uploaded_at,
            "status": "Completed" if analyzed else "Not Evaluated",
            "score": resume.overall_score if analyzed else None,
            "icon": "lucide:file-search",
            "url": reverse("resume_upload"),
        })

    for attempt in AssessmentAttempt.objects.filter(
        user=user,
        total_questions__gt=0,
    ).select_related("category").order_by(
        "-completed_at", "-pk"
    )[:5]:

        recent_activities.append({
            "title": "Aptitude Assessment",
            "description": attempt.category.name,
            "timestamp": attempt.completed_at,
            "status": "Completed",
            "score": round(
                attempt.score * 100 / attempt.total_questions,
                1,
            ),
            "icon": "lucide:clipboard-check",
            "url": reverse("assessment_list"),
        })

    for submission in CodingSubmission.objects.filter(
        user=user,
    ).select_related("problem").order_by(
        "-submitted_at", "-pk"
    )[:5]:

        evaluated = (
            submission.evaluation_status == "completed"
            and submission.total_test_cases > 0
        )

        recent_activities.append({
            "title": "Coding Round",
            "description": (
                f"{submission.problem.title} - "
                f"{submission.language}"
            ),
            "timestamp": submission.submitted_at,
            "status": (
                "Completed" if evaluated else "Not Evaluated"
            ),
            "score": submission.score if evaluated else None,
            "icon": "lucide:code",
            "url": reverse("coding_test_history"),
        })

    for interview in MockInterviewSession.objects.filter(
        user=user,
    ).order_by("-created_at", "-pk")[:5]:

        evaluated = (
            interview.status == "Completed"
            and interview.evaluation_status == "completed"
            and interview.attempted_questions > 0
        )

        recent_activities.append({
            "title": f"{interview.round_type} Interview",
            "description": interview.language,
            "timestamp": interview.created_at,
            "status": (
                "Completed" if evaluated
                else "Terminated" if interview.status == "Failed"
                else "Not Evaluated"
            ),
            "score": interview.score if evaluated else None,
            "icon": "lucide:video",
            "url": reverse("interview_history"),
        })

    recent_activities.sort(
        key=lambda activity: activity["timestamp"],
        reverse=True,
    )

    recent_activities = recent_activities[:5]

    context = {
        "recent_activities": recent_activities,
        "user": user,
        "latest_resume": latest_resume,
        "latest_assessment": latest_assessment,
        "latest_coding": latest_coding,
        "latest_technical": latest_technical,
        "latest_hr": latest_hr,
        "performance_stats": performance_stats,
        "continue_url": continue_url,
        "continue_label": continue_label,
        **progress,
    }

    return render(
        request,
        "preparation_ab/dashboard/dashboard.html",
        context,
    )
