<div align="center">

<img src="https://raw.githubusercontent.com/srinathdoggala-tech/WebPilot-AI/main/static/webpilot-banner.jpg" alt="WebPilot AI — Autonomous Browser Research & Workflow Automation" width="100%" />

<br />

# WebPilot AI

**Autonomous Browser Research & Workflow Automation Platform**

An AI-powered browser intelligence platform that accepts natural-language research tasks, enforces read-only safety guardrails and domain allowlists, executes autonomous browser workflows asynchronously with bounded concurrency, and delivers structured findings with verified source URLs.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-D71F00?logo=sqlalchemy&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff-D7FF64?logo=ruff&logoColor=black)
![License](https://img.shields.io/badge/License-MIT-green)

[Architecture](#architecture) • [Quickstart](#quickstart) • [API Reference](#api-reference) • [Deployment](#deployment-vercel-services) • [Security](#security--trust-boundaries) • [Testing](#testing--verification) • [Roadmap](#roadmap)

</div>

---

## Why WebPilot AI?

Turning autonomous browser agents into a dependable product requires a dedicated **control plane** with strict safety, provenance, and observability guarantees:

| Capability | WebPilot AI Implementation |
| --- | --- |
| **Read-Only Safety Gate** | Rejects purchases, payments, emails, account edits, and form/job submissions before execution |
| **Strict Domain Allowlist** | Bare-hostname validation blocks schemes, ports, wildcards, raw IPs, `localhost`, and `.local`/`.internal` |
| **Bounded Async Execution** | Non-blocking `asyncio` worker with concurrency semaphore, queue limits, timeouts, and safe cancellation |
| **Validated State Machine** | Enforces `queued` → `running` → `completed` / `failed` / `cancelled` with `409` on invalid transitions |
| **Fail-Closed Provenance** | Distinguishes `visited`, `content_extracted`, and `verified` sources; drops ungrounded findings |
| **Observability & Hygiene** | Tracks tokens, estimated cost, navigations, and step progress while redacting secrets from logs and errors |

---

## Project Status

> **Current Stage — Milestone 3 (Durable SQLAlchemy Storage) & Milestone 5 (Next.js Command Center) Implemented**

| Layer | Status | Scope & Notes |
| --- | --- | --- |
| **M1 — Foundation** | Completed | Git setup, architecture/security/roadmap docs, FastAPI app, safety policy, `TaskStore` boundary |
| **M2 — Research Execution Engine** | Completed | `ResearchTaskWorker`, `BrowserUseExecutor`, real step-log tracking, cancellation, timeout handling |
| **M2.1 — Source Provenance & Telemetry** | Completed | Fail-closed navigation verification (`visited` / `content_extracted` / `verified`), evidence-backed findings, token/cost tracking |
| **M2.2 — Benchmark & Evaluation Harness** | Harness Ready (Live Pending) | Controlled HTTP site, prompt-injection fixture, JSON/Markdown reports; live Chromium+LLM run awaits `.env` key |
| **M3 — Persistent Storage** | Completed | `SqlAlchemyTaskStore` (PostgreSQL + SQLite), normalized findings/sources tables, startup recovery, paginated history |
| **M4 — Security Isolation & Quotas** | Planned | Containerized workers, network egress controls, auth, rate limiting |
| **M5 — Next.js Command Center** | Completed | Next.js + TypeScript + Tailwind CSS dashboard (`frontend/`), live polling, provenance inspector, Markdown/JSON export |
| **M6–M8 — Live Stream, Approvals & Scale** | Planned | WebSockets, human-in-the-loop approvals, multi-model benchmarks, Docker isolation |

---

## Architecture

<p align="center">
  <img src="https://raw.githubusercontent.com/srinathdoggala-tech/WebPilot-AI/main/static/webpilot-pipeline.jpg" alt="WebPilot AI Research Execution Pipeline" width="100%" />
</p>

```mermaid
flowchart LR
    UI["Next.js Command Center<br/>frontend/ (Next.js 16 + Tailwind)"] -->|"POST /api/tasks"| API["FastAPI Control Plane<br/>webpilot/api/routes.py"]
    API --> Guard["Read-Only Policy &<br/>Domain Allowlist Guard"]
    Guard --> Store["TaskStore Interface<br/>SqlAlchemyTaskStore (Postgres / SQLite)<br/>or InMemoryTaskStore"]
    API --> Worker["ResearchTaskWorker<br/>asyncio + Semaphore"]
    Worker --> Executor["Agent Execution Service<br/>webpilot/services/agent_executor.py"]
    Executor --> Engine["Autonomous Browser Engine (CDP)"]
    Engine --> Browser["Chromium / Cloud Browser"]
    Engine --> LLM["Configured LLM Provider"]
    Executor --> Parser["Provenance & Result Verifier<br/>webpilot/services/result_parser.py"]
    Parser --> Store
    UI -->|"GET /api/tasks, /api/system/status, /api/evaluation"| API
```

### Repository Layout

```text
webpilot/                       # WebPilot AI control plane & execution layer
├── __init__.py                 # Package version (0.1.0)
├── config.py                   # Env-driven Settings & SecretRedactingFilter
├── main.py                     # FastAPI app factory, lifespan recovery & shutdown
├── api/
│   └── routes.py               # /health, /api/system/status, /api/evaluation, /api/tasks*
├── schemas/
│   ├── tasks.py                # HealthResponse, SystemStatusResponse, TaskCreateRequest, TaskResponse
│   └── research.py             # ResearchResult, Finding, Source, SourceStatus, ExecutionMetadata
└── services/
    ├── research.py             # Policy checks, domain validation, TaskStore protocol & InMemoryTaskStore
    ├── storage.py              # M3 SqlAlchemyTaskStore (PostgreSQL / SQLite) & startup recovery
    ├── worker.py               # Bounded async worker, cancellation, shutdown
    ├── agent_executor.py       # Agent execution adapter, step observer, resource cleanup
    └── result_parser.py        # Fail-closed navigation verification & telemetry parser

frontend/                       # M5 Next.js Command Center (TypeScript + Tailwind CSS v4)
├── app/                        # App Router entrypoints (page.tsx, layout.tsx, globals.css)
├── components/                 # StatusBar, TaskComposer, TaskList, TaskDetail, EvaluationPanel
├── lib/                        # Typed API client and schema definitions
└── next.config.ts              # Local dev proxy rewrites to FastAPI backend

evaluation/                     # M2.2 controlled-site & adversarial prompt-injection harness
├── fixtures.py                 # Local HTTP benchmark server (factual, multi-page, adversarial)
├── benchmark.py                # Deterministic & opt-in live benchmark runner
├── report.py                   # Secret-redacted JSON & Markdown report generator
└── reports/                    # Latest generated evaluation reports

vercel.json                     # Vercel Services multi-service config (frontend + backend)
docs/                           # ARCHITECTURE.md, SECURITY.md, ROADMAP.md
tests/product/                  # Automated API, storage, executor, worker, benchmark, and live tests
static/                         # README visuals and assets
```

---

## Task Lifecycle

<p align="center">
  <img src="https://raw.githubusercontent.com/srinathdoggala-tech/WebPilot-AI/main/static/webpilot-lifecycle.jpg" alt="WebPilot AI Task Lifecycle and Benchmark Harness" width="100%" />
</p>

```mermaid
stateDiagram-v2
    [*] --> queued: POST /api/tasks (201)
    queued --> running: Worker acquires slot
    queued --> cancelled: POST /cancel
    running --> completed: Validated delivery
    running --> failed: Timeout / error / max_steps
    running --> cancelled: POST /cancel (triggers agent.close)
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

Invalid transitions (such as cancelling a `completed` task or jumping `queued` → `completed`) raise `InvalidTaskTransitionError` (HTTP `409 Conflict`).

---

## Quickstart

### Prerequisites
- **Python 3.11+** (`3.12` recommended per [`.python-version`](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/.python-version))
- **[`uv`](https://docs.astral.sh/uv/)** for dependency and virtualenv management
- **Node.js 22+** and `npm` for the Next.js Command Center (`frontend/`)
- **Chrome, Chromium, or Edge** installed locally for `WEBPILOT_BROWSER_MODE=chromium`
- **An LLM Provider API Key** (OpenAI, Anthropic, or Google Gemini)

### 1. Install Dependencies

```bash
uv sync --all-extras
cd frontend && npm install && cd ..
```

### 2. Configure Environment (`.env`)

Copy [`.env.example`](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/.env.example) to `.env` (already ignored by [`.gitignore`](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/.gitignore)) and configure an LLM provider and optional durable storage URL:

```dotenv
# Example: OpenAI + Local SQLite Durable Storage
OPENAI_API_KEY=sk-your-key-here
WEBPILOT_LLM_PROVIDER=openai
WEBPILOT_LLM_MODEL=gpt-4o-mini
WEBPILOT_BROWSER_MODE=chromium
WEBPILOT_DATABASE_URL=sqlite:///./webpilot.db
```

Verify `.env` is excluded from Git before committing anything:

```bash
git check-ignore .env
```

### 3. Start the Backend API Server

```bash
uv run uvicorn webpilot.main:app --reload
```

Interactive OpenAPI documentation is served at `http://127.0.0.1:8000/docs`.

### 4. Start the Next.js Command Center

In a second terminal:

```bash
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000` to create research tasks, inspect verified source provenance, export Markdown/JSON reports, and review the M2.2 benchmark dashboard.

### 5. Submit & Monitor a Research Task (CLI)

<details open>
<summary><b>PowerShell (Windows)</b></summary>

```powershell
$body = @{
  task = "Research 5 popular open-source AI agent frameworks. Explain their architecture, key features, and link to official documentation."
  allowed_domains = @("github.com", "ai.pydantic.dev", "docs.python.org", "pypi.org")
  max_steps = 12
  timeout_seconds = 180
} | ConvertTo-Json

$task = Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/api/tasks" `
  -ContentType "application/json" `
  -Body $body

# Poll until status is "completed" or "failed"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/tasks/$($task.task_id)" | ConvertTo-Json -Depth 6
```

</details>

<details>
<summary><b>curl (macOS / Linux)</b></summary>

```bash
# Submit task
curl -X POST http://127.0.0.1:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Research 5 popular open-source AI agent frameworks and provide official source links.",
    "allowed_domains": ["github.com", "ai.pydantic.dev", "docs.python.org", "pypi.org"],
    "max_steps": 12,
    "timeout_seconds": 180
  }'

# Poll status and results
curl http://127.0.0.1:8000/api/tasks/<task_id>

# Cancel a queued or running task
curl -X POST http://127.0.0.1:8000/api/tasks/<task_id>/cancel
```

</details>

---

## API Reference

| Method | Endpoint | Purpose | Status Codes |
| --- | --- | --- | --- |
| `GET` | `/health` | Service health, worker status, concurrency limits | `200` |
| `GET` | `/api/system/status` | Persistence mode, DB health, queue counts, browser/LLM readiness | `200` |
| `GET` | `/api/evaluation` | Latest M2.2 benchmark and prompt-injection evaluation report | `200`, `404` |
| `GET` | `/api/tasks` | List recent tasks with optional `status`, `limit`, `offset` | `200`, `422` |
| `POST` | `/api/tasks` | Validate & queue a read-only research task | `201`, `400`, `422`, `429` |
| `GET` | `/api/tasks/{task_id}` | Retrieve live status, step count, result, or sanitized error | `200`, `404` |
| `GET` | `/api/tasks/{task_id}/export` | Export a research task and verified sources as Markdown | `200`, `404` |
| `POST` | `/api/tasks/{task_id}/cancel` | Cancel a `queued` or `running` task | `200`, `404`, `409` |

<details>
<summary><b>Example Completed Task Response (`GET /api/tasks/{task_id}`)</b></summary>

```json
{
  "task_id": "2c8d3f22-91b4-4c6e-9b7a-0f8c1d4c9a12",
  "task": "Research 5 popular open-source AI agent frameworks and provide official source links.",
  "status": "completed",
  "allowed_domains": ["github.com", "ai.pydantic.dev"],
  "policy_mode": "read_only",
  "created_at": "2026-11-30T11:20:00Z",
  "started_at": "2026-11-30T11:20:00Z",
  "completed_at": "2026-11-30T11:20:28Z",
  "updated_at": "2026-11-30T11:20:28Z",
  "duration_ms": 28140,
  "current_step": "Research completed",
  "steps_completed": 4,
  "max_steps": 12,
  "timeout_seconds": 180.0,
  "result": {
    "summary": "Overview of open-source AI agent frameworks...",
    "findings": [
      {
        "title": "Pydantic AI",
        "description": "Type-safe agent framework built on Pydantic...",
        "relevant_url": "https://ai.pydantic.dev/",
        "source_status": "verified",
        "evidence_excerpt": "PydanticAI is a Python agent framework designed to make it less painful to build production grade applications with Generative AI."
      }
    ],
    "sources": [
      {
        "title": "Pydantic AI Documentation",
        "url": "https://ai.pydantic.dev/",
        "domain": "ai.pydantic.dev",
        "status": "verified",
        "evidence_excerpt": "PydanticAI is a Python agent framework designed to make it less painful to build production grade applications with Generative AI."
      }
    ],
    "execution_metadata": {
      "duration_ms": 28140,
      "steps_completed": 4,
      "model": "openai:gpt-4o-mini",
      "executed_at": "2026-11-30T11:20:28Z",
      "input_tokens": 2450,
      "output_tokens": 410,
      "cache_read_tokens": 0,
      "model_requests": 4,
      "cost_usd": 0.0006,
      "navigations_confirmed": 2,
      "navigation_errors": {},
      "unverified_findings_dropped": 0,
      "unverified_sources_dropped": 0
    }
  },
  "error": null,
  "execution_metadata": {
    "duration_ms": 28140,
    "steps_completed": 4,
    "model": "openai:gpt-4o-mini",
    "executed_at": "2026-11-30T11:20:28Z",
    "input_tokens": 2450,
    "output_tokens": 410,
    "cache_read_tokens": 0,
    "model_requests": 4,
    "cost_usd": 0.0006,
    "navigations_confirmed": 2,
    "navigation_errors": {},
    "unverified_findings_dropped": 0,
    "unverified_sources_dropped": 0
  },
  "persistence_mode": "in_memory_temporary"
}
```

</details>

---

## Configuration

| Variable | Default | Bounds / Options | Description |
| --- | --- | --- | --- |
| `OPENAI_API_KEY` | — | secret | Used when `WEBPILOT_LLM_PROVIDER` is `auto` or `openai` |
| `ANTHROPIC_API_KEY` | — | secret | Used when `WEBPILOT_LLM_PROVIDER` is `auto` or `anthropic` |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` | — | secret | Used when `WEBPILOT_LLM_PROVIDER` is `auto` or `google` |
| `BROWSER_USE_API_KEY` | — | secret | Used for Browser Use gateway or `WEBPILOT_BROWSER_MODE=cloud` |
| `WEBPILOT_LLM_PROVIDER` | `auto` | `auto`, `openai`, `anthropic`, `google`, `browser_use` | Provider selection strategy |
| `WEBPILOT_LLM_MODEL` | provider default | e.g. `gpt-4o-mini`, `gemini-2.5-flash` | Explicit model identifier (passed verbatim) |
| `WEBPILOT_BROWSER_MODE` | `chromium` | `chromium`, `cloud` | Local browser or Browser Use Cloud |
| `WEBPILOT_BROWSER_HEADLESS` | `true` | `true`, `false` | Headless mode for local Chromium |
| `WEBPILOT_MAX_STEPS` | `12` | `1` – `50` | Default max agent steps per task |
| `WEBPILOT_TASK_TIMEOUT_SECONDS` | `120` | `10` – `900` | Default task execution timeout (seconds) |
| `WEBPILOT_MAX_CONCURRENT_TASKS` | `2` | `1` – `10` | Max concurrent browser tasks in worker |
| `WEBPILOT_MAX_QUEUED_TASKS` | `20` | `1` – `200` | Max queued + running tasks before HTTP `429` |
| `WEBPILOT_MAX_TASK_LENGTH` | `1000` | `50` – `10000` | Max characters per task prompt |
| `WEBPILOT_MAX_ALLOWED_DOMAINS` | `10` | `1` – `50` | Max domains per task request |
| `WEBPILOT_DEFAULT_ALLOWED_DOMAINS` | `en.wikipedia.org,arxiv.org,github.com,docs.python.org,pypi.org` | comma-separated hostnames | Fallback safe allowlist when `allowed_domains` is omitted |
| `WEBPILOT_ENABLE_WORKER` | `true` | `true`, `false` | Enable/disable background worker dispatch |
| `WEBPILOT_DATABASE_URL` | `—` (`DATABASE_URL` / `POSTGRES_URL` fallback) | `postgresql://...` or `sqlite:///...` | Enables durable `SqlAlchemyTaskStore`; falls back to `InMemoryTaskStore` when unset |
| `WEBPILOT_CORS_ORIGINS` | `—` | comma-separated origins | Optional CORS allowlist for cross-origin frontend requests |
| `WEBPILOT_ENV` | `development` | string | Environment label reported by `/health` |
| `WEBPILOT_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | Logging verbosity for `webpilot` |

---

## Deployment (Vercel Services)

WebPilot AI deploys both the **Next.js Command Center** (`frontend/`) and **FastAPI control plane** (`webpilot.main:app`) together in a single Vercel project via [vercel.json](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/vercel.json) (**Vercel Services**, currently in Beta):

- **Public routing**: `/api/(.*)`, `/health`, `/docs`, and `/openapi.json` route to the Python `backend` service; `/(.*)` routes to the Next.js `frontend` service.
- **Live deployment**: [https://web-pilot-ai-delta.vercel.app](https://web-pilot-ai-delta.vercel.app)
- **Production Postgres**: Connect Neon PostgreSQL in Vercel (`DATABASE_URL` / `POSTGRES_URL`) so `SqlAlchemyTaskStore` activates `postgres_persistent` mode automatically.
- **Cloud browser execution**: Set `WEBPILOT_BROWSER_MODE=cloud` along with `BROWSER_USE_API_KEY` (and your chosen LLM key) in Vercel environment variables for serverless browser execution.

---

## Security & Trust Boundaries

<p align="center">
  <img src="https://raw.githubusercontent.com/srinathdoggala-tech/WebPilot-AI/main/static/webpilot-provenance.jpg" alt="WebPilot AI Fail-Closed Provenance and Security Guardrails" width="100%" />
</p>

WebPilot AI enforces defense-in-depth guardrails in the control plane, while remaining explicit about what is **not** yet isolated:

- **Read-Only Policy Gate:** Prompts requesting purchases, payments, sending emails/messages, posting comments, account/password changes, or form/job submissions are rejected (`400`) before queuing.
- **Strict Hostname Allowlisting:** Only bare hostnames are accepted (no schemes, paths, ports, wildcards, raw IPs, `localhost`, or `.local`/`.internal` suffixes). `Browser(..., block_ip_addresses=True)` and `web_search=False` are enforced.
- **Prompt Injection Defense:** Agent system instructions explicitly mark webpage content as untrusted data and prohibit citing unvisited URLs; `result_parser.py` filters out disallowed or unvisited URLs.
- **Secret Redaction:** API keys are never returned by API endpoints and are masked by `SecretRedactingFilter` / `redact_secrets()` in logs and `TaskError` payloads.

> **Important Security Limitations (Current Stage)**
> - **Local execution is NOT a secure sandbox.** Model-generated Python runs inside a local child REPL worker process; container isolation is scheduled for Milestone 4.
> - **Domain allowlists are not a network sandbox.** Browser-level domain rules restrict main-frame navigations and navigation helpers—they do not filter subresource requests (`fetch`, images, iframes) or block raw Python networking inside an unisolated REPL.
> - **Persistence fallback:** When `WEBPILOT_DATABASE_URL`, `DATABASE_URL`, and `POSTGRES_URL` are all unset, tasks fall back to `InMemoryTaskStore` (`in_memory_temporary`) and clear on restart. Configure PostgreSQL or SQLite for durable storage.

Read the full threat model in [docs/SECURITY.md](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/docs/SECURITY.md).

---

## Testing & Verification

### Mocked Product Suite (No API keys, Chrome, or Internet required)

```bash
uv run pytest tests/product -v
uv run ruff format --check webpilot evaluation tests/product
uv run ruff check webpilot evaluation tests/product
uv run pyright webpilot evaluation tests/product
```

### Deterministic Benchmark & Evaluation Reports

Run the controlled-website + adversarial prompt-injection benchmark and generate JSON & Markdown reports in [`evaluation/reports/`](https://github.com/srinathdoggala-tech/WebPilot-AI/tree/main/evaluation/reports):

```bash
uv run python -m evaluation.benchmark --mode deterministic
```

### Optional Live Browser Benchmark (`WEBPILOT_RUN_LIVE_TEST=1`)

Once an LLM API key is configured in `.env`, run the 3-scenario live Chromium benchmark:

```powershell
$env:WEBPILOT_RUN_LIVE_TEST = "1"
uv run python -m evaluation.benchmark --mode live
uv run pytest tests/product/test_live_research.py -v
```

### Frontend TypeScript & Next.js Build

```bash
cd frontend
npm run lint
npm run build
```

Current verification results:
- **`tests/product`**: **63 passed, 1 skipped** (`test_live_research.py` is opt-in)
- **`ruff format --check` & `ruff check`**: **Passed** across `webpilot/`, `evaluation/`, and `tests/product/`
- **`pyright webpilot evaluation tests/product`**: **0 errors, 0 warnings, 0 informations**
- **`frontend` (`tsc --noEmit` & `next build`)**: **Passed**

---

## Roadmap

| Milestone | Deliverable | Status |
| --- | --- | --- |
| **M1 — Foundation** | Git repo, architecture & security docs, FastAPI control plane, validation, tests | Completed |
| **M2 — Research Engine** | Async worker, `BrowserUseExecutor`, live step tracking, cancellation, timeouts | Completed |
| **M2.1 — Source Provenance & Telemetry** | Fail-closed navigation verification (`visited` / `content_extracted` / `verified`), token/cost metrics | Completed |
| **M2.2 — Real-Browser Benchmark** | Controlled HTTP site, adversarial fixture, JSON/MD reports (live run pending `.env` key) | Harness Ready |
| **M3 — Persistence & Queue** | PostgreSQL / SQLite + SQLAlchemy `TaskStore`, normalized findings/sources, startup recovery | Completed |
| **M4 — Security & Quotas** | Isolated worker containers, egress proxy, API auth, rate limiting | Planned |
| **M5 — Next.js Command Center** | Next.js + TypeScript + Tailwind CSS dashboard (`frontend/`), exports & benchmark view | Completed |
| **M6 — Live Observability** | WebSocket event stream, live URL/step timeline, browser viewport preview | Planned |
| **M7 — Deep Research & Approvals** | Comparison reports, quick/deep budgets, human-in-the-loop approval checkpoints | Planned |
| **M8 — Benchmarking & Production** | Multi-model evaluation dashboard, Docker Compose deployment, CI | Planned |

See [docs/ROADMAP.md](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/docs/ROADMAP.md) and [docs/ARCHITECTURE.md](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/docs/ARCHITECTURE.md) for full details.

---

<details>
<summary><b>Upstream Browser Use Engine (`browser-use==1.0.10`)</b></summary>

WebPilot AI builds its control plane on top of the open-source `browser-use==1.0.10` engine (`browser_use/`). For standalone CLI or agent-skill usage, install `browser-use==1.0.10` and run `browser-use skill install` to register the skill:

```bash
uv tool install browser-use==1.0.10
browser-use skill install
```

```text
Install browser-use with `uv tool install browser-use==1.0.10`, run `browser-use skill install` to register the skill, and connect it to my browser. If setup or connection fails, run `browser-use --doctor` and follow its output and the error message.
```

```python
from browser_use import Agent

agent = Agent('Find the latest Python release notes on docs.python.org')
```

</details>

---

## License

WebPilot AI is released under the **MIT License** — see [LICENSE](https://github.com/srinathdoggala-tech/WebPilot-AI/blob/main/LICENSE) for full copyright and permission notices.
