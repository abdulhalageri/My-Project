"""Coding tests views."""
from ._shared import (
    CodingProblem,
    CodingSubmission,
    CodingSubmissionUpdateForm,
    GEMINI_MODEL_FLASH,
    GEMINI_MODEL_PRO,
    JsonResponse,
    csrf_exempt,
    gemini_client,
    get_object_or_404,
    json,
    login_required,
    messages,
    redirect,
    render,
    time,
)


SUPPORTED_LANGUAGES = [
    {'id': 'python', 'name': 'Python', 'icon': 'devicon-plain:python', 'ext': '.py'},
    {'id': 'java', 'name': 'Java', 'icon': 'devicon-plain:java', 'ext': '.java'},
    {'id': 'c', 'name': 'C', 'icon': 'devicon-plain:c', 'ext': '.c'},
    {'id': 'cpp', 'name': 'C++', 'icon': 'devicon-plain:cplusplus', 'ext': '.cpp'},
    {'id': 'javascript', 'name': 'JavaScript', 'icon': 'devicon-plain:javascript', 'ext': '.js'},
    {'id': 'php', 'name': 'PHP', 'icon': 'devicon-plain:php', 'ext': '.php'},
    {'id': 'ruby', 'name': 'Ruby', 'icon': 'devicon-plain:ruby', 'ext': '.rb'},
    {'id': 'go', 'name': 'Go', 'icon': 'devicon-plain:go', 'ext': '.go'},
]



COMPANY_LIST = ['Infosys', 'TCS', 'Accenture', 'Wipro', 'Cognizant', 'HCL']



@login_required(login_url='login')
def coding_test_list(request):
    """Lists available coding problems grouped by company and difficulty."""
    problems = CodingProblem.objects.all()

    # Group by company
    company_filter = request.GET.get('company', 'All')
    difficulty_filter = request.GET.get('difficulty', 'All')

    if company_filter != 'All':
        problems = problems.filter(company_tag=company_filter)
    if difficulty_filter != 'All':
        problems = problems.filter(difficulty=difficulty_filter)

    # Get submission stats for current user
    user_submissions = CodingSubmission.objects.filter(user=request.user)
    solved_problem_ids = set(user_submissions.values_list('problem_id', flat=True))

    return render(request, 'preparation_ab/coding_tests/coding_test_list.html', {
        'problems': problems,
        'companies': COMPANY_LIST,
        'languages': SUPPORTED_LANGUAGES,
        'selected_company': company_filter,
        'selected_difficulty': difficulty_filter,
        'solved_ids': solved_problem_ids,
        'total_solved': len(solved_problem_ids),
        'total_problems': CodingProblem.objects.count(),
    })



@login_required(login_url='login')
def coding_test_session(request, problem_id):
    """The active coding IDE page."""
    problem = get_object_or_404(CodingProblem, id=problem_id)
    language = request.GET.get('lang', 'python')

    # Get language info
    lang_info = next((l for l in SUPPORTED_LANGUAGES if l['id'] == language), SUPPORTED_LANGUAGES[0])

    # Provide boilerplate code per language
    boilerplate = _get_boilerplate(language)

    total_time_seconds = problem.time_limit_minutes * 60

    return render(request, 'preparation_ab/coding_tests/coding_test_session.html', {
        'problem': problem,
        'language': language,
        'lang_info': lang_info,
        'languages': SUPPORTED_LANGUAGES,
        'boilerplate': boilerplate,
        'total_time_seconds': total_time_seconds,
    })



def _get_boilerplate(language):
    """Return starter code for each supported language."""
    templates = {
        'python': '# Write your solution below\ndef solve():\n    # Read input\n    n = int(input())\n    \n    # Your logic here\n    \n    # Print output\n    print(n)\n\nsolve()',
        'java': 'import java.util.Scanner;\n\npublic class Solution {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        int n = sc.nextInt();\n        \n        // Your logic here\n        \n        System.out.println(n);\n    }\n}',
        'c': '#include <stdio.h>\n\nint main() {\n    int n;\n    scanf("%d", &n);\n    \n    // Your logic here\n    \n    printf("%d\\n", n);\n    return 0;\n}',
        'cpp': '#include <iostream>\nusing namespace std;\n\nint main() {\n    int n;\n    cin >> n;\n    \n    // Your logic here\n    \n    cout << n << endl;\n    return 0;\n}',
        'javascript': '// Read input from stdin\nconst readline = require("readline");\nconst rl = readline.createInterface({ input: process.stdin });\n\nrl.on("line", (line) => {\n    const n = parseInt(line);\n    \n    // Your logic here\n    \n    console.log(n);\n});',
        'php': '<?php\n$n = intval(trim(fgets(STDIN)));\n\n// Your logic here\n\necho $n . "\\n";\n?>',
        'ruby': '# Read input\nn = gets.chomp.to_i\n\n# Your logic here\n\nputs n',
        'go': 'package main\n\nimport "fmt"\n\nfunc main() {\n    var n int\n    fmt.Scan(&n)\n    \n    // Your logic here\n    \n    fmt.Println(n)\n}',
    }
    return templates.get(language, '// Write your code here')



@csrf_exempt
@login_required(login_url='login')
def submit_coding_test(request):
    """Evaluate submitted code using OpenAI and return results."""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            problem_id = data.get('problem_id')
            language = data.get('language', 'python')
            code = data.get('code', '')
            if not isinstance(code, str) or not code.strip():
                return JsonResponse({
                    'status': 'error',
                    'message': 'Please write your code before submitting.'
                }, status=400)
            time_taken = data.get('time_taken_seconds', 0)

            problem = get_object_or_404(CodingProblem, id=problem_id)

            # --- GEMINI CODE EVALUATION ---
            test_cases_json = json.dumps(problem.test_cases) if problem.test_cases else "[]"

            prompt = f"""
            You are a senior technical interviewer and competitive programming judge.
            Evaluate the following code submission for the problem: "{problem.title}".

            **Problem Details:**
            Description: {problem.description}
            Sample Input: {problem.sample_input}
            Sample Output: {problem.sample_output}

            **Hidden Test Cases:**
            {test_cases_json}

            **Submission Info:**
            Language: {language}
            Time Taken: {time_taken} seconds

            **Submitted Code:**
            ```{language}
            {code}
            ```

            **Your Task:**
            1. Mentally execute the code against all test cases.
            2. Check for logic errors, time complexity issues, and language-specific best practices.
            3. Provide a constructive, professional review.
            4. If the solution is incorrect, identify the exact logical or syntax mistakes.
            5. Explain which test cases fail and why. Do not invent successful test results.
            6. Explain the mistakes in code_review, and provide the complete corrected solution in the separate corrected_code field. The corrected_code value must contain only executable {language} code, without Markdown fences.

            **Return a JSON object exactly in this format:**
            {{
                "test_cases_passed": <int: number of passed cases>,
                "total_test_cases": <int: total cases including sample>,
                "score": <int: 0-100 score>,
                "feedback": "Concise summary of performance",
                "strengths": ["list of what they did well"],
                "weaknesses": ["list of errors or inefficiencies"],
                "improvement_tips": ["actionable advice to improve"],
                "code_review": "Line-by-line or section-by-section analysis with code snippets if needed",
                "corrected_code": "Complete corrected executable code without Markdown fences",
                "time_complexity": "e.g., O(n log n)",
                "space_complexity": "e.g., O(n)"
            }}

            Ensure the response is strictly valid JSON.
            """

            try:
                for attempt in range(3):
                    try:
                        response = gemini_client.models.generate_content(
                            model=GEMINI_MODEL_FLASH,
                            contents=prompt,
                            config={
                                "response_mime_type": "application/json",
                                "system_instruction": (
                                    "You are a competitive programming judge. "
                                    "Evaluate the submitted code carefully. "
                                    "Return valid JSON only. "
                                    "Do not award points for blank or incorrect solutions. "
                                    "Explain specific mistakes and suggest corrected code."
                                ),
                            },
                        )
                        break
                    except Exception as e:
                        error_text = str(e)
                        is_temporary = (
                            "503" in error_text
                            or "UNAVAILABLE" in error_text
                            or "429" in error_text
                            or "RESOURCE_EXHAUSTED" in error_text
                        )

                        if not is_temporary or attempt == 2:
                            raise

                        time.sleep(2 * (attempt + 1))

                res_content = response.text
                if not res_content:
                    raise ValueError("Gemini returned an empty response")
                ai_data = json.loads(res_content, strict=False)

                submission = CodingSubmission.objects.create(
                    user=request.user,
                    problem=problem,
                    language=language,
                    code=code,
                    score=ai_data.get('score', 0),
                    test_cases_passed=ai_data.get('test_cases_passed', 0),
                    total_test_cases=ai_data.get('total_test_cases', 0),
                    time_taken_seconds=time_taken,
                    ai_feedback=ai_data.get('feedback', '') + "\n\n" + ai_data.get('code_review', ''),
                    corrected_code=ai_data.get('corrected_code', ''),
                    strengths=ai_data.get('strengths', []),
                    weaknesses=ai_data.get('weaknesses', []),
                    improvement_tips=ai_data.get('improvement_tips', []),
                )

                return JsonResponse({
                    'status': 'success',
                    'submission_id': submission.id,
                })
            except Exception as e:
                # Fallback: save submission with basic evaluation
                submission = CodingSubmission.objects.create(
                    user=request.user,
                    problem=problem,
                    language=language,
                    code=code,
                    score=0,
                    time_taken_seconds=time_taken,
                    evaluation_status='pending',
                    ai_feedback=f"AI evaluation temporarily unavailable. Error: {str(e)}",
                    strengths=["Code was submitted successfully"],
                    weaknesses=["Could not perform full AI analysis"],
                    improvement_tips=["Try submitting again later for detailed feedback"],
                )
                return JsonResponse({
                    'status': 'success',
                    'submission_id': submission.id,
                })

        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=405)



@login_required(login_url='login')
def coding_test_result(request, submission_id):
    """Display score, AI insights, and code review."""
    submission = get_object_or_404(CodingSubmission, id=submission_id, user=request.user)
    return render(request, 'preparation_ab/coding_tests/coding_test_result.html', {'submission': submission})



@login_required(login_url='login')
def coding_test_history(request):
    """Lists past coding submissions."""
    submissions = CodingSubmission.objects.filter(user=request.user).order_by('-submitted_at')

    # Calculate aggregate stats
    total = submissions.count()
    avg_score = 0
    if total > 0:
        avg_score = round(sum(s.score for s in submissions) / total)

    # Language breakdown
    lang_stats = {}
    for s in submissions:
        if s.language not in lang_stats:
            lang_stats[s.language] = {'count': 0, 'total_score': 0}
        lang_stats[s.language]['count'] += 1
        lang_stats[s.language]['total_score'] += s.score

    for lang in lang_stats:
        lang_stats[lang]['avg_score'] = round(lang_stats[lang]['total_score'] / lang_stats[lang]['count'])

    return render(request, 'preparation_ab/coding_tests/coding_test_history.html', {
        'submissions': submissions,
        'total_submissions': total,
        'avg_score': avg_score,
        'lang_stats': lang_stats,
    })



@login_required(login_url='login')
def generate_ai_coding_problem(request):
    """
    Generate a new coding problem for a specific company using OpenAI.
    """
    company = request.GET.get('company', 'TCS')
    difficulty = request.GET.get('difficulty', 'Basic')

    try:
        existing_titles = list(
            CodingProblem.objects.values_list('title', flat=True).distinct()[:100]
        )

        prompt = f"""
        Generate a professional coding interview problem for the company: "{company}".
        Difficulty level: {difficulty}.

        The problem must be unique and appropriate for {company}.
        Do NOT generate any of these existing questions: {existing_titles}
        Choose a different problem title, concept, and solution approach.
        Respond ONLY with a valid JSON object containing:
        {{
            "title": "Problem Title",
            "description": "Detailed description with input/output examples",
            "difficulty": "{difficulty}",
            "sample_input": "string",
            "sample_output": "string",
            "test_cases": [
                {{"input": "string", "expected_output": "string"}},
                {{"input": "string", "expected_output": "string"}}
            ],
            "time_limit_minutes": 30
        }}
        """

        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL_PRO,
            contents=prompt,
            config={'response_mime_type': 'application/json'}
        )

        data = json.loads(response.text)
        if CodingProblem.objects.filter(title__iexact=data['title'].strip()).exists():
            messages.warning(
                request,
                "AI generated a duplicate question. Please try again."
            )
            return redirect('coding_test_list')

        # Save to DB
        problem = CodingProblem.objects.create(
            title=data['title'],
            description=data['description'],
            difficulty=data['difficulty'],
            company_tag=company,
            sample_input=data['sample_input'],
            sample_output=data['sample_output'],
            test_cases=data['test_cases'],
            time_limit_minutes=data.get('time_limit_minutes', 30)
        )
        messages.success(request, f"New {difficulty} problem for {company} has been generated by AI!")
        return redirect('coding_test_list')

    except Exception as e:
        messages.error(request, f"AI Generation failed: {str(e)}")
        return redirect('coding_test_list')



@login_required(login_url='login')
def delete_coding_submission(request, submission_id):
    """Delete a coding submission record."""
    print(f"DEBUG: Delete coding submission called for {submission_id}, method: {request.method}")
    if request.method == 'POST':
        try:
            submission = get_object_or_404(CodingSubmission, id=submission_id, user=request.user)
            submission.delete()
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'success', 'message': 'Coding submission deleted.'})
            messages.success(request, 'Coding submission deleted successfully.')
        except Exception as e:
            print(f"DELETE CODING ERROR: {str(e)}")
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
            messages.error(request, f'Error deleting submission: {str(e)}')
    return redirect('coding_test_history')



@login_required(login_url='login')
def create_coding_submission(request):
    """Manually add a coding submission record."""
    if request.method == 'POST':
        form = CodingSubmissionUpdateForm(request.POST)
        if form.is_valid():
            submission = form.save(commit=False)
            submission.user = request.user
            # For manual entry, we might need a default problem or handle it differently
            # For now, let's just pick the first problem or allow choosing one
            submission.problem = CodingProblem.objects.first()
            submission.save()
            messages.success(request, 'Manual coding submission added.')
            return redirect('coding_test_history')
    else:
        form = CodingSubmissionUpdateForm(initial={'title': f"Manual Solution"})
    return render(request, 'preparation_ab/coding_tests/coding_test_edit.html', {'form': form, 'title': 'Add Manual Submission'})



@login_required(login_url='login')
def update_coding_submission(request, submission_id):
    """Update an existing coding submission."""
    submission = get_object_or_404(CodingSubmission, id=submission_id, user=request.user)
    if request.method == 'POST':
        form = CodingSubmissionUpdateForm(request.POST, instance=submission)
        if form.is_valid():
            form.save()
            messages.success(request, 'Coding submission updated.')
            return redirect('coding_test_history')
    else:
        form = CodingSubmissionUpdateForm(instance=submission)
    return render(request, 'preparation_ab/coding_tests/coding_test_edit.html', {'form': form, 'title': 'Edit Coding Submission'})

