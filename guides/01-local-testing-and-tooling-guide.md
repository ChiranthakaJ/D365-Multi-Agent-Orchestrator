# 01 — Local Testing & Tooling Guide (`pytest` & `uvicorn`)

This guide explains the core developer commands used to verify and run **`D365-Multi-Agent-Orchestrator`** locally during **Phase 1 (Local-First, In-Memory)**—and how developer guides fit alongside architecture docs and future production runbooks.

---

## 1. Quick Reference

| Command | Purpose | When to Use |
| :--- | :--- | :--- |
| `pytest -v` | Automated unit test runner with verbose output | Prove domain policies, agents, and API contracts work after any code change |
| `uvicorn orchestrator.api.app:app --reload` | Local ASGI web server with auto-reload | Start the FastAPI app to test endpoints interactively via Swagger UI (`/docs`) or HTTP clients |

> **In short:** Run **`pytest -v`** to *prove the code works automatically*, and run **`uvicorn`** to *start the app and interact with it manually*.

---

## 2. `pytest -v` — Automated Verification

* **`pytest`** is Python's test runner. It automatically discovers and executes all unit tests inside `tests/unit/` (`test_api.py` and `test_coordinator.py`) against the Phase 1 in-memory fake adapters (`InMemoryDataverse`, `InMemoryTriageClassifier`, `InMemoryResolutionDrafter`).
* **`-v` (verbose)** prints the **exact name and status (`PASSED` / `FAILED`)** of every single test function on its own line rather than compact dots (`............`).

### Usage

```powershell
# Activate virtual environment first (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Run the full unit test suite with verbose output
pytest -v
```

### What It Verifies

* Standard auto-resolution happy paths
* Mandatory VIP escalation guardrails (`SLAPolicyEngine`)
* Low-confidence human-in-the-loop (HITL) routing via `ApprovalNotifier`
* Idempotency checks on already-processed cases
* Missing case and write-failure error handling
* FastAPI endpoint contracts and HTTP status codes

---

## 3. `uvicorn` — Running the Live API Server

* **`uvicorn`** is an **ASGI web server** that listens on a network port and handles incoming HTTP requests. FastAPI defines your routes, but it requires a server like `uvicorn` to actually serve them.

### Command Breakdown

```powershell
uvicorn orchestrator.api.app:app --reload
```

| Segment | Meaning |
| :--- | :--- |
| `orchestrator.api.app` | Python module path pointing to `src/orchestrator/api/app.py` |
| `:app` | The FastAPI application instance named `app` inside that file |
| `--reload` | Watches source files and automatically restarts the server on save (local dev only) |

### Interactive Testing (Swagger UI)

Once running, open your browser to:

* **Base URL:** `http://127.0.0.1:8000`
* **Swagger UI:** `http://127.0.0.1:8000/docs`

From Swagger UI, you can manually send demo JSON payloads to your endpoints (e.g., creating cases and triggering `POST /cases/{case_id}/orchestrate`) and inspect the structured responses in real time.

---

## 4. Repository Documentation Taxonomy (`docs/` vs `guides/` vs `runbooks/`)

To keep the repository organized as it grows from Phase 1 into Phase 2:

| Directory | Audience / Focus | Example Content |
| :--- | :--- | :--- |
| **`docs/`** | Architecture & Design (*why*) | Hexagonal architecture, domain contracts, agent routing, Phase 2 migration blueprint |
| **`guides/`** | Developer How-To (*how to build & test*) | `pytest -v`, `uvicorn`, local virtual environment setup, devtunnel usage |
| **`runbooks/`** | Production Operations (*how to run & fix*) | Reserved for Phase 2 live ops (e.g., Dataverse `429` throttling recovery, rotating Foundry credentials) |