"""Mock interviews views."""
from ._shared import (
    BytesIO,
    Http404,
    InterviewQuestion,
    JsonResponse,
    MockInterviewSession,
    MockInterviewUpdateForm,
    Path,
    RangedFileResponse,
    base64,
    csrf_exempt,
    gTTS,
    get_object_or_404,
    json,
    login_required,
    messages,
    openai_client,
    os,
    random,
    redirect,
    render,
    settings,
    subprocess,
)


@login_required(login_url='login')
def mock_interview_list(request):
    """Selection page for HR or Technical round."""
    return render(request, 'preparation_ab/mock_interviews/mock_interview_list.html')



@login_required(login_url='login')
def mock_interview_session(request, round_type):
    """The interactive interview session with camera and questions."""
    questions = list(InterviewQuestion.objects.filter(round_type=round_type))

    # Select 10 random questions or all if less than 10
    total_to_pick = min(len(questions), 10)

    if round_type == 'HR':
        # Find "Tell me about yourself"
        starter = next((q for q in questions if "tell me about yourself" in q.text.lower()), None)
        others = [q for q in questions if q != starter]
        pick_count = total_to_pick - (1 if starter else 0)
        selected_questions = random.sample(others, pick_count) if others else []
        if starter:
            selected_questions.insert(0, starter)
    else:
        selected_questions = random.sample(questions, total_to_pick) if questions else []

    # Prepare JSON for JS
    questions_json = [
        {'id': q.id, 'text': q.text} for q in selected_questions
    ]

    return render(request, 'preparation_ab/mock_interviews/mock_interview_session.html', {
        'round_type': round_type,
        'questions': selected_questions,
        'questions_json': questions_json,
        'question_count': len(selected_questions)
    })



@csrf_exempt
@login_required(login_url='login')
def process_mock_interview(request):
    """Process the interview result and generate AI feedback."""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            round_type = data.get('round_type')
            status = data.get('status')  # 'Completed' or 'Failed'
            if status not in ('Completed', 'Failed'):
                return JsonResponse({'status': 'error', 'message': 'Invalid interview status'}, status=400)

            warnings = max(0, int(data.get('warnings', 0)))
            raw_reason = data.get('violation_reason', '')
            violation_reason = (
                ' '.join(raw_reason.split())[:300]
                if isinstance(raw_reason, str) else ''
            )
            metrics = data.get('metrics', {})
            transcript = data.get('transcript', "")

            # --- OPENAI FEEDBACK LOGIC ---
            ai_data = {}

            if status == 'Failed' or warnings > 0 or violation_reason:
                status = 'Failed'
                warnings = max(1, warnings)
                feedback = "Interview terminated due to a security violation."
                if violation_reason:
                    feedback += f" Detected reason (browser-reported): {violation_reason}"
                score = 0

                ai_data = {
                    "strengths": [],
                    "areas_for_improvement": [
                        "Follow all interview security guidelines.",
                        "Avoid unauthorized objects and interruptions."
                    ]
                }

            elif not str(transcript or "").strip():
                feedback = "No verbal answers were detected during the interview. Please answer the questions to receive a meaningful evaluation."
                score = 0

                metrics['wpm'] = 0
                metrics['confidence'] = 0
                metrics['filler_count'] = 0

                ai_data = {
                    "strengths": [],
                    "areas_for_improvement": [
                        "Attempt all interview questions.",
                        "Speak clearly and provide relevant answers."
                    ]
                }

            else:
                wpm = metrics.get('wpm', 0)
                confidence = metrics.get('confidence', 0)
                fillers = metrics.get('filler_count', 0)

                # Default fallback values for AI feedback
                ai_data = {
                    "overall_feedback": (
                    f"Your interview performance summary: You spoke at {wpm} words per minute. "
                    + ("Your speaking pace was relatively slow; practice answering more smoothly. " if wpm < 100 else "Your speaking pace was steady. ")
                    + ("No filler words were detected, which is a positive sign. " if fillers == 0 else f"You used {fillers} filler words; try to reduce them. ")
                    + f"Your estimated fluency score was {confidence}%. "
                    + "To improve, structure answers using the STAR method and include specific examples. "
                    + "This feedback is based on speech metrics, not an AI evaluation of your answer content."
                ),
                    "strengths": [
                    "Interview completed successfully.",
                    "No filler words detected." if fillers == 0 else "Speech analysis completed."
                    ],
                    "areas_for_improvement": [
                        "Practice speaking at a steady pace." if wpm < 100 else "Keep your speaking pace consistent.",
                        "Use specific examples when answering interview questions."
                    ],
                    "professional_tips": [
                        "Structure your answers using the STAR method.",
                        "Practice mock interviews regularly to improve confidence."
                    ],
                    "score": 0
                }

                prompt = f"""
                Act as a professional interviewer. Provide detailed feedback for a {round_type} interview based on the transcript and metrics.
                Transcript: {transcript}
                WPM (Pace): {wpm}
                Confidence: {confidence}%
                Filler Words Count: {fillers}
                Warnings (Interruptions): {warnings}

                Provide a JSON response with:
                - overall_feedback (string)
                - strengths (array of strings)
                - areas_for_improvement (array of strings)
                - professional_tips (array of strings)
                - score (0-100)

                Respond ONLY with a valid JSON.
                """

                try:
                    # Use OpenAI for interview feedback
                    response = openai_client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": "You are a professional interviewer. Return strictly valid JSON."},
                            {"role": "user", "content": prompt}
                        ],
                        response_format={"type": "json_object"}
                    )
                    res_content = response.choices[0].message.content
                    ai_data = json.loads(res_content)

                    # Construct a readable string for the model's feedback field
                    feedback_parts = [
                        f"Overall: {ai_data.get('overall_feedback', '')}",
                        "\nStrengths:",
                        *[f"- {s}" for s in ai_data.get('strengths', [])],
                        "\nImprovement:",
                        *[f"- {a}" for a in ai_data.get('areas_for_improvement', [])],
                        "\nTips:",
                        *[f"- {t}" for t in ai_data.get('professional_tips', [])]
                    ]
                    feedback = "\n".join(feedback_parts)
                    score = ai_data.get('score', 0)
                except Exception as e:
                    print(f"INTERVIEW AI FEEDBACK ERROR: {str(e)}")
                    # Fallback already set in ai_data initialization
                    feedback = ai_data.get('overall_feedback', '')
                    score = max(0, min(100, round(
                        40
                        + min(metrics.get('wpm', 0), 150) * 0.15
                        + metrics.get('confidence', 0) * 0.3
                        - metrics.get('filler_count', 0) * 2
                        - warnings * 10
                    )))

            session = MockInterviewSession.objects.create(
                user=request.user,
                round_type=round_type,
                status=status,
                warnings=warnings,
                feedback=feedback,
                score=score,
                wpm=metrics.get('wpm', 0),
                filler_count=metrics.get('filler_count', 0),
                confidence_score=metrics.get('confidence', 0),
                transcript=transcript,
                strengths=json.dumps(ai_data.get('strengths', [])),
                weaknesses=json.dumps(ai_data.get('areas_for_improvement', ai_data.get('weaknesses', [])))
            )

            return JsonResponse({'status': 'success', 'session_id': session.id})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=405)



@csrf_exempt
@login_required(login_url='login')
def upload_interview_video(request):
    """Save the recorded interview video blob."""
    if request.method == 'POST':
        try:
            session_id = request.POST.get('session_id')
            video_file = request.FILES.get('video')

            if not session_id or not video_file:
                return JsonResponse({'status': 'error', 'message': 'Missing data'}, status=400)

            session = MockInterviewSession.objects.get(id=session_id, user=request.user)
            import tempfile
            with tempfile.TemporaryDirectory() as temp_dir:
                input_path = os.path.join(temp_dir, "original.webm")
                output_path = os.path.join(temp_dir, "fixed.mp4")

                with open(input_path, "wb") as f:
                    for chunk in video_file.chunks():
                        f.write(chunk)

                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", input_path,
                        "-c:v", "libx264",
                        "-preset", "veryfast",
                        "-crf", "23",
                        "-c:a", "aac",
                        "-movflags", "+faststart",
                        output_path
                    ],
                    check=True,
                    capture_output=True,
                    timeout=180,
                )

                from django.core.files import File
                with open(output_path, "rb") as f:
                    session.recording.save("interview_fixed.mp4", File(f), save=True)

            print(f"SUCCESS: Video uploaded for Session {session_id}")
            return JsonResponse({'status': 'success', 'message': 'Video saved successfully'})
        except MockInterviewSession.DoesNotExist:
            print(f"ERROR: Session {session_id} not found for upload")
            return JsonResponse({'status': 'error', 'message': 'Session not found'}, status=404)
        except Exception as e:
            print(f"UPLOAD ERROR: {str(e)}")
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

    return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=405)



@login_required(login_url='login')
def mock_interview_result(request, session_id):
    """Display the results and feedback of an interview session."""
    print(f"DEBUG: Viewing interview result for session {session_id}")
    session = get_object_or_404(MockInterviewSession, id=session_id, user=request.user)

    # Parse strengths and weaknesses
    try:
        strengths = json.loads(session.strengths) if session.strengths else []
        weaknesses = json.loads(session.weaknesses) if session.weaknesses else []
    except (ValueError, TypeError):
        strengths = []
        weaknesses = []

    return render(request, 'preparation_ab/mock_interviews/mock_interview_result.html', {
        'session': session,
        'strengths': strengths,
        'weaknesses': weaknesses
    })



@login_required(login_url='login')
def interview_history(request):
    """View to list all past mock interview sessions."""
    sessions = MockInterviewSession.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'preparation_ab/mock_interviews/mock_interview_history.html', {'sessions': sessions})



@login_required(login_url='login')
def delete_mock_interview(request, session_id):
    """Delete a mock interview session and its recording."""
    print(f"DEBUG: Delete mock interview called for {session_id}, method: {request.method}")
    if request.method == 'POST':
        try:
            session = MockInterviewSession.objects.get(id=session_id, user=request.user)
            if session.recording and session.recording.name:
                session.recording.delete()
            session.delete()
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'success', 'message': 'Interview session deleted.'})
            messages.success(request, 'Interview session deleted.')
        except MockInterviewSession.DoesNotExist:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'message': 'Session not found.'}, status=404)
            messages.error(request, 'Session not found.')
        except Exception as e:
            print(f"DELETE INTERVIEW ERROR: {str(e)}")
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            messages.error(request, f'Error deleting interview: {str(e)}')
    return redirect('interview_history')



@login_required(login_url='login')
def text_to_speech_api(request):
    """
    Server-side TTS using gTTS (returns audio URL or stream).
    Uses gTTS for browser audio playback.
    """
    text = request.GET.get('text', 'Hello')
    try:
        tts = gTTS(text=text, lang='en')
        # In a real app, you'd save to media or return bytes
        # For simplicity, we'll return a data URI for the browser to play
        fp = BytesIO()
        tts.write_to_fp(fp)
        fp.seek(0)
        audio_base64 = base64.b64encode(fp.read()).decode('utf-8')
        return JsonResponse({
            'status': 'success',
            'audio_uri': f"data:audio/mp3;base64,{audio_base64}"
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)})



@login_required(login_url='login')
def create_mock_interview(request):
    """Manually add an interview session record."""
    if request.method == 'POST':
        form = MockInterviewUpdateForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.user = request.user
            session.save()
            messages.success(request, 'Manual interview record added.')
            return redirect('interview_history')
    else:
        form = MockInterviewUpdateForm(initial={'title': f"Manual {request.user.username} Session"})
    return render(request, 'preparation_ab/mock_interviews/mock_interview_edit.html', {'form': form, 'title': 'Add Manual Interview'})



@login_required(login_url='login')
def update_mock_interview(request, session_id):
    """Update an existing mock interview session."""
    session = get_object_or_404(MockInterviewSession, id=session_id, user=request.user)
    if request.method == 'POST':
        form = MockInterviewUpdateForm(request.POST, instance=session)
        if form.is_valid():
            form.save()
            messages.success(request, 'Interview record updated.')
            return redirect('interview_history')
    else:
        form = MockInterviewUpdateForm(instance=session)
    return render(request, 'preparation_ab/mock_interviews/mock_interview_edit.html', {'form': form, 'title': 'Edit Interview Session'})



@login_required(login_url='login')
def serve_interview_recording(request, filename):
    recordings_dir = Path(settings.MEDIA_ROOT) / "interview_recordings"
    if Path(filename).name != filename or filename in (".", ".."):
        raise Http404("Recording not found")
    get_object_or_404(
        MockInterviewSession, user=request.user,
        recording=f"interview_recordings/{filename}",
    )
    file_path = recordings_dir / filename

    if not file_path.is_file():
        raise Http404("Recording not found")

    return RangedFileResponse(
        request,
        open(file_path, "rb"),
        content_type="video/mp4",
    )

