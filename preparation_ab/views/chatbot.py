"""Chatbot views."""
from ._shared import (
    GEMINI_MODEL_FLASH,
    JsonResponse,
    csrf_exempt,
    gemini_client,
    json,
)


@csrf_exempt
def chatbot_api_view(request):
    """
    Handle project-related queries using OpenAI with session-based memory.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Only POST allowed'}, status=405)

    try:
        data = json.loads(request.body)
        user_msg = data.get('message', '').strip()

        if not user_msg:
            return JsonResponse({'status': 'error', 'message': 'Empty message'}, status=400)

        # Retrieve history from session
        history = request.session.get('chat_history', [])

        # System Prompt with Project Context
        system_prompt = {
            "role": "system",
            "content": (
                "You are the PlacementHub AI Assistant. Your goal is to help users understand this platform. "
                "The platform includes: \n"
                "1. Aptitude Assessments: Timed tests (1 min per Q) for Logical, Verbal, and Quantitative reasoning. AI generates fresh questions every time.\n"
                "2. AI Resume Analyzer: Analyzes resumes (PDF/DOCX) for ATS scores, missing keywords, and role matches.\n"
                "3. Coding Arena: A built-in IDE for 8+ languages (Python, Java, etc.) with company-specific challenges and AI code review.\n"
                "4. Mock Interviews: AI-proctored technical/HR rounds with video recording and performance analysis.\n"
                "5. Career Recommendations: Personalized suggestions based on test scores and profile skills.\n\n"
                "Keep responses helpful, concise, and focused on the project functionality. "
                "Mention the benefits of attending assessments: they help track speed, accuracy, and readiness for real company tests."
            )
        }

        # Build prompt with history
        prompt = f"System: {system_prompt['content']}\n\n"
        for h in history[-10:]:
            prompt += f"{h['role']}: {h['content']}\n"
        prompt += f"User: {user_msg}\nAssistant:"

        # Get Gemini Response
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL_FLASH,
            contents=prompt
        )
        ai_msg = response.text.strip()

        # Update history in session
        history.append({"role": "user", "content": user_msg})
        history.append({"role": "assistant", "content": ai_msg})
        request.session['chat_history'] = history
        request.session.modified = True

        return JsonResponse({'status': 'success', 'reply': ai_msg})

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

