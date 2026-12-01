# WebPilot AI — Product Roadmap

WebPilot AI is developed in controlled milestones so each architectural layer is verified before adding the next.

---

## Milestone 1 — Foundation (Completed)
- Clean Git initialization on `main` preserving upstream Browser Use MIT license and notices.
- Documentation (`ARCHITECTURE.md`, `SECURITY.md`, `ROADMAP.md`) and WebPilot AI `README.md`.
- Isolated `webpilot/` FastAPI control plane (`GET /health`, `POST /api/tasks`, `GET /api/tasks/{task_id}`), safety policy, domain validation, and temporary `TaskStore`.

---

## Milestone 2 — Research Execution Engine (Completed)
- Strict task lifecycle state machine (`queued`, `running`, `completed`, `failed`, `cancelled`) and `POST /api/tasks/{task_id}/cancel`.
- Lightweight `asyncio` background worker (`ResearchTaskWorker`) with bounded concurrency and queue capacity limits.
- `BrowserUseExecutor` integrating `browser_use.Agent` and `browser_use.Browser` with `allowed_domains`, step-log tracking, timeouts, and cleanup.

---

## Milestone 2.1 — Source Provenance & Telemetry Hardening (Current / Completed)
- **Strict fail-closed source verification**: Confirmed navigations are recorded separately from model-generated text (`RunStats.urls` + successful non-error `ToolReturnPart`s); `TextPart` and `ToolCallPart` intent are ignored.
- **Zero fallback to unverified citations**: When navigation evidence is empty, zero verified sources or findings are returned.
- **Provenance states**: Distinguish `visited`, `content_extracted`, and `verified` source statuses, and require every `Finding` to reference an evidence-backed `relevant_url`.
- **Observability & cost capture**: Record token counts, `cost_usd`, `navigations_confirmed`, `navigation_errors`, and dropped unverified counts on `ExecutionMetadata`.

---

## Milestone 2.2 — Real-Browser Benchmark & Evaluation Harness (Current — Harness Ready, Live Run Pending API Key)
- Implemented `evaluation/` benchmark harness (`ControlledBenchmarkSite`, JSON/Markdown report generator, and opt-in `WEBPILOT_RUN_LIVE_TEST=1` runner) covering factual controlled-site research, multi-page permitted-domain research, adversarial prompt-injection pages, and lifecycle checks (`max_steps`, `timeout`, `cancellation`, `lifespan` shutdown, and cleanup).
- Deterministic controlled-fixture benchmark and mocked tests pass; live Chromium + LLM benchmark execution remains pending until a local `.env` LLM API key is configured.

---

## Milestone 3 — PostgreSQL Persistence & Durable TaskStore (Completed)
- Implemented `SqlAlchemyTaskStore` (`webpilot/services/storage.py`) with normalized `webpilot_tasks`, `webpilot_findings`, and `webpilot_sources` tables supporting PostgreSQL (`postgresql+psycopg`) and SQLite.
- Added startup recovery (`recover_interrupted_tasks`) to fail orphaned `running` tasks and re-dispatch `queued` tasks, plus `GET /api/system/status` and `GET /api/evaluation`.

---

## Milestone 4 — Execution Security Isolation, Auth & Quotas
- Containerized / VM-isolated browser workers with non-root execution, network egress controls, and ephemeral browser profiles.
- API authentication, rate limiting, and per-user task quotas.

---

## Milestone 5 — Next.js Command Center (Completed)
- Implemented `frontend/` Next.js + TypeScript + Tailwind CSS dashboard with task creation, report history, live polling, evidence/provenance inspection, Markdown/JSON exports, and the M2.2 Benchmark & Provenance view.

---

## Milestone 6 — Live Browser Observability
- WebSocket / SSE stream for live current URL, step timeline, screenshots, and error traces.

---

## Milestone 7 — Deep Research, Comparison & Approval Workflows
- Evidence-first comparison tables, quick vs. deep research budgets, and human-in-the-loop approval checkpoints.

---

## Milestone 8 — Multi-Model Benchmarking & Production Deployment
- Side-by-side OpenAI / Anthropic / Google evaluation dashboard, Docker Compose production deployment, and CI.
