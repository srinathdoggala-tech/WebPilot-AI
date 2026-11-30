# WebPilot AI — Product Roadmap

WebPilot AI is developed in controlled milestones so each architectural layer is tested and verified before adding the next.

---

## Milestone 1 — Foundation (Completed)
- Clean Git initialization on `main` preserving upstream Browser Use MIT license and notices.
- Documentation (`ARCHITECTURE.md`, `SECURITY.md`, `ROADMAP.md`) and WebPilot AI `README.md`.
- Isolated `webpilot/` FastAPI control plane (`GET /health`, `POST /api/tasks`, `GET /api/tasks/{task_id}`), safety policy, domain validation, and temporary `TaskStore`.

---

## Milestone 2 — Research Execution Engine (Current / Completed)
**Goal:** Execute real read-only research tasks asynchronously using the upstream `browser_use` engine.
- Strict task lifecycle state machine (`queued`, `running`, `completed`, `failed`, `cancelled`) and `POST /api/tasks/{task_id}/cancel`.
- Lightweight `asyncio` background worker (`ResearchTaskWorker`) with bounded concurrency and queue capacity limits.
- `BrowserUseExecutor` integrating `browser_use.Agent`, `browser_use.Browser`, read-only/prompt-injection instructions, `allowed_domains`, step-log progress tracking, timeouts, and guaranteed cleanup.
- Structured `ResearchResult` extraction (`summary`, `findings`, verified visited `sources`, `execution_metadata`) and sanitized error reporting.
- Mocked unit & integration test suite (`tests/product/`) plus opt-in live research test.

---

## Milestone 3 — Task State Management & Database (Next)
**Goal:** Replace temporary in-memory storage with durable persistence and queued execution.
- Introduce PostgreSQL + SQLAlchemy models and migrations for tasks, steps, sources, and errors.
- Add Redis + task queue (ARQ or Celery) for persistent worker dispatch, retries, and cancellation.
- Add task listing (`GET /api/tasks`) with pagination and status filtering.

---

## Milestone 4 — Next.js Dashboard
**Goal:** Deliver the user-facing WebPilot AI Command Center.
- Scaffold Next.js (TypeScript, Tailwind CSS, shadcn/ui) frontend.
- Core views: Overview, New Task, Research Results, and History.

---

## Milestone 5 — Live Browser Monitoring & WebSockets
**Goal:** Stream real-time execution visibility from the worker to the dashboard.
- Emit structured step events, current URL, status updates, and periodic screenshots over WebSockets.

---

## Milestone 6 — Workflow Templates & Human Approval System
**Goal:** Add reusable workflows and explicit human-in-the-loop governance.
- Ready-made research workflows and approval checkpoints before any consequential action.

---

## Milestone 7 — Evaluation, Observability & Production Deployment
**Goal:** Harden security, benchmark reliability, and prepare portfolio/production deployment.
- Automated evaluation harness in `evaluation/`, cost/token analytics, and Docker container isolation.
