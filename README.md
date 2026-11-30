# WebPilot AI

**Autonomous Browser Research & Workflow Automation Platform**

WebPilot AI is an application platform built on top of the open-source [Browser Use](https://github.com/browser-use/browser-use) engine (`browser_use/`). It provides a FastAPI control plane, read-only safety guardrails, asynchronous background execution, structured research results with verified source URLs, and a staged path toward PostgreSQL persistence, live browser observability, human-in-the-loop approvals, and containerized execution.

> **Current Status — Milestone 2 (Research Execution Engine):** WebPilot AI accepts read-only research tasks, queues and executes them asynchronously via `browser_use.Agent`, tracks live step progress, enforces domain allowlists and timeouts, and returns structured `ResearchResult` payloads or sanitized errors. Persistent database storage, WebSockets, and the Next.js dashboard are planned for upcoming milestones.

---

## Problem Statement

Open-source browser agent libraries provide powerful low-level browser automation, but building a dependable product around an agent engine requires:
- Validated task submission, read-only guardrails, and domain allowlists before launching a browser
- Asynchronous background execution with concurrency bounds, timeouts, cancellation, and cleanup
- Structured findings paired with verified visited source URLs rather than unverified text dumps
- Clear trust boundaries separating control-plane secrets from untrusted web pages and model-generated Python

WebPilot AI implements this control plane in an isolated `webpilot/` namespace while keeping the upstream `browser_use/` engine intact.

---

## Features

### Implemented (Milestones 1–2)
- **FastAPI Control Plane (`webpilot/`)**: `GET /health`, `POST /api/tasks`, `GET /api/tasks/{task_id}`, and `POST /api/tasks/{task_id}/cancel`.
- **Asynchronous Background Worker (`ResearchTaskWorker`)**: Bounded concurrency (`WEBPILOT_MAX_CONCURRENT_TASKS`), bounded queue capacity (`WEBPILOT_MAX_QUEUED_TASKS`), safe cancellation, and graceful shutdown.
- **Browser Use Integration (`BrowserUseExecutor`)**: Uses `browser_use.Agent` + `browser_use.Browser` (`chromium` or `cloud`) with `allowed_domains`, `block_ip_addresses=True`, `max_steps`, `timeout_seconds`, live step-log observation, and guaranteed resource cleanup.
- **Structured Research Results (`ResearchResult`)**: Extracts summary, findings, verified visited `sources` (filtered against visited URLs and `allowed_domains`), and `execution_metadata`.
- **Read-Only Safety Policy & Secret Protection**: Rejects consequential actions (purchases, sending messages/emails, account changes, form/job submissions) and redacts API keys from logs and sanitized errors.

### Planned (Milestones 3–7)
- **Milestone 3**: PostgreSQL + SQLAlchemy task persistence and Redis task queue.
- **Milestone 4–5**: Next.js + TypeScript dashboard and WebSocket live browser monitoring.
- **Milestone 6–7**: Workflow templates, human approval checkpoints, evaluation harness, cost analytics, and Docker container isolation.

---

## Architecture

```text
webpilot/                       # WebPilot AI control plane & execution layer
├── config.py                   # Env config, execution limits, secret redaction
├── main.py                     # FastAPI app factory, lifespan, exception handlers
├── api/routes.py               # /health and /api/tasks endpoints
├── schemas/
│   ├── tasks.py                # Lifecycle & API request/response schemas
│   └── research.py             # Structured ResearchResult, Finding, Source schemas
└── services/
    ├── research.py             # Safety policy, domain validation, lifecycle TaskStore
    ├── worker.py               # Asyncio background worker with bounded concurrency
    ├── agent_executor.py       # BrowserUseExecutor wrapping browser_use.Agent/Browser
    └── result_parser.py        # Result extraction & source URL allowlist verification

browser_use/                    # Upstream open-source browser agent engine (MIT, untouched)
docs/                           # Architecture, security model, and roadmap
tests/product/                  # Automated API, executor, worker, and opt-in live tests
tests/ci/                       # Upstream Browser Use CI tests
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for details.

---

## Technology Stack

- **Control Plane & Execution**: Python 3.11+, FastAPI, Pydantic v2, Uvicorn, Asyncio
- **Browser Engine (Upstream)**: `browser-use` 1.0.10 (`Pydantic AI`, `browser-harness`, CDP)
- **Tooling & Testing**: `uv`, `pytest`, `httpx`, `ruff`, `pyright`
- **Planned Layers**: PostgreSQL, SQLAlchemy, Redis, Next.js (TypeScript, Tailwind CSS, shadcn/ui), Docker

---

## Installation

Prerequisites: Python 3.11+ (3.12 recommended per `.python-version`), [`uv`](https://docs.astral.sh/uv/), and a local Chrome/Chromium/Edge installation for `WEBPILOT_BROWSER_MODE=chromium` (or a Browser Use API key for `cloud`).

```bash
uv sync --all-extras
```

---

## Configuration

Copy `.env.example` to `.env` for local runs and configure at least one LLM provider API key (never commit `.env`):

| Variable | Default | Description |
| --- | --- | --- |
| `OPENAI_API_KEY` | — | OpenAI key (used automatically when `WEBPILOT_LLM_PROVIDER=auto`) |
| `ANTHROPIC_API_KEY` | — | Anthropic key |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` | — | Google Gemini key |
| `BROWSER_USE_API_KEY` | — | Browser Use gateway / cloud browser key |
| `WEBPILOT_LLM_PROVIDER` | `auto` | `auto`, `openai`, `anthropic`, `google`, or `browser_use` |
| `WEBPILOT_LLM_MODEL` | provider default | Optional explicit model name (e.g. `gpt-4o-mini`, `gemini-2.5-flash`) |
| `WEBPILOT_BROWSER_MODE` | `chromium` | `chromium` (local) or `cloud` |
| `WEBPILOT_BROWSER_HEADLESS` | `true` | Run local Chromium headless |
| `WEBPILOT_MAX_STEPS` | `12` | Default max steps per research task (1–50) |
| `WEBPILOT_TASK_TIMEOUT_SECONDS` | `120` | Default timeout per task in seconds (10–900) |
| `WEBPILOT_MAX_CONCURRENT_TASKS` | `2` | Maximum concurrent browser runs |
| `WEBPILOT_MAX_QUEUED_TASKS` | `20` | Maximum queued + running tasks |
| `WEBPILOT_DEFAULT_ALLOWED_DOMAINS` | `en.wikipedia.org,arxiv.org,github.com,docs.python.org,pypi.org` | Default safe domain allowlist |

---

## Usage

Start the WebPilot AI FastAPI server:

```bash
uv run uvicorn webpilot.main:app --reload
```

Submit a read-only research task:

```bash
curl -X POST http://127.0.0.1:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Research the latest developments in open-source AI agent frameworks and provide official source links.",
    "allowed_domains": ["github.com", "ai.pydantic.dev", "docs.python.org", "pypi.org"]
  }'
```

Poll task progress and structured results:

```bash
curl http://127.0.0.1:8000/api/tasks/<task_id>
```

Cancel a queued or running task:

```bash
curl -X POST http://127.0.0.1:8000/api/tasks/<task_id>/cancel
```

Run mocked product tests and quality checks:

```bash
uv run pytest tests/product -v
uv run ruff check webpilot tests/product
uv run pyright webpilot tests/product
```

Run the optional live research test (requires an LLM API key and local Chromium):

```powershell
$env:WEBPILOT_RUN_LIVE_TEST = "1"
uv run pytest tests/product/test_live_research.py -v
```

---

## Security Limitations

- **Local execution is NOT a secure sandbox.** Docker is not yet configured; `browser_use` executes model-generated Python in a local REPL worker process.
- **Domain allowlists are not a network sandbox.** Per `browser_use/domains.py`, `DomainRules` guards main-frame navigations and REPL helpers, not subresource fetches or Python networking.
- **Read-only policy only:** Requests involving purchases, sending messages/emails, account changes, or form/job submissions are rejected before queuing.
- **Temporary in-memory state:** Tasks are lost on process restart until Milestone 3 adds PostgreSQL.

Read [docs/SECURITY.md](docs/SECURITY.md) before running live tasks.

---

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

---

## Upstream Attribution & License

WebPilot AI is built around the open-source **Browser Use** engine (`browser_use/`), licensed under the MIT License (`Copyright (c) 2024 Gregor Zunic`).
Original copyright and permission notices are preserved in [LICENSE](LICENSE).
