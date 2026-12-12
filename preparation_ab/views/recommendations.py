"""Recommendations views."""

from django.core.cache import cache
from preparation_ab.ai_rate_limiter import check_ai_rate_limit
from preparation_ab.placement_progress import get_placement_progress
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

    # Shared placement preparation progress
    user = request.user

    progress = get_placement_progress(user)

    stages = progress["stages"]
    completed_count = progress["completed_count"]
    pending_stages = progress["pending_stages"]

    if pending_stages:
        return render(
            request,
            "preparation_ab/recommendations/recommendations.html",
            {
                "roadmap_locked": True,
                "stages": stages,
                "completed_count": completed_count,
                "progress_percent": progress["progress_percent"],
                "next_stage": pending_stages[0],
                "recoms": [],
            }
        )

    attempts = list(
        AssessmentAttempt.objects
        .filter(
            user=request.user,
            total_questions__gt=0,
        )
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
        .filter(
            user=request.user,
            evaluation_status="completed",
            total_test_cases__gt=0,
        )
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

    cache_key = f"career_recoms_v4_{request.user.pk}_{fingerprint}"

    cache_available = True

    try:
        cached_recoms = cache.get(cache_key)

    except Exception:
        logger.warning(
            "Career recommendations cache read unavailable",
            exc_info=True,
        )

        cached_recoms = None
        cache_available = False

    if (
        isinstance(cached_recoms, dict)
        and isinstance(cached_recoms.get("recoms"), list)
        and cached_recoms["recoms"]
        and cached_recoms.get("recommendation_source")
        in ("ai", "rule_based")
    ):
        return render(
            request,
            "preparation_ab/recommendations/recommendations.html",
            cached_recoms,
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
    if (
        cache_available
        and gemini_client is not None
        and check_ai_rate_limit(
            user.pk,
            "career_recommendations",
        )
    ):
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
    if (
        not recoms
        and cache_available
        and openai_client is not None
        and check_ai_rate_limit(
            user.pk,
            "career_recommendations",
        )
    ):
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

    recommendation_source = (
        "ai" if ai_success else "rule_based"
    )

    recommendation_context = {
        "recoms": recoms,
        "recommendation_source": recommendation_source,
    }

    # Cache AI results for 30 minutes.
    # Cache offline results for 5 minutes.
    if cache_available:
        try:
            cache.set(
                cache_key,
                recommendation_context,
                timeout=1800 if ai_success else 300,
            )

        except Exception:
            logger.warning(
                "Career recommendations cache write unavailable",
                exc_info=True,
            )

    return render(
        request,
        "preparation_ab/recommendations/recommendations.html",
        recommendation_context,
    )