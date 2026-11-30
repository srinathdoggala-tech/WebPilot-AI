# WebPilot AI — Security & Trust Model

This document defines the security boundaries, current safeguards, known limitations, and container isolation requirements for WebPilot AI.

> **Important Notice (Milestone 1):** Docker is currently unavailable in this development environment, and Milestone 1 does not yet run containerized workers. **Local browser and Python REPL execution is NOT a secure sandbox.** Never run untrusted prompts or untrusted web workloads with host-level credentials or unrestricted local access.

---

## 1. Agent Trust Boundaries

WebPilot AI operates across four distinct trust zones:

1. **User / Client Boundary (Untrusted Input)**: Task prompts, optional domain lists, and API inputs must be validated and bounded before queuing.
2. **Control Plane (`webpilot/` FastAPI API)**: Validates schemas, enforces read-only policies and domain allowlists, manages task state, and holds configuration—never exposes secrets in responses or logs.
3. **Execution Plane (`browser_use` Agent + Python REPL + Chrome)**: Executes LLM-generated Python against Chrome DevTools Protocol (CDP). Because the LLM reacts to untrusted web pages, this plane must be treated as **partially compromised / untrusted** during execution.
4. **External Web & LLM Providers**: Arbitrary web content can contain adversarial prompt injections; LLM responses can emit unsafe code or unintended actions.

---

## 2. API Key & Secret Protection

- **Environment-only configuration**: LLM keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `BROWSER_USE_API_KEY`) and future database/auth secrets are read exclusively from environment variables or a local `.env` file.
- **Git hygiene**: `.gitignore` excludes `.env`, `secrets.env`, `credentials.json`, `token.json`, and cookie files (`cookies.json`, `browser_cookies.json`).
- **No secret logging**: Logging configuration must never print environment variables, API keys, authorization headers, or raw `.env` contents.
- **No hardcoded keys**: Source files and tests must never contain real credentials.

---

## 3. Read-Only Task Policy (Milestone 1+)

Until the Human Approval System (Milestone 6) and containerized sandboxing (Milestone 7) are implemented, WebPilot AI restricts tasks strictly to **read-only research**:

- **Allowed**: Searching public information, reading documentation/job listings/articles, summarizing findings, returning verified source URLs.
- **Rejected at API validation**: Tasks requesting consequential side effects, including:
  - Purchasing, checkout, payments, bookings, or financial transactions
  - Sending emails, DMs, messages, posts, or comments
  - Creating, deleting, or modifying accounts, passwords, or settings
  - Submitting forms, applications, or mutations on external sites

> Keyword/heuristic policy checks at the API layer are a **first-line guardrail**, not a complete defense against adversarial phrasing or indirect prompt injection.

---

## 4. Domain Restrictions & Their Limits

- Every task has an explicit `allowed_domains` list.
- If omitted by the caller, WebPilot AI applies a **small, explicit safe default allowlist** (configured in `webpilot/config.py`) rather than allowing unrestricted `*` browsing.
- Domain strings are strictly validated (valid hostname format, no schemes/paths/ports/wildcards unless explicitly supported, no IP literals or `localhost`/internal hostnames).

**Why domain restrictions alone are NOT a sandbox:**
- Allowed sites can host third-party scripts, embeds, or open redirects to disallowed targets.
- DNS rebinding or server redirects can bypass naive hostname checks unless enforced at the network/proxy layer.
- A domain allowlist does not restrict what a Python REPL worker can access on the local filesystem or local network (`127.0.0.1`, metadata endpoints, LAN).

---

## 5. Browser Session Risks

- **Shared profiles / cookies**: Reusing a user's regular browser profile exposes logged-in sessions (email, banking, cloud consoles, GitHub) to agent actions and prompt injection.
- **Session isolation requirement**: Future execution milestones must launch ephemeral, clean browser contexts per task (no persistent personal cookies unless explicitly scoped and approved).
- **Sensitive page capture**: Screenshots and DOM logs may capture sensitive data if a session touches authenticated pages; retention and access controls are required before production use.
- **Benchmark harness scope**: `evaluation/benchmark.py` runs an ephemeral `127.0.0.1:<port>` HTTP fixture server using `allow_local_test_hosts=True` and `block_ip_addresses=False` scoped strictly to that local port. Production `POST /api/tasks` and `BrowserUseExecutor` keep `block_ip_addresses=True` and `allow_local_test_hosts=False` so `localhost` and raw IPs remain blocked.

---

## 6. Prompt Injection Risks

Web pages visited by the browser agent are **untrusted input**:
- Hidden text, HTML comments, ARIA labels, or adversarial page copy can instruct the LLM to ignore its task, visit malicious URLs, or attempt to exfiltrate environment secrets.
- Mitigations required across milestones:
  1. Strict separation of system instructions from page content (`extend_system_message` explicitly treats page content as untrusted data).
  2. Server-side source provenance verification (`result_parser.py`) ignores model-generated text/tool-call URLs, blocks failed/blocked tool outputs, and fails closed when navigation evidence is absent (`evaluation/fixtures.py` includes an adversarial prompt-injection scenario).
  3. Network-level egress allowlisting (not just prompt-level domain hints).
  4. Read-only mode by default; human approval gates for any state-changing action.
  5. Never mounting host credentials or sensitive files into the agent execution environment.

---

## 7. Risks of Executing Model-Generated Python

The upstream Browser Use 1.0 architecture executes model-generated Python inside a persistent REPL worker (`browser_use/repl/worker.py`).
- Python code in a local process can inspect environment variables, read/write local files, spawn subprocesses, or probe local network sockets unless isolated by OS/container boundaries.
- Even when `browser_use` redacts known `sensitive_data` from certain output channels, **local execution is NOT a secure sandbox**.
- Therefore:
  - Do not run the agent on untrusted inputs on a machine with sensitive data or production credentials.
  - Do not grant elevated/admin privileges to the backend or worker process.

---

## 8. Future Docker Isolation Requirements

Before deploying WebPilot AI to handle untrusted prompts or multi-user workloads (Milestone 7), agent workers and browsers must run inside isolated containers with:

1. **Container-per-task or hardened worker pool**: Separate the FastAPI control plane from the Browser Use + Chrome execution container.
2. **Non-root execution**: Run worker and browser processes as an unprivileged UID/GID with dropped Linux capabilities (`--cap-drop=ALL`) and `no-new-privileges`.
3. **Filesystem & resource limits**: Read-only root filesystem (writable `/tmp` only with size caps), strict CPU, memory, PID, and wall-clock timeout limits.
4. **Network egress controls**: Dedicated internal Docker network with an egress proxy enforcing the task's domain allowlist and blocking RFC1918 private networks, `127.0.0.1`, and cloud metadata IPs (`169.254.169.254`).
5. **No Docker socket mounting**: Never mount `/var/run/docker.sock` into an agent container.
6. **Minimal secret surface**: Inject only the scoped LLM proxy token (or route LLM calls through the control-plane gateway) so the worker container never holds raw provider API keys.
