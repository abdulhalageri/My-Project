"""Recommendations views."""
from ._shared import (
    AssessmentAttempt,
    CodingSubmission,
    MockInterviewSession,
    json,
    login_required,
    messages,
    openai_client,
    render,
)


@login_required(login_url='login')
def recommendation_view(request):
    """
    Suggest career paths, jobs, and tests based on profile and test performance using OpenAI.
    """
    attempts = AssessmentAttempt.objects.filter(user=request.user)
    interviews = MockInterviewSession.objects.filter(user=request.user)
    coding_tests = CodingSubmission.objects.filter(user=request.user)

    skills = request.user.skills if request.user.skills else ""

    # Context for OpenAI
    performance_summary = ""
    for attempt in attempts:
        performance_summary += f"- Assessment ({attempt.category.name}): {attempt.score}/{attempt.total_questions}\n"

    for interview in interviews:
        performance_summary += f"- Mock Interview ({interview.round_type}): Score {interview.score}%, Confidence {interview.confidence_score}%, Pace {interview.wpm} WPM\n"

    for coding in coding_tests:
        performance_summary += f"- Coding Test ({coding.problem.title}): Score {coding.score}%, Language {coding.language}\n"

    recoms = []

    try:
        prompt = f"""
        Based on the following student profile, assessment performance, and mock interview performance, provide personalized recommendations.
        Skills: {skills}
        Performance History:
        {performance_summary if performance_summary else "No assessments or interviews taken yet."}

        Provide a JSON response with:
        - job_recommendations: array of objects with 'title', 'reason', and 'skill_level' (Entry/Mid/Senior)
        - test_recommendations: array of objects with 'category_name' and 'reason'
        - career_paths: array of objects with 'title' and 'description'

        Respond ONLY with a valid JSON.
        """

        # Use OpenAI for recommendations
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a career advisor. Return strictly valid JSON."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"}
        )

        res_content = response.choices[0].message.content
        recom_data = json.loads(res_content)

        # Convert to a flat list for the existing template
        for job in recom_data.get('job_recommendations', []):
            recoms.append({
                "title": f"Job: {job['title']} ({job['skill_level']})",
                "reason": job['reason'],
                "type": "job"
            })
        for test in recom_data.get('test_recommendations', []):
            recoms.append({
                "title": f"Test: {test['category_name']}",
                "reason": test['reason'],
                "type": "test"
            })
        for path in recom_data.get('career_paths', []):
            recoms.append({
                "title": f"Career: {path['title']}",
                "reason": path['description'],
                "type": "path"
            })
    except Exception as e:
        messages.error(request, f"Recommendation AI failed: {str(e)}")
        # Fallback to simple logic

    if not recoms:
        # Simple fallback logic
        if any(skill in skills.lower() for skill in ["python", "django", "coding"]):
            recoms.append({
                "title": "Backend Architecture Specialization",
                "reason": "Based on your foundation in Python/Django.",
                "type": "path"
            })

        for attempt in attempts:
            if attempt.total_questions and attempt.score / attempt.total_questions > 0.7:
                recoms.append({
                    "title": f"Advanced {attempt.category.name} Practitioner",
                    "reason": f"Excellent score of {attempt.score}/{attempt.total_questions} achieved.",
                    "type": "path"
                })

        if not recoms:
            recoms.append({
                "title": "Start Your First Assessment",
                "reason": "Complete a test to get personalized career recommendations.",
                "type": "test"
            })

    return render(request, 'preparation_ab/recommendations/recommendations.html', {'recoms': recoms})

