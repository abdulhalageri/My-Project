"""Shared placement preparation progress logic."""

from django.urls import reverse

from .models import (
    ResumeUpload,
    AssessmentAttempt,
    CodingSubmission,
    MockInterviewSession,
)


def get_placement_progress(user):
    """Return the user's placement preparation progress."""

    stages = [
        {
            "title": "Resume Analysis",
            "completed": ResumeUpload.objects.filter(
                user=user,
                overall_score__isnull=False,
                analysis_json__isnull=False,
            ).exclude(analysis_json={}).exists(),
            "url": reverse("resume_upload"),
        },
        {
            "title": "Aptitude Assessment",
            "completed": AssessmentAttempt.objects.filter(
                user=user,
                total_questions__gt=0,
            ).exists(),
            "url": reverse("assessment_list"),
        },
        {
            "title": "Coding Round",
            "completed": CodingSubmission.objects.filter(
                user=user,
                evaluation_status="completed",
                total_test_cases__gt=0,
            ).exists(),
            "url": reverse("coding_test_list"),
        },
        {
            "title": "Technical Interview",
            "completed": MockInterviewSession.objects.filter(
                user=user,
                round_type__iexact="Technical",
                status="Completed",
                evaluation_status="completed",
                attempted_questions__gt=0,
            ).exists(),
            "url": reverse("mock_interview_list"),
        },
        {
            "title": "HR Interview",
            "completed": MockInterviewSession.objects.filter(
                user=user,
                round_type__iexact="HR",
                status="Completed",
                evaluation_status="completed",
                attempted_questions__gt=0,
            ).exists(),
            "url": reverse("mock_interview_list"),
        },
    ]

    total_stages = len(stages)

    completed_count = sum(
        stage["completed"] for stage in stages
    )

    pending_stages = [
        stage for stage in stages
        if not stage["completed"]
    ]

    progress_percent = (
        completed_count * 100 // total_stages
        if total_stages else 0
    )

    return {
        "stages": stages,
        "total_stages": total_stages,
        "completed_count": completed_count,
        "pending_count": len(pending_stages),
        "pending_stages": pending_stages,
        "progress_percent": progress_percent,
        "roadmap_locked": bool(pending_stages),
        "next_stage": pending_stages[0] if pending_stages else None,
    }
