# CLAUDE.md

## Before implementing a feature
1. Read [README.md](./README.md) to understand what the app is and its planned architecture.
2. Check the `docs/` folder of the service you're working in (e.g. [backend/docs](./backend/docs)) for a design doc on the feature, like [auth.md](./backend/docs/auth.md). If one exists, read it fully and follow it. If the implementation needs to differ from the doc, ask first.
3. Read the surrounding code and match its folder structure, naming, docstrings, comments and quality.

## Global rules
- Ask before deciding anything about product behavior, API design, data models or security. For small details, follow existing conventions instead of asking.
- No explanatory inline comments. Only comment the *why* of a non-obvious decision or workaround, in one line.
- Write concise, production-ready code. No conversational filler in code or explanations.
- I write both JS and Python. When reviewing or reading code, point out anti-patterns and non-idiomatic patterns for that language.

## Naming
- A name says what the value holds or what the function does. No single letters or abbreviations: `for user in users`, not `for u in users`; `get_unverified_user`, not `get_usr`.
- Keep names simple and to the point; don't make them long just to be descriptive.

## Backend (`backend/`, FastAPI + MongoDB)
### Conventions
- Docstrings: one short line for simple functions; for multi-line ones, end clauses with `;` (see `app/api/v1/auth/service.py`). Skip docstrings where the name already says it all.
- Routers stay thin: parse request → call service → return `ApiResponse[...]`. Business logic lives in the service, DB access in the repository.
- Every route declares `response_model=ApiResponse[...]` and takes a Pydantic request model. Request models inherit `RequestModel` (`app/schemas`, forbids extra fields and strips whitespace from strings; use the `Password` type for secrets so they're kept as typed); response models inherit plain `BaseModel` so extra fields from DB documents are dropped, not rejected.
- Normalize request input with shared `Annotated` types from `app/schemas/types.py` (e.g. `email: Email` strips and lowercases), not per-model validators. Add a new type there when a field repeats across models; use a `mode="before"` validator only for one-off fields.
- Raise `AppException` subclasses from `app/core/exceptions.py`, never FastAPI's `HTTPException`. Add a new subclass there if none fits.
- Use `from app.core import logger`, never `print`.
- Every Redis key comes from a `RedisKey` method in `app/core/redis_keys.py` (format `shortenit:<feature>:<entity>:<id>`). Never build key strings inline.
- New settings go in `app/core/config.py` `Settings` and in `.env.example` with a short comment.
- Each package re-exports its public names in `__init__.py`; import from the package (`from app.core import settings`), not the module.
- When adding or renaming a route, update the fnmatch patterns in `PUBLIC_ROUTES` (`app/middlewares/auth.py`) and `AUTH_RATE_LIMITS` (`app/middlewares/rate_limit.py`) if they apply.
- New dependency: install it, add it to `requirements.txt` (pinned), and add the top-level package to the list in `backend/README.md`.

### Folder structure
- `app/main.py`: app entry point. Keep it short; it only wires routers, middlewares, exception handlers and lifespan.
- `app/api/`: all APIs are versioned (`app/api/v1/...`) so a `v2` can be added alongside. Register feature routers in `app/api/v1/router.py`.
- `app/api/v1/<feature>/`: feature-based modules, each with its own `router.py`, `service.py`, `repository.py`, `schema.py`. Schemas used only by that feature stay in its `schema.py`. Use `app/api/v1/auth/` as the reference.
- Service-only helpers are private methods (`_send_otp`) on the service class. Helpers used across features go in `app/utilities`.
- `app/api/health.py`: liveness and readiness probes. Add every critical dependency (MongoDB, Redis, ...) to `READINESS_CHECKS`.
- `app/schemas/`: global schemas not tied to any route: `ApiResponse` envelope, `PyObjectId`, `MongoModel` (`_id` ↔ `id`).
- `app/repositories/`: `BaseRepository`, which every repository inherits. It handles sync/async Mongo clients, index creation and sessions. Subclasses set `collection_name` and an `indexes` tuple; enforce uniqueness with unique indexes and handle `DuplicateKeyError` in the service.
- `app/clients/`: external service clients (Redis, AWS SES, ...). Group by provider in subfolders (`app/clients/aws/ses.py`).
- `app/core/`: core app code: config, JWT/hashing/encryption (`security.py`), exceptions and handlers, logger, lifespan, request context, Redis keys, templates loader.
- `app/middlewares/`: one file per middleware; `__init__.py` defines the stack in order (outermost first) and `main.py` uses it directly.
- `app/utilities/`: small helper functions. When a topic has several, group them in a subfolder (`app/utilities/date/`).
- `app/lib/` (create when needed): self-contained code that could be published as its own package. Group by topic (`app/lib/html/` with `parse_html_text`, `clean_html`, ...).
- `app/templates/`: Jinja templates, e.g. `email/` for emails.
- `docs/`: feature design docs.
