# 05 — Phase 2 Cloud Migration Guide

This document provides the step-by-step blueprint for promoting `D365-Multi-Agent-Orchestrator` from **Phase 1 (Local-First In-Memory)** to **Phase 2 (Live Cloud & Agentic Integration)** using **Microsoft Foundry Agents**, **Copilot Studio**, **Dynamics 365 / Dataverse**, **Microsoft Teams**, and **Azure Monitor / OpenTelemetry**.

Because the domain and orchestration layers strictly depend on `typing.Protocol` ports, **zero changes are required** in `src/orchestrator/domain/` or `src/orchestrator/agents/coordinator.py`.

---

## 1. Adapter Swap Matrix

Every Phase 1 in-memory fake maps 1-to-1 to a Phase 2 cloud adapter inside `src/orchestrator/adapters/`:

| Protocol Port | Phase 1 (In-Memory Fake) | Phase 2 (Live Cloud Adapter) | Target File |
| :--- | :--- | :--- | :--- |
| `CaseReader` | `InMemoryDataverse` | Dataverse Web API Client (OData v4) | `src/orchestrator/adapters/dataverse.py` |
| `CaseWriter` | `InMemoryDataverse` | Dataverse Web API Client (PATCH / POST) | `src/orchestrator/adapters/dataverse.py` |
| `TriageClassifier` | `InMemoryTriageClassifier` | Microsoft Foundry Triage Agent | `src/orchestrator/adapters/foundry_llm.py` |
| `ResolutionDrafter` | `InMemoryResolutionDrafter` | Microsoft Foundry Resolution Agent | `src/orchestrator/adapters/foundry_llm.py` |
| `SLAPolicyEngine` | Deterministic Python Engine | **Unchanged** (runs identically in cloud) | `src/orchestrator/domain/policies.py` |
| `ApprovalNotifier` | `InMemoryApprovalNotifier` | Microsoft Teams Webhook / Copilot Studio | `src/orchestrator/adapters/teams_notifier.py` |
| `AuditTracer` | `InMemoryAuditTracer` | Azure Monitor / OpenTelemetry Exporter | `src/orchestrator/adapters/telemetry.py` |

---

## 2. Environment Configuration (`.env.example`)

Create a `.env.example` template in the repository root (committed to Git) and copy it to a local `.env` file (ignored by `.gitignore`).

```env
# Runtime Mode Toggle ("in_memory" | "cloud")
ORCHESTRATOR_MODE=cloud

# Microsoft Dataverse / Dynamics 365
DATAVERSE_ORG_URL=https://<your-org>.crm.dynamics.com
DATAVERSE_TENANT_ID=<your-tenant-id>
DATAVERSE_CLIENT_ID=<your-client-id>
DATAVERSE_CLIENT_SECRET=<your-client-secret>

# Microsoft Foundry / Azure AI
AZURE_AI_PROJECT_ENDPOINT=https://<your-project>.services.ai.azure.com/api/projects/<project-name>
FOUNDRY_TRIAGE_AGENT_ID=<triage-agent-id>
FOUNDRY_RESOLUTION_AGENT_ID=<resolution-agent-id>

# Human-in-the-Loop (HITL) Notifications
TEAMS_APPROVAL_WEBHOOK_URL=<your-teams-webhook-url>

# Observability
APPLICATIONINSIGHTS_CONNECTION_STRING=<your-app-insights-connection-string>
```

> **Security Rule:** Never commit `.env`, client secrets, or webhook URLs. Verify `.gitignore` excludes `.env` and `.env.*` while keeping `!.env.example`.

---

## 3. Step-by-Step Implementation Checklist

### Step 1: Implement `src/orchestrator/adapters/dataverse.py`

* Authenticate using Microsoft Entra ID (`DefaultAzureCredential` or client credentials via MSAL).
* Implement `get_case(case_id)` using Dataverse Web API OData queries mapped to immutable `CaseRecord` schemas.
* Implement `save_resolution_note(case_id, proposal)` and `update_status(case_id, final_status, idempotency_key)` with idempotency header/key checks.
* Keep all HTTP/OData exception handling inside the adapter so domain contracts remain clean.

### Step 2: Implement `src/orchestrator/adapters/foundry_llm.py`

* Connect to the **Microsoft Foundry** project endpoint using the Azure AI Projects SDK.
* Implement `TriageClassifier` calling the hosted Triage Agent and strictly validating its JSON output into `TriageResult` via Pydantic v2.
* Implement `ResolutionDrafter` calling the hosted Resolution Agent and validating its output into `ResolutionProposal`.
* Apply retry/timeout policies for transient HTTP `429` or `5xx` errors.

### Step 3: Wire Approval Notifications (Teams / Copilot Studio)

* Implement `ApprovalNotifier.request_approval(case, proposal)` to post Adaptive Cards to Microsoft Teams or trigger a Copilot Studio / Power Automate approval flow when `SLAPolicyEngine` sets `requires_human_approval=True`.

### Step 4: Wire Observability (`AuditTracer`)

* Connect `AuditTracer.record_event(event_name, payload)` to **OpenTelemetry / Azure Monitor** so `trace_id`, `case_id`, SLA decisions, and latency metrics are queryable in Application Insights.

### Step 5: Environment-Driven Dependency Injection in `api/app.py`

* Toggle adapter wiring at startup based on `ORCHESTRATOR_MODE`:
  * `ORCHESTRATOR_MODE=in_memory` → instantiates `tests/in_memory/` fakes (default for local dev & CI).
  * `ORCHESTRATOR_MODE=cloud` → instantiates `src/orchestrator/adapters/` cloud clients.

---

## 4. Verification & Evaluation Gates (`tests/evals/`)

Before enabling auto-resolution in production:

1. **Contract Tests:** Run the existing `tests/unit/` suite against `in_memory` mode (`pytest -v`) to confirm zero regressions in core domain logic.
2. **Adapter Integration Tests:** Verify live Dataverse read/write round-trips against a sandbox D365 environment.
3. **Foundry Agent Evals (`tests/evals/`):**
   * Evaluate triage accuracy and confidence calibration on labeled sample cases.
   * Verify groundedness, tone, and policy adherence of drafted resolution replies.
   * Confirm that low-confidence and VIP cases **always** route to `PENDING_APPROVAL` and never bypass `SLAPolicyEngine`.

---

## 5. Git Branching Workflow

Keep `main` protected and always green on Phase 1 tests while building Phase 2:

```bash
git checkout -b feat/phase2-foundry-adapters
```

Promote adapters incrementally behind `ORCHESTRATOR_MODE` so you can merge and test each port (`dataverse.py`, `foundry_llm.py`, notifications, telemetry) independently.

---

## Related Documentation

* [01 — Hexagonal Architecture](01-hexagonal-architecture.md)
* [02 — Domain Model and Contracts](02-domain-model-and-contracts.md)
* [03 — Agent Orchestration and Routing](03-agent-orchestration-and-routing.md)
* [04 — Testing and Local-First Strategy](04-testing-and-local-first-strategy.md)
* [Local-First, Cloud-Second Strategy Diagram](../diagrams/03-local-first-cloud-second-strategy-diagram.md)