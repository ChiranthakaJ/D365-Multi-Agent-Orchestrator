# 04 — Phase 1 End-to-End Verification Guide (Swagger UI)

This guide walks through the manual end-to-end verification of **`D365-Multi-Agent-Orchestrator`** during **Phase 1 (Local-First, In-Memory)** using Swagger UI at `http://127.0.0.1:8000/docs`.

Before starting, ensure the local server is running:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn orchestrator.api.app:app --reload
```

---

## Verification Matrix

| Test Case | Scenario | Endpoint(s) | Expected Outcome |
| :--- | :--- | :--- | :--- |
| **Health Check** | Server liveness | `GET /health` | `200 OK` (`{"status": "ok", ...}`) |
| **Test Case A** | Standard happy path (Auto-Resolve) | `POST /cases` → `POST /cases/CASE-1001/orchestrate` | `201 Created` → `200 OK` (`final_status: "resolved"`) |
| **Test Case B** | VIP / Critical SLA Escalation (HITL Guardrail) | `POST /cases` → `POST /cases/CASE-2002/orchestrate` | `201 Created` → `200 OK` (`final_status: "pending_approval"`) |
| **Test Case C** | Idempotency on repeated orchestration | `POST /cases/CASE-2002/orchestrate` (re-run) | `200 OK` (consistent state, no `500` error) |
| **Test Case D** | Missing case error handling | `POST /cases/3003/orchestrate` | `404 Not Found` (clean domain exception mapping) |

---

## 1. Test Case A — Standard Case (Happy Path / Auto-Resolve)

Standard low-risk cases should pass through triage, SLA evaluation, and proposal drafting without triggering human-in-the-loop (HITL) approval.

### Step 1: Create `CASE-1001` (`POST /cases`)

```json
{
  "case_id": "CASE-1001",
  "title": "Password reset request",
  "description": "User forgot their portal password and needs a standard reset link.",
  "customer_tier": "standard"
}
```

* **Expected Status:** `201 Created`
* **Key Response Fields:** `"status": "new"`, `"idempotency_key": "idem-CASE-1001"`

![Create CASE-1001 in Swagger UI](../screenshots/guides/Phase1-TestA-Create-CASE-1001.png)

### Step 2: Orchestrate `CASE-1001` (`POST /cases/{case_id}/orchestrate`)

Enter **`CASE-1001`** in the `case_id` parameter field and click **Execute**.

* **Expected Status:** `200 OK`
* **Observed Outcome:**
  * `triage`: `category: "general_inquiry"`, `priority: "normal"`, `confidence: 0.9`
  * `sla`: `rule_triggered: "default_standard_sla"`, `target_response_minutes: 480`, `sla_breach_risk: false`, `requires_human_approval: false`
  * `proposal`: `action_type: "auto_reply"`, `approved: true`
  * **`final_status`: `"resolved"`**

![Orchestrate CASE-1001 in Swagger UI](../screenshots/guides/Phase1-TestA-Orchestrate-CASE-1001.png)

---

## 2. Test Case B — VIP Case (SLA Escalation / HITL Guardrail)

VIP cases involving service outages must be gated by the deterministic `SLAPolicyEngine` and halted for human approval rather than auto-resolved.

### Step 1: Create `CASE-2002` (`POST /cases`)

> **JSON Tip:** Ensure property names (left side) and string values (right side) are enclosed in double quotes with commas between fields to avoid `422 Unprocessable Content`.

```json
{
  "case_id": "CASE-2002",
  "title": "Production outage on checkout",
  "description": "Enterprise customer cannot complete transactions. Revenue impacted.",
  "customer_tier": "vip"
}
```

* **Expected Status:** `201 Created`
* **Key Response Fields:** `"customer_tier": "vip"`, `"status": "new"`, `"idempotency_key": "idem-CASE-2002"`

![Create CASE-2002 in Swagger UI](../screenshots/guides/Phase1-TestB-Create-CASE-2002.png)

### Step 2: Orchestrate `CASE-2002` (`POST /cases/{case_id}/orchestrate`)

Enter **`CASE-2002`** in the `case_id` parameter field and click **Execute**.

* **Expected Status:** `200 OK`
* **Observed Outcome:**
  * `triage`: `category: "service_outage"`, `priority: "critical"`, `confidence: 0.95`
  * `sla`: `rule_triggered: "vip_enterprise_critical_escalation"`, `target_response_minutes: 15`, `sla_breach_risk: true`, **`requires_human_approval: true`**
  * `proposal`: `action_type: "escalate_for_approval"`, **`approved: false`**
  * **`final_status`: `"pending_approval"`**

![Orchestrate CASE-2002 in Swagger UI](../screenshots/guides/Phase1-TestB-Orchestrate-CASE-2002.png)

---

## 3. Test Case C — Idempotency Check

Click **Execute** on `POST /cases/CASE-2002/orchestrate` multiple times without modifying or recreating the case.

* **Expected Status:** `200 OK` (no `500 Internal Server Error`)
* **Observed Outcome:** Returns the exact same deterministic state (`"final_status": "pending_approval"`, `"rule_triggered": "vip_enterprise_critical_escalation"`, `"approved": false`) with a fresh request-level `trace_id` for observability.

![Idempotency check on CASE-2002 in Swagger UI](../screenshots/guides/Phase1-TestC-Idempotency-CASE-2002.png)

---

## 4. Test Case D — Missing Case Error Handling

Enter a non-existent or mistyped ID (e.g., **`CASE-3003`** instead of `CASE-1001`) in `POST /cases/{case_id}/orchestrate` and click **Execute**.

* **Expected Status:** `404 Not Found`
* **Observed Response:**

```json
{
  "detail": "Case '3003' was not found."
}
```

![404 Not Found for missing case in Swagger UI](../screenshots/guides/Phase1-TestD-Missing-Case-404.png)

> **Note:** Because Phase 1 uses an in-memory store (`InMemoryDataverse`), saving a source file triggers `uvicorn --reload` and wipes any previously created cases. If you unexpectedly receive a `404` for a case you created earlier, re-run `POST /cases` first.

---

## Swagger UI & Testing Gotchas

Keep these four practical details in mind when running manual tests in Swagger UI:

1. **Strict JSON Syntax (`422 Unprocessable Content`):** Unlike JavaScript objects, strict JSON requires **double quotes around both property names (left side) and string values (right side)**, plus trailing commas between all lines except the last. Missing quotes or commas will trigger a `422` decode error.
2. **Live `Server response` vs. Static `Responses` Schema:** Swagger UI always stacks the static OpenAPI documentation (`Responses`) directly below your live execution output (`Server response`). Seeing `422 Validation Error` or `"case_id": "string"` in the lower section is just the schema template—always check the **`Server response`** block for your actual HTTP status code and JSON body.
3. **Exact Key Matching & Volatile In-Memory Store:** Path parameters like `{case_id}` must match the created record **exactly** (e.g., `CASE-1001`, not `1001`). In addition, because Phase 1 uses `InMemoryDataverse`, saving any source file triggers `uvicorn --reload` and **wipes all previously created cases**. If you unexpectedly get a `404`, re-run `POST /cases` first.
4. **Full-Loop Orchestration Semantics:** `POST /cases/{case_id}/orchestrate` executes the **entire triage → SLA → proposal loop** in a single synchronous call. Low-risk standard cases move directly to `"resolved"` (not `"triaged"`), while VIP/critical cases stop at `"pending_approval"`. Repeated calls on an already-processed case returning `200 OK` with the same state (and a fresh `trace_id`) is the expected idempotent behavior.