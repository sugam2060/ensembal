# Handoff: embeddable support assistant platform

## 0. Where the project stands (27 December 2026)

Read this first. Sections 1–7 are the spec; this section is the progress against it. Update it at the end of a session.

### Next step

0. **Deploy** by following [deploy.md](deploy.md). The code is on GitHub and the Neon database is set up; nothing has run on Render yet.
1. **Stage D of publishing and the widget:** browser tests with the host page on another origin (blocked website, hostile styles, keyboard only, screen reader), then a last review. Until then the Phase 3 check is not met.
2. **Try it with real models:** publish an assistant and chat on a website. Nothing in the widget path has run against a real model.
3. **Finish Phase 1:** the "everything in the prompt" baseline, an eval report on a real company's documents, and 50 hand labels to check the judge.

Ask me for the monthly model budget before making any live call yourself. No budget has been given.

### Phases

| Phase | State |
|---|---|
| 0: Skeleton | Built. CI has not passed yet: GitHub did not start its jobs (account billing lock). |
| 1: One good assistant | Ingestion, retrieval, the support agent and evals are built. The baseline, the report on real documents and the hand labels are not done. |
| 2: Tenants and credits | Built, with tests for forced RLS and 50 parallel holds. |
| 3: Widget | Built. The end-to-end browser tests and the accessibility check are not done. |
| 4: Dashboard | Mostly built. There is no page for reading visitors' conversations. |
| 5: Launch | Prepared for Render and Neon ([0020](decisions/0020-deployment.md)); not deployed. Backups, alerts and the load test are not started. |

### Built

| Area | State |
|---|---|
| Login and accounts | Better Auth (email and password, Google), organizations, owner/admin/member, per-assistant editor/viewer, invitations. A Google sign-in has not been confirmed since the signing key fix. |
| Assistants | Create and edit, a model from the catalogue ([0007](decisions/0007-model-catalogue.md)), appearance of the widget. How documents are processed is set at creation only. |
| Credits | Allocated to each assistant, held and settled around every model call ([0008](decisions/0008-credit-wallets.md)). |
| Documents | PDF only. Parsed by LlamaParse, section-aware chunks with figure descriptions, changed pages only on a new version ([0010](decisions/0010-pdf-parsing.md), [0011](decisions/0011-chunking-and-vectors.md), [0013](decisions/0013-document-updates.md)). Files in Cloudflare R2 ([0012](decisions/0012-file-storage.md)). |
| Retrieval and agent | Hybrid search reranked by Voyage, a LangGraph ReAct agent with refusals, test search and test chat pages ([0014](decisions/0014-retrieval.md), [0015](decisions/0015-support-agent.md), [0024](decisions/0024-react-agent.md)). |
| Evals | RAG and agent suites, generated or written cases, runs in the worker ([0016](decisions/0016-evals.md)). |
| Publishing | Both suites at 90% with 20 or more approved cases each. Rollback and turn off ([0017](decisions/0017-publishing.md)). |
| Widget | Sessions, streaming chat, short-term memory, contact form, limits, 30-day deletion ([0018](decisions/0018-widget-api.md)); loader and chat page in `apps/widget` ([0019](decisions/0019-widget.md)). How to embed it: [apps/widget/README.md](../apps/widget/README.md). |

### Where the code is

Branch `feat/auth-permissions`, latest feature commit `d46ceda`. `main` is pushed to GitHub (`sugam2060/ensembal`, public).

At that commit: 659 API tests and 26 widget tests passed, with ruff, mypy and the dashboard and widget type checks.

### What has and has not met a real service

- **Has:** evals and the test search page (run by me), partial parsing of a 3-page file, a write, read and delete against the R2 bucket, email through Resend.
- **Has not:** the widget with a real model, including streaming, memory and summaries; a full document parse; the widget page in R2; Docker with the finished widget (the image was built once, before the last fixes).
- The answering prompt changed for conversation history and greetings. Run the agent evals again; old runs are not marked as out of date.

### Running it from source (Windows)

- Three processes: the API, the dashboard and **the worker** (`uv run python src/worker.py` in `apps/api`). Without the worker no email is sent, and no document or eval run is processed. Restart it after changing code it runs.
- Build the widget first (`npm ci`, then `npm run build` in `apps/widget`); the API serves the build.
- Postgres and Mailpit: `docker compose -f infra/docker-compose.yml up -d --wait`. My local database is at migration `0017`. Or run everything with `docker compose up -d --build`; both use ports 3000 and 8000.
- **Email is real**, from source and in Docker: my `.env` files point at Resend. Do not register or invite made-up addresses; bounces hurt my domain. Tests never send real mail, but they use the same database server (database `support_test`). Do not run two test runs at once.
- Use `127.0.0.1`, not `localhost`, in database and SMTP settings: on this machine `localhost` adds about 2 seconds per connection.
- Do not read `.env` files. Settings are listed in the `.env.example` files.
- Do not run `npm run build` while the dashboard dev server is running; it can break the dev server's generated types and routes.
- Docker reads the root `.env`, not `apps/dashboard/.env.local`. **Keep `BETTER_AUTH_SECRET` the same** in both: the signing key in `auth.jwks` is encrypted with it. After a change, sign-in fails until the key is deleted (`delete from auth.jwks`, then restart the API and dashboard).

### Known gaps

- Publishing needs 20 approved cases in each suite; my test assistant did not have them yet.
- Voyage's free limit (3 requests a minute) will not survive real visitors.
- A refusal can show for a moment in the widget: text streams before it is known that the model will refuse.
- Contact-form emails and questions are not covered by the 30-day deletion.
- The cap on replies being written is per API process.
- Behind a proxy the API needs `--proxy-headers` with a trusted proxy, or all visitors share one rate limit.
- Sign-up and password emails are limited per IP address, not per recipient. The limit on invitations to one address is shared by all organizations.
- Email links point to `localhost:3000` until the app is deployed. "Sent" means the mail server accepted the email; bounces are not tracked.
- If profile photos are ever shown to other users, restrict the image address to Google's host.

## 1. What we are building

A platform where a business creates a support assistant from its own documents, tests it, and embeds it in its website with one script tag.

**What makes it different:** no assistant version goes live until it passes an evaluation run. When there is a trade-off, protect this feature over any other.

**Purpose:** a resume project built to production standards. I have to defend every decision in interviews, so clear, explainable code beats clever code.

### The three users

| User | What they do |
|---|---|
| Tenant admin | Uploads documents, writes instructions, runs evals, publishes, reads conversations |
| Visitor | Asks questions in the widget on the tenant's website, without an account |
| Platform operator (me) | Grants credits, watches cost and errors |

### Version 1 is done when

1. A new tenant can go from sign-up to a working widget on a different domain without my help.
2. Publishing is blocked when evals fail, and an admin can roll back to an earlier version.
3. Automated tests show that one tenant cannot read another tenant's data.
4. A tenant cannot spend more than its credits, including under parallel requests.
5. It runs on one real website, with measured accuracy, latency and cost per conversation.

### Not in version 1

Native mobile SDKs, website crawling, payments, live human chat, semantic caching, fine-tuning, model providers beyond Anthropic and OpenAI (added in decision 0007), Kubernetes, microservices, Redis, a separate vector database. Do not add these without asking me.

## 2. Architecture

```
Host website                    widget.<domain>              app.<domain>
  loader.js ──creates iframe──▶  FastAPI: /embed, /v1/widget   Next.js dashboard
                                      │                              │ JWT
                                      ▼                              ▼
                                 ┌──────── FastAPI (one codebase) ────────┐
                                 │                                        │
                              Postgres + pgvector                  Worker process
                              (data, vectors, job queue)        (ingestion, eval runs)
                                      │
                              Object storage (uploaded files)
```

| Part | Choice | Why |
|---|---|---|
| Backend and worker | Python 3.12+, FastAPI, Pydantic, SQLAlchemy async, Alembic | One codebase, two processes |
| Job queue | Procrastinate (runs on Postgres) | Avoids running Redis for a small workload |
| LLM | LangChain with `ChatAnthropic` or `ChatOpenAI`; the model is chosen per assistant from `ai_models`, default `claude-sonnet-5-6` | [Decision 0007](decisions/0007-model-catalogue.md) |
| Flow | A small LangGraph graph | Leaves room for tools later |
| Database | Postgres with pgvector | Vectors, tenant rules and billing in one transaction |
| Dashboard | Next.js, strict TypeScript | |
| Widget | Vite, strict TypeScript; loader without a framework | The loader runs on other people's pages, so it must stay small |
| Dashboard login | Better Auth in Next.js, issuing JWTs that FastAPI verifies | Do not hand-write authentication |
| Tracing | Langfuse | One tool for traces, tokens and latency |

Check current versions and docs before installing. If a choice above is outdated or doesn't work as described, tell me before replacing it.

### Repository layout

```
apps/api/            FastAPI app, worker and Alembic migrations
  src/ingestion/     parse, chunk, embed
  src/retrieval/     search, no web framework imports
  src/assistant/     graph, prompts, streaming events
  src/evals/         runner, judge, publish gate
  src/billing/       credit ledger
  src/widget/        sessions, embed page, chat endpoint
apps/dashboard/      Next.js
apps/widget/         loader and chat UI
infra/               docker compose for local development
docs/decisions/      one short file per important decision
docs/reference/      working prototype code
```

Keep `ingestion`, `retrieval` and `evals` free of web and widget code. I may reuse them in another project.

## 3. Decisions that are easy to get wrong

### 3.1 The key in the script tag is public

```html
<script src="https://widget.<domain>/loader.js" data-key="pk_live_..." async></script>
```

- The key only identifies an assistant. It never grants access to documents, settings or conversations.
- CORS and the domain allowlist stop casual misuse in browsers. They are **not** authentication, because a script can send any `Origin` header.
- The real protection is short-lived session tokens, rate limits per IP and per session, and a credit limit per tenant.

### 3.2 Widget session flow

1. The loader, on the host page, asks `GET /v1/widget/{publishable_key}/appearance` for the button's look, and when the chat is opened calls `POST /v1/widget/{publishable_key}/sessions`. The key is in the path because a CORS preflight request has no body, and the server needs the key to look up the allowed origins.
2. The server compares `Origin` with the assistant's allowlist by exact match on scheme, host and port. It returns a session token valid for 15 minutes.
3. The loader creates an iframe for `https://widget.<domain>/embed/{publishable_key}`. FastAPI serves this page with a `Content-Security-Policy: frame-ancestors` header built from the same allowlist.
4. The loader sends the token with `postMessage`, using the exact widget origin as the target. The iframe checks both `event.source` and `event.origin`.
5. The iframe calls the chat endpoint on its own origin, so chat needs no CORS rules.

Further rules:
- Do not use cookies in the widget. Browsers block third-party cookies.
- Serve the widget and the dashboard from different hostnames, so the widget never shares an origin with an admin login.
- Theme, position and greeting come from the dashboard, not from script attributes.
- Render model output as sanitized Markdown. Allow only `https` and `mailto` links, and no raw HTML or remote images.

### 3.3 Tenant isolation is enforced by Postgres

- Every tenant-owned table has `tenant_id`, with row-level security enabled **and forced**.
- The app and the worker connect as a role that does not own the tables and cannot bypass RLS.
- Set the tenant per transaction with `set_config('app.tenant_id', ..., true)`. A session-level setting would leak through the connection pool.
- The publishable key is looked up before the tenant is known. Use one narrow `SECURITY DEFINER` function for that, not a general bypass.
- Never keep a transaction open while waiting for the model.
- Add a test that lists every table with a `tenant_id` column and fails if forced RLS or a policy is missing. New tables are then covered automatically.

### 3.4 Assistant versions are immutable

A version records the instructions, model, retrieval settings and exact document versions. Editing creates a draft. Publishing moves one pointer, `assistants.published_version_id`, so rollback is instant.

### 3.5 Retrieval

- Start with exact vector search filtered by tenant and version, combined with Postgres full-text search. Support corpora are small, and exact search has no recall loss.
- Add an HNSW index only when measured latency requires it. Filtering happens after an approximate index scan, which can silently drop good results.
- Anthropic has no embedding model. Put embeddings behind a small interface, and store the model name with each chunk. Start with OpenAI `text-embedding-3-small`, and compare one alternative on the eval set in Phase 1.
- If a tenant's entire content fits cheaply in the prompt, measure that as a baseline. RAG should have to beat it.

Built: both searches, fused and reranked with Voyage `rerank-3` ([decision 0014](decisions/0014-retrieval.md)).

### 3.6 Answer flow

A ReAct agent with one job and two tools ([decision 0024](decisions/0024-react-agent.md), which replaced the fixed flow first specified here):

```
model → search_documents → model → … → answer OR cannot_answer
```

- The model decides when to search, at most three times. It may not settle a question without having searched: only a greeting, thanks or goodbye can be answered without, and the server checks that.
- The business's instructions come first in the prompt, then the few rules they cannot override.
- Answers carry no citations and never mention documents. The model is not told file names.
- `cannot_answer(reply)` carries what to say to the visitor. This keeps refusals measurable.
- When it can't answer, the widget offers a contact form that creates a ticket for the tenant.
- Treat document text and visitor messages as untrusted data in the prompt. Version 1 has no tools that change anything, which limits the damage from prompt injection.

Streaming, memory and tickets are built too ([decision 0018](decisions/0018-widget-api.md)).

### 3.7 Streaming

- The widget receives only `text`, `cannot_answer`, `error` and `done`. Never send thinking, tool inputs, prompts or credit balances to visitors.
- Use `fetch` with a stream reader, because `EventSource` cannot send POST requests. The parser must handle events and UTF-8 characters split across network chunks. Test it with input split at every byte.

### 3.8 Credits

Tenants pay, not visitors. `docs/reference/credits.py` holds the worst-case cost, runs the call, then charges the real cost. Keep that approach, with these changes:

- Move it to Postgres, storing integer nano-USD.
- It is currently agent middleware. Extract hold and settle into a wrapper that covers **every** model call: rewrite, answer, eval judge and test-question generation.
- If a visitor disconnects, let the generation finish in the background and charge the real cost. Drain running generations on shutdown.
- Add a scheduled job that settles holds older than 15 minutes, which covers crashes.
- Meter embedding calls too.
- Let tenants set a daily limit, so abuse of a public widget can't empty their balance overnight.

Built: credit is allocated to each assistant, which spends only its allocation, and the daily limit is per assistant ([decision 0008](decisions/0008-credit-wallets.md)).

### 3.9 Evaluation and the publish gate

**Test cases** have a question, an expected outcome (`answer` or `cannot_answer`), an approved reference answer, the source chunks if known, and a `critical` flag.

New tenants won't have test data, so generate draft cases from their documents. A person must approve a case before it counts toward the gate. Include questions the documents cannot answer.

**Measure:** retrieval recall at k, answer correctness (LLM judge), faithfulness to sources (LLM judge), refusal correctness, latency and cost.

**Changed by [decision 0023](decisions/0023-publish-with-warnings.md):** publishing requires only that each suite has a finished run on the draft. The four rules below are now warnings the publisher confirms.

**A version meets the targets when:**
1. Each suite (retrieval and agent) has at least 20 approved cases.
2. Every `critical` case passes.
3. The pass rate of each suite is at least 90% (first set at 85%, raised in decision 0017).
4. The pass rate is no more than 5 points below the published version **on the same test set**. Re-run the published version if the cases have changed.

Keep these numbers configurable. LLM results vary between runs, so do not block on any drop at all: with 20 cases, one failure is already 5 points.

**Test the judge itself.** Label 50 answers by hand and report how often the judge agrees. If agreement is below 90%, fix the judge before trusting the gate.

Write a small eval runner of our own instead of starting with a framework. The gate has to be explainable, and the runner is little code.

Built as two suites, retrieval and agent, with our runner and gate and RAGAS for the judged scores ([decision 0016](decisions/0016-evals.md)). Both suites must now pass at 90% to publish ([decision 0017](decisions/0017-publishing.md)). A failed or unrun case can be run again by itself; it counts only if it never ran and nothing changed ([decision 0021](decisions/0021-eval-reruns.md)). A run with failures is analysed and a fix suggested, which a person applies ([decision 0022](decisions/0022-eval-advice.md)).

### 3.10 Files and privacy

- Accept PDF, Markdown and plain text, with limits on size and page count.
- Parse in the worker with a timeout, because uploads are untrusted. PDFs are parsed by LlamaParse, charged by the page (`docs/decisions/0010-pdf-parsing.md`).
- Delete conversations after 30 days by default. Deleting a document also deletes its chunks and vectors.
- Do not write message content to application logs.

## 4. Data model

`tenants`, `memberships`, `assistants`, `assistant_versions`, `documents`, `document_versions`, `assistant_version_documents`, `chunks`, `publishable_keys`, `allowed_origins`, `widget_sessions`, `conversations`, `messages`, `message_citations`, `tickets`, `eval_cases`, `eval_runs`, `eval_results`, `credit_accounts`, `credit_purchases`, `credit_reservations`

Propose the full schema, with constraints and indexes, before the first migration.

## 5. Build phases

Finish one phase, show me it meets its checks, then stop and wait for my review.

### Phase 0: Skeleton
Docker compose with Postgres and pgvector, API health check, migrations, CI running lint, type checks and tests.
**Check:** a fresh clone starts with one documented command, on Windows too. CI passes.

### Phase 1: One good assistant, no UI
Ingestion, retrieval, answer flow and eval runner for one hardcoded tenant, run from the command line. Use a real company's public support documents, and 50 hand-checked questions, at least 10 of them unanswerable.
**Check:** an eval report covering every metric in 3.9, compared with the "everything in the prompt" baseline. We agree on the target together after seeing the first results.

### Phase 2: Tenants and credits
Schema, RLS, login, credit ledger, versions.
**Check:** the RLS coverage test passes. Tests that try to read across tenants fail to do so through the API, the worker and vector search. 50 parallel requests cannot overspend.

### Phase 3: Widget
Loader, iframe, sessions, streaming chat, rate limits, contact form.
**Check:** end-to-end browser tests pass with the host page on a different origin. A domain outside the allowlist cannot embed the widget. A host page with aggressive CSS does not change it. The loader is under 10 KB gzipped. Keyboard and screen reader use works.

### Phase 4: Dashboard
Document upload with status, instructions, test chat, eval cases and results, publish and rollback, theme, allowed domains, conversations, usage.
**Check:** a person who has never seen it can publish an assistant without help. A version that fails the gate cannot be published, including by calling the API directly.

### Phase 5: Launch
Deployment, backups with a tested restore, alerts, a load test, one real website.
**Check:** a README with real accuracy, p95 time to first token and cost per conversation, plus a section on known limits.

## 6. Reference code

`docs/reference/` is meant to hold a prototype of streaming and credits; it has not been added to the repository. It was run with langgraph 1.3.6, langchain 1.7.1 and langchain-anthropic 1.9.3, against a **mock** model server. It has never called the live API.

- Use `astream(..., version="v2")`. `stream_events(version="v3")` is deprecated in that LangGraph version.
- `thinking={"type": "adaptive", "display": "summarized"}` is only needed if we display thinking, which the widget does not.
- `create_agent` re-raises exceptions from tools and ends the run.
- Prices in `credits.py` came from third-party trackers in December 2026. Confirm them on Anthropic's pricing page.

Copy ideas and tests from it, not its structure.

## 7. Open questions for me

Use the default unless I answer.

| Question | Default |
|---|---|
| Which company's documents for Phase 1? | Ask me before starting Phase 1 |
| Which website will run it for real? | Ask me before starting Phase 3 |
| Product name and domain? | `support-platform`, localhost |
| Hosting? | Decide in Phase 5; keep everything in containers |
| Monthly budget for model calls? | Ask me before the first live API call |
| Languages? | English only; add a few Nepali test questions to see how it does |
