"""Recommendations views."""

from django.core.cache import cache
from hashlib import sha256
from django.urls import reverse
from ._shared import ResumeUpload

from ._shared import (
    AssessmentAttempt,
    CodingSubmission,
    MockInterviewSession,
    json,
    login_required,
    openai_client,
    gemini_client,
    GEMINI_MODEL_FLASH,
    logger,
    render,
)


def format_recommendations(data):
    recoms = []

    for job in data.get("job_recommendations", []):
        recoms.append({
            "title": f"Job: {job['title']} ({job['skill_level']})",
            "reason": job["reason"],
            "type": "job"
        })

    for test in data.get("test_recommendations", []):
        recoms.append({
            "title": f"Test: {test['category_name']}",
            "reason": test["reason"],
            "type": "test"
        })

    for path in data.get("career_paths", []):
        recoms.append({
            "title": f"Career: {path['title']}",
            "reason": path["description"],
            "type": "path"
        })

    return recoms


@login_required(login_url="login")
def recommendation_view(request):

    # Mandatory placement preparation stages
    user = request.user

    stages = [
        {
            "title": "Resume Analysis",
            "completed": ResumeUpload.objects.filter(
                user=user,
                overall_score__isnull=False,
                analysis_json__isnull=False
            ).exclude(analysis_json={}).exists(),
            "url": reverse("resume_upload"),
        },
        {
            "title": "Aptitude Assessment",
            "completed": AssessmentAttempt.objects.filter(
                user=user,
                total_questions__gt=0
            ).exists(),
            "url": reverse("assessment_list"),
        },
        {
            "title": "Coding Round",
            "completed": CodingSubmission.objects.filter(
                user=user,
                evaluation_status="completed",
                total_test_cases__gt=0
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
                attempted_questions__gt=0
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
                attempted_questions__gt=0
            ).exists(),
            "url": reverse("mock_interview_list"),
        },
    ]

    completed_count = sum(
        stage["completed"] for stage in stages
    )

    pending_stages = [
        stage for stage in stages
        if not stage["completed"]
    ]

    if pending_stages:
        return render(
            request,
            "preparation_ab/recommendations/recommendations.html",
            {
                "roadmap_locked": True,
                "stages": stages,
                "completed_count": completed_count,
                "progress_percent": completed_count * 20,
                "next_stage": pending_stages[0],
                "recoms": [],
            }
        )

    attempts = list(
        AssessmentAttempt.objects
        .filter(user=request.user)
        .select_related("category")
        .order_by("-pk")[:10]
    )

    interviews = list(
        MockInterviewSession.objects
        .filter(
            user=request.user,
            status="Completed",
            evaluation_status="completed",
            attempted_questions__gt=0
        )
        .order_by("-pk")[:5]
    )

    coding_tests = list(
        CodingSubmission.objects
        .filter(user=request.user)
        .select_related("problem")
        .order_by("-pk")[:10]
    )

    skills = request.user.skills or ""
    department = request.user.department or ""

    performance = []

    for attempt in attempts:
        performance.append(
            f"Assessment ({attempt.category.name}): "
            f"{attempt.score}/{attempt.total_questions}"
        )

    for interview in interviews:
        performance.append(
            f"Interview ({interview.round_type}, {interview.language}): "
            f"Answer-based score {interview.score}%, "
            f"Attempted {interview.attempted_questions}/{interview.total_questions}"
        )

    for coding in coding_tests:
        performance.append(
            f"Coding ({coding.problem.title}): "
            f"Score {coding.score}%, "
            f"Language {coding.language}"
        )

    performance_summary = "\n".join(performance)

    # Cache recommendations based on current student data
    fingerprint = sha256(
        f"{skills}|{department}|{performance_summary}".encode()
    ).hexdigest()

    cache_key = f"career_recoms_v5_{request.user.pk}_{fingerprint}"

    cached_recoms = cache.get(cache_key)

    if cached_recoms:
        return render(
            request,
            "preparation_ab/recommendations/recommendations.html",
            {"recoms": cached_recoms}
        )

    prompt = f"""
    You are a professional IT career advisor.

    Recommend suitable career paths for a student.

    Department: {department}
    Skills: {skills}
    Performance:
    {performance_summary or "No assessments completed yet."}

    Recommend realistic entry-level roles and learning paths.
    Do not invent skills or assessment results.

    Return only valid JSON with these keys:

    job_recommendations:
    array of objects with title, reason, skill_level

    test_recommendations:
    array of objects with category_name, reason

    career_paths:
    array of objects with title, description
    """

    recoms = []
    ai_success = False

    # 1. Primary provider: Gemini
    if gemini_client:
        try:
            from google.genai import types

            response = gemini_client.models.generate_content(
                model=GEMINI_MODEL_FLASH,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    http_options=types.HttpOptions(
                        timeout=15000
                    )
                )
            )

            recoms = format_recommendations(
                json.loads(response.text)
            )

            ai_success = bool(recoms)

        except Exception:
            logger.warning(
                "Gemini career recommendations unavailable",
                exc_info=True
            )

    # 2. Backup provider: OpenAI
    if not recoms and openai_client:
        try:
            response = openai_client.with_options(
                timeout=10.0,
                max_retries=0
            ).chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "Return strictly valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                response_format={"type": "json_object"}
            )

            recoms = format_recommendations(
                json.loads(
                    response.choices[0].message.content
                )
            )

            ai_success = bool(recoms)

        except Exception:
            logger.warning(
                "OpenAI career recommendations unavailable",
                exc_info=True
            )

    # 3. Offline skill-based recommendations
    if not recoms:

        skill_text = skills.lower()

        career_options = [
            (
                ["python", "django", "flask", "fastapi"],
                "Python Backend Developer",
                "Strengthen Python, REST APIs, databases and backend development."
            ),
            (
                ["html", "css", "javascript", "react", "angular"],
                "Frontend Developer",
                "Build responsive websites and modern frontend applications."
            ),
            (
                ["java", "spring"],
                "Java Software Developer",
                "Improve Java, OOP, data structures and backend development."
            ),
            (
                ["sql", "excel", "power bi", "pandas"],
                "Data Analyst",
                "Develop SQL, data visualization and analytical skills."
            ),
            (
                ["machine learning", "tensorflow", "pytorch"],
                "AI / ML Developer",
                "Build machine learning projects and strengthen model evaluation skills."
            ),
            (
                ["aws", "azure", "docker", "kubernetes", "devops"],
                "Cloud and DevOps Engineer",
                "Practice cloud infrastructure, CI/CD and containerization."
            ),
            (
                ["cybersecurity", "networking", "ethical hacking"],
                "Cybersecurity Analyst",
                "Develop networking, security monitoring and defensive security skills."
            ),
        ]

        for keywords, title, reason in career_options:
            if any(word in skill_text for word in keywords):
                recoms.append({
                    "title": title,
                    "reason": reason,
                    "type": "path"
                })

        for attempt in attempts:
            if attempt.total_questions:
                percentage = (
                    attempt.score / attempt.total_questions
                ) * 100

                if percentage >= 70:
                    recoms.append({
                        "title": f"Advanced {attempt.category.name}",
                        "reason": (
                            f"You scored {percentage:.1f}%. "
                            "Continue with advanced practice."
                        ),
                        "type": "test"
                    })
                else:
                    recoms.append({
                        "title": f"Improve {attempt.category.name}",
                        "reason": (
                            f"Your current score is {percentage:.1f}%. "
                            "Practice fundamentals and timed questions."
                        ),
                        "type": "test"
                    })

        if not recoms:
            recoms.append({
                "title": "Software Development Foundation",
                "reason": (
                    "Start with programming fundamentals, "
                    "problem-solving and database concepts."
                ),
                "type": "path"
            })

        if not attempts:
            recoms.append({
                "title": "Aptitude Assessment",
                "reason": "Complete aptitude tests to identify your strengths.",
                "type": "test"
            })

        if not coding_tests:
            recoms.append({
                "title": "Coding Round Preparation",
                "reason": "Practice programming and problem-solving challenges.",
                "type": "test"
            })

        if not interviews:
            recoms.append({
                "title": "Technical and HR Interview Preparation",
                "reason": "Practice technical concepts and communication skills.",
                "type": "test"
            })

    # Connect recommendations to existing preparation modules.
    for recom in recoms:
        title = recom.get("title", "").lower()

        if recom.get("type") == "job":
            from urllib.parse import urlencode

            job_title = recom["title"].removeprefix("Job: ").strip()
            job_title = job_title.rsplit(" (", 1)[0]

            recom["url"] = (
                "https://in.indeed.com/jobs?"
                + urlencode({"q": job_title})
            )

        elif "interview" in title:
            recom["url"] = reverse("mock_interview_list")
        elif "coding" in title or "programming" in title:
            recom["url"] = reverse("coding_test_list")
        elif recom.get("type") == "test":
            recom["url"] = reverse("assessment_list")
        else:
            recom["url"] = reverse("coding_test_list")

    # Cache AI results for 30 minutes.
    # Cache offline results for 5 minutes.
    cache.set(
        cache_key,
        recoms,
        timeout=1800 if ai_success else 300
    )

    return render(
        request,
        "preparation_ab/recommendations/recommendations.html",
        {"recoms": recoms}
    )