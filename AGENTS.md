# Repository Guidelines

## Project Structure & Module Organization

FantAgent is a Python web application with a FastAPI backend and browser dashboard. Core code is under `app/`: services live in `app/services/`, database access and SQL migrations in `app/database/`, HTTP routes in `app/web/`, and frontend assets in `app/web/static/`. CLI entry points and local orchestration are in the repository root, including `fantagent.py`. SQL migrations are applied in filename order; add new schema changes under `app/database/migrations/`.

## Build, Test, and Development Commands

Use the project virtual environment:

```bash
.venv/bin/python -m app.database.migrate
.venv/bin/python fantagent.py web --host 0.0.0.0 --port 8000
python3 -m py_compile app/web/main.py app/services/*.py
node --check app/web/static/app.js
```

The first command applies pending migrations; the second starts the local dashboard. Run syntax checks after backend or frontend edits. If dependencies are missing, install them into `.venv` according to the project dependency files.

## Coding Style & Naming Conventions

Use 4-space indentation in Python and clear `snake_case` names for modules, functions, and variables. Keep FastAPI route handlers thin and put domain/database logic in services. Use descriptive migration names such as `034_feature_name.sql`. Frontend JavaScript uses compact existing conventions; preserve HTML escaping and existing API helpers when adding UI behavior.

## Testing Guidelines

No dedicated `tests/` directory is currently present. At minimum, run Python compilation, `node --check`, migration checks, and targeted HTTP smoke tests for changed endpoints. For authentication or authorization changes, verify unauthenticated, Basic, Premium, and admin behavior, including suspended-session handling.

## Commit & Pull Request Guidelines

Write imperative, focused commit subjects, for example `Add admin activity analytics`. Pull requests should describe behavior changes, database migrations, security implications, and verification commands. Include screenshots for dashboard/UI changes and note any required environment variables or migration steps.

## Security & Configuration Tips

Never commit `.env`, passwords, session secrets, SMTP credentials, or tokens. `AUTH_SECRET` must be configured explicitly. Keep admin endpoints protected server-side; hiding navigation links is not an authorization control. Analytics should avoid passwords, tokens, query strings, and IP addresses, and retain only the minimum operational data needed.
