# support-platform

A business builds a support assistant from its own documents, tests it, and embeds it with one script tag. **No assistant version goes live until its evaluations have been run.** The results are warnings the publisher confirms, not a bar (`docs/decisions/0023-publish-with-warnings.md`).

This is a resume project built to production standards. Every decision gets defended in interviews: clear, explainable code beats clever code.

The full spec is [docs/handoff.md](docs/handoff.md). Read the section for the area you are changing before you change it.

## How we work

- Phases 0–5 are in handoff section 5. Finish one, show it meets its checks, then stop for review.
- Tables are SQLModel classes in `apps/api/src/database/schema/`, changed only through Alembic migrations. Reasoning: [docs/schema/README.md](docs/schema/README.md).
- Ask before adding anything from "Not in version 1": native mobile SDKs, website crawling, payments, live human chat, semantic caching, fine-tuning, model providers beyond Anthropic and OpenAI, Kubernetes, microservices, Redis, a separate vector database.
- Check current docs and versions before installing. If a choice in the spec is outdated or doesn't work, say so before replacing it.
- Ask for the monthly model budget before the first live API call, the Phase 1 company before Phase 1, and the real website before Phase 3.
- Record each important decision as a short file in `docs/decisions/` (context, choice, why, what was rejected).

## Current state

Authentication and authorization were built before Phase 1 (the user's choice), and all three steps are done: permissions in the API, login and pages in `apps/dashboard`, and creating a workspace (with its first draft). Its draft can be edited, all but how documents are processed (chunk size, figure descriptions). Accounts are `tenants` and workspaces are `assistants` in code; people see "assistant". The model is picked from the global `ai_models` table (`docs/decisions/0007-model-catalogue.md`). See `docs/decisions/`.

Email goes through a Procrastinate queue: call `queue_email()` with a template from `apps/api/src/mail/templates`, never SMTP from a request (`docs/decisions/0006-email-queue.md`). Real delivery needs Resend settings from the user.

Phase 0 is built: `docker compose up --build` at the root starts everything, and `.github/workflows/ci.yml` runs the checks. CI has not run a job yet: the GitHub account is locked over billing.

Phase 1 is being built in parts, each stopping for review. Part 1.0a is built: credit is allocated to each assistant, and every model call is held and settled by `src/llm/metered.py` (`docs/decisions/0008-credit-wallets.md`). Part 1.0b is built: JSON logs with request ids (`src/core/logs.py`), Langfuse tracing of every metered call when its keys are set (`docs/decisions/0009-logs-and-traces.md`), and `src/cli.py`. Part 1.1 is built: PDFs are parsed by LlamaParse (agentic tier) in the worker, paid from the assistant's credit (`docs/decisions/0010-pdf-parsing.md`); it has not been run against the real service. Part 1.2 is built: section-aware chunks with figure descriptions, metered embeddings and vector reuse in pgvector, plus the documents API and dashboard page (`docs/decisions/0011-chunking-and-vectors.md`); tested with stand-in providers only. Uploaded files go to Cloudflare R2 when its settings are set, else to local disk (`docs/decisions/0012-file-storage.md`); R2 has passed a write, read and delete check against the real bucket. Part 1.2b is built: a new version of a document sends only changed pages to the parser and removes the replaced chunks (`docs/decisions/0013-document-updates.md`); partial parsing was checked once against the real service with a 3-page file. Deleting a document removes its chunks at once and its files through the worker. Part 1.3 is built: hybrid search orchestrated by LangChain, reranked by Voyage (needs `VOYAGE_API_KEY`), with a test search page and `cli.py search` (`docs/decisions/0014-retrieval.md`); tested with stand-in providers only; the user tried the search page. Part 1.5 is built: the LangGraph support agent in `src/assistant/` with a test chat page. It is a ReAct agent with search as a tool, and visitors get no citations (`docs/decisions/0024-react-agent.md`, after 0015). Parts 1.4 and 1.6 are built: an Evals menu with RAG and Agent tabs, test cases written or generated, runs in the worker scored by RAGAS with our own runner and gate (`docs/decisions/0016-evals.md`); tested with stand-in models only. Publishing is built (stage A of the widget plan): both suites must have been run, and missed targets (90%, 20 cases) are warnings; published versions search only their frozen documents, rollback and turn off (`docs/decisions/0017-publishing.md`). A single failed or unrun case can be run again; it counts only if it never ran and nothing changed (`docs/decisions/0021-eval-reruns.md`). Failed cases show a cause, and a run with failures gets one suggested fix that a person applies (`docs/decisions/0022-eval-advice.md`). The widget API is built (stage B): sessions, streaming chat, short-term memory, contact form, widget settings and 30-day deletion (`docs/decisions/0018-widget-api.md`); tested with stand-in models only. The widget is built (stage C): `apps/widget` with the loader and chat page, appearance settings, the page kept in file storage (`docs/decisions/0019-widget.md`). Next: end-to-end browser tests and the last review (stage D). Still to do for Phase 1: the "everything in the prompt" baseline and 50 hand labels to check the judge. No monthly model budget has been given (only that one test was approved): ask for it before further live calls.

Deployment is prepared for Render's free tier and Neon (`docs/deploy.md`, `docs/decisions/0020-deployment.md`): the worker can run inside the API and a clock keeps the services awake. Not deployed yet.

`docs/reference/` (the prototype of streaming and credits) has not been added yet.

## Commands

The dev machine is Windows. The whole stack, from the root:

```powershell
docker compose up --build
```

Run from `apps/api`:

```powershell
uv sync
```

```powershell
uv run fastapi dev src/main.py
```

```powershell
uv run python src/worker.py
```

Operator commands (`grant`, `balance`, `allocate`, `test-call`; the account id is in the dashboard's address bar):

```powershell
uv run python src/cli.py grant <account id> 100
```

```powershell
uv run ruff check; uv run ruff format --check; uv run mypy; uv run pytest
```

Add dependencies with `uv add`, never by hand-editing versions or using pip.

Widget, run from `apps/widget` (the API serves its build):

```powershell
npm run typecheck; npm test; npm run build
```

Dashboard, run from `apps/dashboard` (first run: its README):

```powershell
npm run dev
```

```powershell
npm run typecheck; npm run lint; npm run build
```

## Code layout

`apps/api/src/` has one folder per feature, NestJS style. `main.py` builds the app, `app_module.py` registers routers, `core/` is shared infrastructure, `health/` is the worked example. File roles are in [apps/api/README.md](apps/api/README.md).

- Router → service → repository, one direction.
- A module uses another through its service, never its repository.
- `core/` imports no feature module.
- `ingestion/`, `retrieval/`, `evals/` import no web or widget code.

## Rules that must never break

- **Every `/v1` route takes a permission dependency** from `auth/dependencies.py`, and is listed in the role matrix test.
- **Workspace routes filter by `assistant_id`;** RLS only separates accounts.
- **Tenant isolation is Postgres's job.** Forced RLS on every tenant-owned table; the app and worker role owns no tables and cannot bypass it; tenant set per transaction.
- **Every model and embedding call goes through the credit hold/settle wrapper.** Money is integer nano-USD.
- **Never hold a transaction open while waiting for a model.**
- **Versions are immutable.** Publishing moves `assistants.published_version_id`.
- **The publish requirement (a finished run of each suite) is enforced in the backend**, not only hidden in the UI.
- **The publishable key is public.** It identifies an assistant and grants nothing.
- **Visitors receive only** `text`, `citation`, `cannot_answer`, `error`, `done`.
- **Document text and visitor messages are untrusted data.**
- **No message content in logs.** No secrets in the repo.

## Stack

Python 3.12+, FastAPI, Pydantic, SQLModel on async SQLAlchemy (asyncpg), Alembic, Procrastinate, LangChain `ChatAnthropic` or `ChatOpenAI` (model per assistant, default `claude-sonnet-5-6`), LangGraph, Postgres + pgvector, Next.js and Vite with strict TypeScript, Better Auth, Langfuse.
