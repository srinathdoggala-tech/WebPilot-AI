# WebPilot AI — Architecture

WebPilot AI is an autonomous browser research and workflow automation platform built around the open-source [Browser Use](https://github.com/browser-use/browser-use) engine (`browser_use/`).

> **Design principle:** Keep the upstream `browser_use/` engine intact with its original MIT attribution and build WebPilot AI's product API, execution worker, safety policies, persistence, and dashboard in isolated layers (`webpilot/`, and later a dedicated Next.js frontend).

---

## Implementation Status Overview

| Component | Status | Milestone | Notes |
| --- | --- | --- | --- |
| Upstream `browser_use` engine | **Available (Upstream)** | M0 | Intact in `browser_use/` |
| FastAPI backend (`webpilot/`) | **Implemented** | M1–M2 | `GET /health`, `POST /api/tasks`, `GET /api/tasks/{task_id}`, `POST /api/tasks/{task_id}/cancel` |
| Configuration & logging | **Implemented** | M1–M2 | Env-driven `Settings`, secret-redacting structured logging |
| Safety policy & domain validation | **Implemented** | M1–M2 | Read-only intent checks, explicit domain allowlist, fail-closed browser domain rules |
| Temporary in-memory task store | **Implemented (Temporary)** | M1–M2 | Thread-safe store with validated lifecycle transitions |
| Background research worker (`worker.py`) | **Implemented** | M2 | Async worker with bounded concurrency, cancellation, and error capture |
| Browser Use integration (`agent_executor.py`) | **Implemented** | M2 | `BrowserUseExecutor` wrapping `browser_use.Agent` + `Browser` |
| Structured result parser (`result_parser.py`) | **Implemented** | M2 | `ResearchResult` with findings, verified visited sources, and metadata |
| Product API & worker test suite (`tests/product/`) | **Implemented** | M1–M2.2 | Mocked executor/worker/API/benchmark tests + opt-in live benchmark test |
| Benchmark & evaluation harness (`evaluation/`) | **Implemented** | M2.2 | Controlled HTTP fixture site, adversarial prompt-injection test, JSON/MD reports |
| PostgreSQL + SQLAlchemy persistence | **Planned** | M3 | Durable task state, step history, and audit records |
| Redis task queue (ARQ / Celery) | **Planned** | M3 | Persistent distributed job queue and worker scaling |
| Next.js + TypeScript dashboard | **Planned** | M4 | Task Command Center, results view, and history |
| WebSocket event stream & live preview | **Planned** | M5 | Real-time URL, screenshots, execution steps, and status updates |
| Human approval checkpoints | **Planned** | M6 | Explicit user approval before any consequential action |
| Evaluation suite & Docker isolation | **Planned** | M7 | Benchmarks, usage/cost analytics, containerized worker sandboxing |

---

## Current Milestone 2 Pipeline

```mermaid
flowchart LR
    User["User / API Client"] -->|"POST /api/tasks"| FastAPI["FastAPI Backend (webpilot/api/routes.py)"]
    FastAPI --> Policy["Safety Policy & Allowlist Guard"]
    Policy --> Store["InMemoryTaskStore (Temporary)"]
    FastAPI --> Worker["ResearchTaskWorker (asyncio + Semaphore)"]
    Worker --> Executor["BrowserUseExecutor (webpilot/services/agent_executor.py)"]
    Executor --> Engine["browser_use.Agent + Browser"]
    Engine --> Chrome["Chromium / Cloud Browser (CDP)"]
    Engine --> LLM["Configured LLM Provider"]
    Executor --> Parser["Result & Source Verifier (result_parser.py)"]
    Parser --> Store
    User -->|"GET /api/tasks/{task_id}"| FastAPI
```

---

## Implemented Components (Milestones 1–2)

### 1. FastAPI Control Plane (`webpilot/`)
- **`webpilot/main.py`**: Application factory (`create_app`), `lifespan` worker shutdown hook, and sanitized exception handlers (`400`, `404`, `409`, `422`, `429`, `500`).
- **`webpilot/config.py`**: Typed `Settings` loaded from environment variables (LLM provider/model, browser mode, max steps, timeout, concurrency/queue limits) and `redact_secrets` / `SecretRedactingFilter`.
- **`webpilot/api/routes.py`**:
  - `GET /health` — service health, worker status, and concurrency limit metadata.
  - `POST /api/tasks` — validates task text, length limits, domain formats, and read-only safety policy; queues task and schedules background execution.
  - `GET /api/tasks/{task_id}` — returns live lifecycle status (`queued`, `running`, `completed`, `failed`, `cancelled`), step progress (`steps_completed`, `current_step`), structured `ResearchResult`, or sanitized `TaskError`.
  - `POST /api/tasks/{task_id}/cancel` — safely cancels a `queued` or `running` task.

### 2. Research Execution Layer (`webpilot/services/`)
- **`webpilot/services/research.py`**: Enforces read-only policy rules, bare-hostname domain validation, queue capacity checks, and strict lifecycle transitions (`ALLOWED_TRANSITIONS`) on `InMemoryTaskStore`.
- **`webpilot/services/worker.py`**: Lightweight `asyncio` background worker using `asyncio.Semaphore(max_concurrent_tasks)` so HTTP requests return immediately while browser runs stay bounded.
- **`webpilot/services/agent_executor.py`**: Connects to `browser_use.Agent` and `browser_use.Browser`, resolves configured LLM keys without logging secrets, forwards `browser_use.agent.loop` step logs per task via `ContextVar`, enforces timeouts, and always closes `Agent`/browser resources in `finally`.
- **`webpilot/services/result_parser.py`**: Parses `AgentHistoryList` (`structured_output` or safe fallback on malformed output), extracts confirmed browser navigation evidence exclusively from `RunStats.urls` and successful non-error `ToolReturnPart` outputs (ignoring model `TextPart`/`ToolCallPart`), fails closed when navigation evidence is absent, assigns `visited` / `content_extracted` / `verified` source statuses, drops findings lacking evidence-backed URLs, and records token/cost/navigation telemetry in `ExecutionMetadata`.

> **Known Security Limitation:** Per `browser_use/domains.py`, `DomainRules` restricts main-frame navigations and REPL helpers; it does not isolate subresource requests or Python REPL networking. Local execution is not a sandbox.

---

## Planned Components (Milestones 3–7)

1. **Task Persistence & Queue (M3)**: Replace `InMemoryTaskStore` and the single-process asyncio worker with PostgreSQL + SQLAlchemy and a Redis task queue.
2. **Next.js Frontend (M4–M5)**: TypeScript + Tailwind + shadcn/ui dashboard with WebSocket live browser monitoring.
3. **Human Approval & Templates (M6)**: Reusable workflows and human-in-the-loop approval checkpoints.
4. **Evaluation & Docker Isolation (M7)**: Benchmarks in `evaluation/`, cost/token analytics, and isolated non-root egress-filtered worker containers.
