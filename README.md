# PlacementHub

Django placement preparation portal.

## Structure
- `portal_ui/`: settings, root URLs, WSGI/ASGI.
- `preparation_ab/views/`: feature modules; `__init__.py` exports existing URL callbacks; `_shared.py` retains original client/model initialization.
- `preparation_ab/templates/preparation_ab/`: feature-specific templates.
- `preparation_ab/models.py`, `migrations/`: unchanged database schema and migration history.
- `preparation_ab/management/commands/`: assessment, coding and interview seed commands.
- `preparation_ab/onnx_detector.py`: object detection implementation.
- `static/css/`, `static/js/`: extracted template-independent assets. Dynamic scripts remain in templates.
- `scripts/archive/`: historical scripts and model list; do not run archived scripts.
- `ai_models/`: restore original model binaries here.

## Local Windows setup
Keep the original project as a backup. Extract into a separate directory. Restore your private `.env`, local database (if desired), media and model binaries from the original project; do not commit private files. Create a fresh virtual environment using your working Python version and install `requirements.txt`, or use the original environment's Python by absolute path. Run `manage.py check` before starting the server. Do not run seed commands unless you intend to modify the database. No new migrations are intended.

## Validation and limitations
All 39 original view functions were compared structurally with the refactored versions (only template path literals changed). All Python files compile. Static global-name checks were performed on view modules. Django is not installed in the validation environment; runtime checks, browser tests, AI services and proctoring were not executed. Existing URLs, settings, requirements, migrations and models are preserved. No GitHub or Render changes were made. Keep original project and test locally before replacing or deploying.
