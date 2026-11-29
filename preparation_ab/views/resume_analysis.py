"""Resume analysis views."""
from ._shared import (
    GEMINI_MODEL_FLASH,
    JsonResponse,
    PdfReader,
    ResumeUpload,
    docx,
    gemini_client,
    get_object_or_404,
    json,
    login_required,
    messages,
    os,
    redirect,
    render,
    traceback,
)


@login_required(login_url='login')
def resume_upload_view(request):
    """
    Handles resume upload, extracts text, and performs real-time AI analysis using Gemini.
    """
    analysis = None

    if request.method == 'POST':
        resume_file = request.FILES.get('resume')

        if not resume_file:
            messages.error(request, 'No file selected. Please choose your resume.')
            return redirect('resume_upload')

        # File type check
        ext = resume_file.name.lower().split('.')[-1]
        if ext not in ['pdf', 'doc', 'docx', 'png', 'jpg', 'jpeg']:
            messages.error(request, 'Unsupported format. Please upload PDF, DOCX, or Image (PNG, JPG).')
            return redirect('resume_upload')

        # Size check — 5 MB
        if resume_file.size > 5 * 1024 * 1024:
            messages.error(request, 'File too large. Maximum size is 5 MB.')
            return redirect('resume_upload')

        # --- TEXT EXTRACTION ---
        resume_text = ""
        try:
            if ext == 'pdf':
                reader = PdfReader(resume_file)
                for page in reader.pages:
                    text = page.extract_text()
                    if text:
                        resume_text += text + "\n"
            elif ext == 'docx':
                doc = docx.Document(resume_file)
                for para in doc.paragraphs:
                    resume_text += para.text + "\n"
            elif ext == 'doc':
                messages.error(request, 'The .doc format is outdated. Please save it as .docx or .pdf and try again.')
                return redirect('resume_upload')
        except Exception as e:
            messages.error(request, f"Error extracting text: {str(e)}")
            return redirect('resume_upload')

        # FALLBACK: If extraction failed (e.g. image-based PDF), use Gemini 1.5 Flash to extract text
        if not resume_text.strip():
            try:
                # Reset file pointer
                resume_file.seek(0)
                file_data = resume_file.read()

                if ext == 'pdf':
                    # Gemini 1.5 Flash can process PDF bytes directly for OCR
                    response = gemini_client.models.generate_content(
                        model=GEMINI_MODEL_FLASH,
                        contents=[
                            "Extract all text from this resume PDF. Maintain the structure and content accurately.",
                            {'mime_type': 'application/pdf', 'data': file_data}
                        ]
                    )
                    resume_text = response.text
                elif ext in ['png', 'jpg', 'jpeg']:
                    # Handle image formats
                    mime_type = 'image/png' if ext == 'png' else 'image/jpeg'
                    response = gemini_client.models.generate_content(
                        model=GEMINI_MODEL_FLASH,
                        contents=[
                            "Extract all text from this resume image. Maintain the structure and content accurately.",
                            {'mime_type': mime_type, 'data': file_data}
                        ]
                    )
                    resume_text = response.text

                # If still empty after AI attempt
                if not resume_text.strip():
                    messages.error(request, "Could not extract text from the resume. Please ensure the file is not corrupted or password-protected.")
                    return redirect('resume_upload')
            except Exception as ai_e:
                print(f"AI Fallback Error: {str(ai_e)}")
                messages.error(request, "Could not extract text from the resume. Please check the file format.")
                return redirect('resume_upload')


        # Save to database
        try:
            resume_file.seek(0)
            upload = ResumeUpload.objects.create(
                user=request.user,
                file=resume_file,
                original_filename=resume_file.name,
            )
        except Exception:
            traceback.print_exc()
            messages.error(request, "Resume upload failed. Please try again.")
            return redirect('resume_upload')


        # --- OPENAI ANALYSIS ---
        try:
            prompt = f"""
            Analyze the following resume text and provide a highly structured JSON response.
            IMPORTANT: This is a real-time analysis for the file: "{resume_file.name}".
            Be extremely specific to the content provided below. Do not use generic placeholders.

            Break down the resume into these specific sections:
            1. personal_info: (name, email, phone, location, linkedin, github)
            2. executive_summary: (A brief 2-3 sentence professional summary)
            3. qualifications: (array of objects with 'degree', 'institution', 'year', 'score')
            4. experience: (array of objects with 'role', 'company', 'duration', 'description')
            5. skills_assessment: {{
                "technical_skills": ["existing skills found"],
                "recommended_skills": ["skills they should learn for their target roles"]
            }}
            6. certifications: (array of strings)
            7. ats_metrics: {{
                "overall_score": 0-100,
                "breakdown": [
                    {{"label": "Skills Match", "score": 0-100}},
                    {{"label": "Experience", "score": 0-100}},
                    {{"label": "Education", "score": 0-100}},
                    {{"label": "Formatting", "score": 0-100}},
                    {{"label": "Keywords", "score": 0-100}}
                ],
                "missing_keywords": ["important keywords for ATS"]
            }}
            8. suggestions: ["detailed improvement tips"]
            9. recommended_roles: [{{"title": "string", "match": 0-100}}]

            Resume Text:
            {resume_text}

            Respond with valid JSON only.
            """

            response = gemini_client.models.generate_content(
                model=GEMINI_MODEL_FLASH,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "system_instruction": (
                        "You are a professional ATS resume reviewer. "
                        "Return valid JSON matching the requested structure. "
                        "Base all scores and recommendations on the actual resume content. "
                        "Do not invent personal information, experience, or qualifications."
                    ),
                },
            )

            res_content = response.text
            if not res_content:
                raise ValueError("Gemini returned an empty response")

            analysis_data = json.loads(res_content.strip())

            # Format for the template with safety checks
            ats = analysis_data.get('ats_metrics', {})
            skills_data = analysis_data.get('skills_assessment', {})
            overall_score = ats.get('overall_score') or 0

            analysis = {
                'personal_info': analysis_data.get('personal_info', {}),
                'summary': analysis_data.get('executive_summary', ''),
                'qualifications': analysis_data.get('qualifications', []),
                'experience': analysis_data.get('experience', []),
                'certifications': analysis_data.get('certifications', []),
                'overall_score': overall_score,
                'score_dash': round(float(overall_score) / 100 * 377, 1),
                'breakdown': ats.get('breakdown', []),
                'skills': skills_data.get('technical_skills', []),
                'recommended_skills': skills_data.get('recommended_skills', []),
                'missing_keywords': ats.get('missing_keywords', []),
                'suggestions': analysis_data.get('suggestions', []),
                'recommended_roles': analysis_data.get('recommended_roles', []),
            }

            # Save analysis to database for persistence
            upload.overall_score = analysis['overall_score']
            upload.analysis_json = analysis
            upload.save()

            messages.success(request, f'Resume "{resume_file.name}" analyzed successfully!')
        except Exception as e:
            print(f"AI ERROR: {str(e)}") # Log to server console
            traceback.print_exc()
            messages.error(request, f"AI Analysis failed: {str(e)}")
            analysis = None

    # Fetch recent uploads to show history
    recent_uploads = ResumeUpload.objects.filter(user=request.user).order_by('-uploaded_at')[:5]

    return render(request, 'preparation_ab/resume_analysis/resume_upload.html', {
        'user': request.user,
        'analysis': analysis,
        'recent_uploads': recent_uploads,
    })



@login_required(login_url='login')
def delete_resume(request, resume_id):
    """Deletes a specific resume upload via POST/AJAX."""
    print(f"DEBUG: Delete resume called for {resume_id}, method: {request.method}")
    if request.method == 'POST':
        try:
            resume = get_object_or_404(ResumeUpload, id=resume_id, user=request.user)
            filename = resume.original_filename

            # Delete the actual file from storage
            if resume.file and os.path.isfile(resume.file.path):
                try:
                    os.remove(resume.file.path)
                except Exception as e:
                    print(f"FILE DELETE ERROR: {str(e)}")

            resume.delete()

            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'success', 'message': f'Resume "{filename}" deleted.'})

            messages.success(request, f'Resume "{filename}" deleted successfully.')
        except Exception as e:
            print(f"DELETE ERROR: {str(e)}")
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            messages.error(request, f'Error deleting resume: {str(e)}')

    return redirect('resume_upload')



def get_mock_analysis():
    """Helper for fallback or development."""
    overall_score = 74
    return {
        'personal_info': {'name': 'John Doe', 'email': 'john@example.com'},
        'summary': 'Passionate software engineer with 3+ years of experience in web development.',
        'qualifications': [{'degree': 'B.Tech CS', 'institution': 'Example University', 'year': '2022'}],
        'experience': [{'role': 'Junior Developer', 'company': 'Tech Corp', 'duration': '2 years'}],
        'certifications': ['AWS Cloud Practitioner'],
        'overall_score': overall_score,
        'score_dash': round(overall_score / 100 * 314, 1),
        'breakdown': [
            {'label': 'Skills Match', 'score': 80},
            {'label': 'Experience',   'score': 70},
            {'label': 'Education',    'score': 90},
            {'label': 'Formatting',   'score': 65},
            {'label': 'Keywords',     'score': 60},
        ],
        'skills': ['Python', 'Django', 'SQL', 'REST APIs', 'Git', 'Linux'],
        'recommended_skills': ['Docker', 'AWS', 'CI/CD'],
        'missing_keywords': ['Docker', 'AWS', 'CI/CD', 'Kubernetes', 'Agile'],
        'suggestions': [
            'Add a concise professional summary at the top of your resume.',
            'Quantify achievements — use numbers and percentages wherever possible.',
            'Include Docker and cloud technologies to improve your ATS score.',
        ],
        'recommended_roles': [
            {'title': 'Backend Developer',        'match': 85},
            {'title': 'Full Stack Engineer',      'match': 78},
        ],
    }

