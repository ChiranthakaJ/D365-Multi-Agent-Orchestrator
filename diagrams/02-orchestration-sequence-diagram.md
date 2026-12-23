# End-to-End Orchestration Sequence

This sequence diagram traces a `POST /cases/{case_id}/orchestrate` request through idempotency gating, `TriageAgent`, deterministic SLA evaluation, `ResolutionAgent`, human-in-the-loop (HITL) approval routing, and audit tracing.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Caller (Swagger / TestClient / Copilot Studio)
    participant API as FastAPI (app.py)
    participant Coord as CaseOrchestratorCoordinator
    participant DV as CaseReader / CaseWriter<br/>(InMemory or Dataverse)
    participant Triage as TriageAgent<br/>(-> TriageClassifier)
    participant SLA as DefaultSLAPolicyEngine
    participant Draft as ResolutionAgent<br/>(-> ResolutionDrafter)
    participant Notify as ApprovalNotifier<br/>(InMemory or Teams Webhook)
    participant Audit as AuditTracer

    Client->>API: POST /cases/{case_id}/orchestrate
    API->>Coord: orchestrate(case_id)
    Coord->>DV: get_case(case_id)

    alt Case Not Found
        DV-->>Coord: None
        Coord-->>API: raise CaseNotFoundError
        API-->>Client: HTTP 404 Not Found
    else Already Processed (Idempotency)
        DV-->>Coord: CaseRecord (status = RESOLVED)
        Coord-->>API: OrchestrationOutcome (rule = idempotency_skip)
        API-->>Client: HTTP 200 OK
    else Ready for Orchestration
        DV-->>Coord: CaseRecord (status = NEW)
        Coord->>Audit: record_event("orchestration_started")
        Coord->>Triage: run(case)
        Triage-->>Coord: TriageResult (priority, confidence)
        Coord->>SLA: evaluate(case, triage)
        SLA-->>Coord: SLADecision (requires_human_approval, rule_triggered)
        Coord->>Draft: run(case, triage, sla)
        Draft-->>Coord: ResolutionProposal
        Coord->>DV: save_resolution_note(case_id, proposal)

        alt Human Approval Required (VIP Critical or Low Confidence)
            Coord->>Notify: request_approval(case, proposal)
            Coord->>DV: update_status(PENDING_APPROVAL, idempotency_key)
        else Auto-Resolvable (Standard / High Confidence)
            Coord->>DV: update_status(RESOLVED, idempotency_key)
        end

        Coord->>Audit: record_event("orchestration_completed")
        Coord-->>API: OrchestrationOutcome
        API-->>Client: HTTP 200 OK
    end
```

## Guardrails Highlighted

* **Idempotency Skip:** Repeated orchestration requests on already-resolved cases short-circuit safely with zero redundant LLM calls.
* **Deterministic SLA Gate:** Probabilistic `TriageResult` outputs are always validated by `DefaultSLAPolicyEngine` before any case status mutation or customer communication occurs.