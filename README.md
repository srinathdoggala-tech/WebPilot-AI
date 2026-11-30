<div align="center">

<img src="static/webpilot-banner.jpg" alt="WebPilot AI — Autonomous Browser Research & Workflow Automation" width="100%" />

<br />

# WebPilot AI

**Autonomous Browser Research & Workflow Automation Platform**

An AI-powered browser intelligence platform that accepts natural-language research tasks, enforces read-only safety guardrails and domain allowlists, executes autonomous browser workflows asynchronously with bounded concurrency, and delivers structured findings with verified source URLs.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff-D7FF64?logo=ruff&logoColor=black)
![License](https://img.shields.io/badge/License-MIT-green)

[Architecture](#architecture) • [Quickstart](#quickstart) • [API Reference](#api-reference) • [Security](#security--trust-boundaries) • [Testing](#testing--verification) • [Roadmap](#roadmap)

</div>

---

## Why WebPilot AI?

Browser agent libraries give developers low-level browser control, but turning an autonomous agent into a dependable application requires a **control plane** around the engine:

| Concern | Raw Agent Library | WebPilot AI Control Plane (`webpilot/`) |
| --- | --- | --- |
| **Input & Safety** | Arbitrary task strings | Read-only policy gate rejects purchases, emails, account edits, and form submissions |
| **Domain Control** | Unrestricted unless manually configured | Strict bare-hostname validation, IP/localhost blocking, and explicit safe defaults |
| **Execution** | Synchronous / caller-managed lifecycle | Non-blocking `asyncio` worker with concurrency semaphore & queue capacity bounds |
| **Task State** | Ad-hoc scripts | Validated state machine (`queued` → `running` → `completed` / `failed` / `cancelled`) |
| **Output Trust** | Raw text or unverified citations | Structured `ResearchResult` with source URLs cross-checked against visited pages & allowlist |
| **Error & Secret Hygiene** | Raw exceptions / logs | Secret redaction filter + sanitized `TaskError` payloads (no stack traces or keys leaked) |

> **Engineering Principle:** Keep the upstream `browser_use/` engine completely intact with its original MIT attribution, and build WebPilot AI in an isolated `webpilot/` namespace.

---

## Project Status

> **Current Stage — Milestone 2.2 Harness Ready (Deterministic Suite Verified; Live Run Pending API Key)**

| Layer | Status | Scope & Notes |
| --- | --- | --- |
| **M1 — Foundation** | Completed | Git setup, architecture/security/roadmap docs, FastAPI app, safety policy, temporary `TaskStore` |
| **M2 — Research Execution Engine** | Completed | `ResearchTaskWorker`, `BrowserUseExecutor`, real step-log tracking, cancellation, timeout handling |
| **M2.1 — Source Provenance & Telemetry** | Completed | Fail-closed navigation verification (`visited` / `content_extracted` / `verified`), evidence-backed findings, token/cost tracking |
| **M2.2 — Benchmark & Evaluation Harness** | Harness Ready (Live Pending) | Controlled HTTP site, prompt-injection fixture, JSON/Markdown reports; live Chromium+LLM run awaits `.env` key |
| **M3 — Persistent Storage** | Planned | PostgreSQL + SQLAlchemy `TaskStore`, durable queue, paginated task history |
| **M4 — Security Isolation & Quotas** | Planned | Containerized workers, network egress controls, auth, rate limiting |
| **M5–M8 — Dashboard, Observability & Benchmarks** | Planned | Next.js Command Center, WebSockets, comparison reports, multi-model benchmarks |

---

## Architecture

<p align="center">
  <img src="static/webpilot-pipeline.jpg" alt="WebPilot AI Research Execution Pipeline" width="100%" />
</p>

```mermaid
flowchart LR
    Client["API Client / Future UI"] -->|"POST /api/tasks"| API["FastAPI Control Plane<br/>webpilot/api/routes.py"]
    API --> Guard["Read-Only Policy &<br/>Domain Allowlist Guard"]
    Guard --> Store["TaskStore Interface<br/>(InMemoryTaskStore -> PostgreSQL M3)"]
    API --> Worker["ResearchTaskWorker<br/>asyncio + Semaphore"]
    Worker --> Executor["BrowserUseExecutor<br/>webpilot/services/agent_executor.py"]
    Executor --> Engine["Upstream Browser Use Engine<br/>browser_use.Agent + Browser"]
    Engine --> Browser["Chromium / Cloud Browser (CDP)"]
    Engine --> LLM["Configured LLM Provider"]
    Executor --> Parser["Result & Source Verifier<br/>webpilot/services/result_parser.py"]
    Parser --> Store
    Client -->|"GET /api/tasks/{id}"| API
```

### Repository Layout

```text
webpilot/                       # WebPilot AI application layer (M1–M2)
├── __init__.py                 # Package version (0.1.0)
├── config.py                   # Env-driven Settings & SecretRedactingFilter
├── main.py                     # FastAPI app factory, lifespan shutdown, error handlers
├── api/
│   └── routes.py               # /health, /api/tasks, /api/tasks/{id}, /cancel
├── schemas/
│   ├── tasks.py                # HealthResponse, TaskCreateRequest, TaskResponse, TaskError
│   └── research.py             # ResearchResult, Finding, Source, ExecutionMetadata
└── services/
    ├── research.py             # Policy checks, domain validation, lifecycle TaskStore
    ├── worker.py               # Bounded async worker, cancellation, shutdown
    ├── agent_executor.py       # BrowserUseExecutor wrapping browser_use.Agent/Browser
    └── result_parser.py        # Transcript URL extraction & allowlist source verification

browser_use/                    # Upstream open-source Browser Use 1.0.10 engine (untouched)
docs/                           # ARCHITECTURE.md, SECURITY.md, ROADMAP.md
tests/product/                  # WebPilot API, executor, worker, and opt-in live tests
tests/ci/                       # Upstream Browser Use CI tests
```

---

## Task Lifecycle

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
- **Python 3.11+** (`3.12` recommended per [`.python-version`](.python-version))
- **[`uv`](https://docs.astral.sh/uv/)** for dependency and virtualenv management
- **Chrome, Chromium, or Edge** installed locally for `WEBPILOT_BROWSER_MODE=chromium` (or a Browser Use API key for `cloud`)
- **An LLM Provider API Key** (OpenAI, Anthropic, Google Gemini, or Browser Use Gateway)

### 1. Install Dependencies

```bash
uv sync --all-extras
```

### 2. Configure Environment (`.env`)

Copy [`.env.example`](.env.example) to `.env` (already ignored by [`.gitignore`](.gitignore)) and configure one LLM provider:

```dotenv
# Example: OpenAI
OPENAI_API_KEY=sk-your-key-here
WEBPILOT_LLM_PROVIDER=openai
WEBPILOT_LLM_MODEL=gpt-4o-mini
WEBPILOT_BROWSER_MODE=chromium
```

Verify `.env` is excluded from Git before committing anything:

```bash
git check-ignore .env
```

### 3. Start the API Server

```bash
uv run uvicorn webpilot.main:app --reload
```

Interactive OpenAPI documentation is served at `http://127.0.0.1:8000/docs`.

### 4. Submit & Monitor a Research Task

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
| `POST` | `/api/tasks` | Validate & queue a read-only research task | `201`, `400`, `422`, `429` |
| `GET` | `/api/tasks/{task_id}` | Retrieve live status, step count, result, or sanitized error | `200`, `404` |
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
| `WEBPILOT_ENV` | `development` | string | Environment label reported by `/health` |
| `WEBPILOT_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | Logging verbosity for `webpilot` |

---

## Security & Trust Boundaries

WebPilot AI enforces defense-in-depth guardrails in the control plane, while remaining explicit about what is **not** yet isolated:

- **Read-Only Policy Gate:** Prompts requesting purchases, payments, sending emails/messages, posting comments, account/password changes, or form/job submissions are rejected (`400`) before queuing.
- **Strict Hostname Allowlisting:** Only bare hostnames are accepted (no schemes, paths, ports, wildcards, raw IPs, `localhost`, or `.local`/`.internal` suffixes). `Browser(..., block_ip_addresses=True)` and `web_search=False` are enforced.
- **Prompt Injection Defense:** Agent system instructions explicitly mark webpage content as untrusted data and prohibit citing unvisited URLs; `result_parser.py` filters out disallowed or unvisited URLs.
- **Secret Redaction:** API keys are never returned by API endpoints and are masked by `SecretRedactingFilter` / `redact_secrets()` in logs and `TaskError` payloads.

> **Important Security Limitations (Current Stage)**
> - **Local execution is NOT a secure sandbox.** `browser_use` executes model-generated Python in a local REPL worker process; Docker container isolation is scheduled for Milestone 7.
> - **Domain allowlists are not a network sandbox.** Per [`browser_use/domains.py`](browser_use/domains.py), `DomainRules` restricts main-frame navigations and REPL helpers—it does not filter subresource requests (`fetch`, images, iframes) or block raw Python networking inside an unisolated REPL.
> - **Temporary persistence:** Tasks live in memory (`InMemoryTaskStore`) and clear on restart until Milestone 3.

Read the full threat model in [docs/SECURITY.md](docs/SECURITY.md).

---

## Testing & Verification

### Mocked Product Suite (No API keys, Chrome, or Internet required)

```bash
uv run pytest tests/product -v
uv run ruff format --check webpilot tests/product
uv run ruff check webpilot tests/product
uv run pyright webpilot tests/product
```

### Deterministic Benchmark & Evaluation Reports

Run the controlled-website + adversarial prompt-injection benchmark and generate JSON & Markdown reports in [`evaluation/reports/`](evaluation/reports/):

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

Current Milestone 2.2 verification results:
- **`tests/product`**: **57 passed, 1 skipped** (`test_live_research.py` is opt-in)
- **`ruff format --check` & `ruff check`**: **Passed** across `webpilot/`, `evaluation/`, and `tests/product/`
- **`pyright webpilot evaluation tests/product`**: **0 errors, 0 warnings, 0 informations**

### Upstream Engine Suite

```bash
uv run pytest tests/ci -m "not chrome" -n auto
```

---

## Roadmap

| Milestone | Deliverable | Status |
| --- | --- | --- |
| **M1 — Foundation** | Git repo, architecture & security docs, FastAPI control plane, validation, tests | Completed |
| **M2 — Research Engine** | Async worker, `BrowserUseExecutor`, live step tracking, cancellation, timeouts | Completed |
| **M2.1 — Source Provenance & Telemetry** | Fail-closed navigation verification (`visited` / `content_extracted` / `verified`), token/cost metrics | Completed |
| **M2.2 — Real-Browser Benchmark** | Controlled HTTP site, adversarial fixture, JSON/MD reports (live run pending `.env` key) | Harness Ready |
| **M3 — Persistence & Queue** | PostgreSQL + SQLAlchemy `TaskStore`, durable queue, task history API | Planned |
| **M4 — Security & Quotas** | Isolated worker containers, egress proxy, API auth, rate limiting | Planned |
| **M5 — Next.js Command Center** | Next.js + TypeScript + Tailwind + shadcn/ui dashboard & exports | Planned |
| **M6 — Live Observability** | WebSocket event stream, live URL/step timeline, browser viewport preview | Planned |
| **M7 — Deep Research & Approvals** | Comparison reports, quick/deep budgets, human-in-the-loop approval checkpoints | Planned |
| **M8 — Benchmarking & Production** | Multi-model evaluation dashboard, Docker Compose deployment, CI | Planned |

See [docs/ROADMAP.md](docs/ROADMAP.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full details.

---

## Upstream Attribution & License

WebPilot AI is built on top of the open-source **[Browser Use](https://github.com/browser-use/browser-use)** engine (`browser_use/`), licensed under the MIT License (`Copyright (c) 2024 Gregor Zunic`).
All original copyright and permission notices are preserved in [LICENSE](LICENSE).
