# PlacementHub

AI-powered placement preparation portal built with Django, designed for students and fresh graduates preparing for IT careers.

## Features

- Student registration, login and profile management
- Responsive Emerald and White interface
- Aptitude and technical assessments
- Multi-language coding practice
- AI-powered resume analysis
- Personalized career recommendations
- HR and Technical mock interviews
- 32 language-specific interview options
- 3,900 beginner-level interview questions
- Gemini AI question-wise answer evaluation
- Correct, partial, incorrect and unanswered answer analysis
- Interview camera monitoring and session recording
- Interview and coding history
- Skills autocomplete
- Authentication and private media protection
- Duplicate interview record protection

## Interview Question Bank

| Category | Questions |
|---|---:|
| Language-specific questions | 3200 |
| Common technical questions | 500 |
| HR questions | 200 |
| Total | 3900 |

Language-specific interviews contain six language questions and four common technical questions. HR and General Technical interviews contain ten questions.

Questions are selected from the active question bank. Old questions can be deactivated without deleting previous interview records.

## Technology Stack

- Python and Django
- HTML, CSS and JavaScript
- Tailwind CSS
- Google Gemini AI
- ONNX Runtime
- MediaPipe
- CodeMirror
- SQLite for local development
- WhiteNoise
- FFmpeg

## Project Structure

- portal_ui/ - Django configuration
- preparation_ab/ - Application backend
- preparation_ab/views/ - Feature-specific views
- preparation_ab/models.py - Database models
- preparation_ab/migrations/ - Database migrations
- preparation_ab/question_bank/ - Interview questions
- preparation_ab/management/commands/ - Database seed commands
- preparation_ab/templates/ - Module templates
- templates/ - Shared layout, navbar and footer
- static/css/ - Stylesheets
- static/js/ - JavaScript files
- ai_models/ - Interview monitoring model

## Windows Local Setup

Create a virtual environment:

```powershell
python -m venv venv
```

Install dependencies:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create the local environment configuration:

```powershell
Copy-Item .env.example .env
```

Configure the required environment variables privately.
Never upload or share the .env file.

Install FFmpeg and ensure it is available on PATH.

Run database migrations:

```powershell
.\venv\Scripts\python.exe manage.py migrate
```

Initialize assessment and interview questions:

```powershell
.\venv\Scripts\python.exe manage.py seed_assessments
.\venv\Scripts\python.exe manage.py seed_interview_questions
```

Review seed commands and back up existing databases before running them.

Run the Django system check:

```powershell
.\venv\Scripts\python.exe manage.py check
```

Start the development server:

```powershell
.\venv\Scripts\python.exe manage.py runserver 8001
```

Open http://127.0.0.1:8001 in your browser.

## CSS Development

Install Node.js dependencies:

```powershell
npm.cmd ci
```

Build optimized stylesheets:

```powershell
npm.cmd run build:css
```

Generated CSS files are included in the project.

## Deployment

- Set DJANGO_DEBUG=False.
- Configure a strong DJANGO_SECRET_KEY.
- Configure allowed hosts and database credentials.
- Configure required AI API keys.
- Apply database migrations.
- Initialize the required question banks.
- Run collectstatic.
- Use HTTPS and a production application server.
- Configure persistent database and media storage.
- Keep private files and credentials out of version control.

## Important Limitations

- AI-generated scores and feedback are estimates.
- Coding evaluation is not independently verified code execution.
- Interview evaluation depends on captured speech and AI availability.
- Speech recognition may occasionally capture incorrect words.
- Client-side interview monitoring is not tamper-proof.
- Full automated testing, security auditing and production mobile testing remain outstanding.

## Developer

Abdul H

PlacementHub - Prepare. Practice. Get Placed.
## License

PlacementHub is licensed under the GNU Affero General Public
License v3.0 (AGPL-3.0). See the LICENSE file for details.

The interview proctoring module uses the Ultralytics YOLOv8n
ONNX model, licensed under AGPL-3.0.

- Model developer: Ultralytics
- Model source: https://github.com/ultralytics/ultralytics
- License: https://www.ultralytics.com/license
- Project source: https://github.com/abdulhalageri/My-Project

Private credentials, student records and uploaded media
are not part of the public source code.
