# Local-First, Cloud AI-Second Promotion Flow

This flowchart visualizes the phased delivery strategy: proving business rules, SLA guardrails, and HTTP contracts locally at **\$0 cost** before promoting the exact same orchestration engine to **Azure AI Foundry**, **Dynamics 365 / Dataverse**, and **Microsoft Copilot Studio**.

```mermaid
flowchart TB
    subgraph Phase1["Phase 1: Local-First Verification (Current — 12/12 Passed)"]
        P1A["Unit & Contract Tests<br/>pytest -v (< 1s, $0)"]
        P1B["In-Memory Adapters<br/>InMemoryDataverse + InMemoryLLM"]
        P1C["FastAPI Local Server<br/>Swagger UI (/docs)"]
        P1A --> P1B --> P1C
    end

    Gate{"Quality Gate:<br/>All 12 pytest tests green?"}

    subgraph Phase2["Phase 2: Cloud AI-Second Promotion"]
        P2A["Toggle in app.py<br/>USE_LIVE_ADAPTERS=true (.env)"]
        P2B["Azure AI Foundry<br/>gpt-5-mini (JSON mode)"]
        P2C["Dynamics 365 / Dataverse<br/>Web API v9.2 (Entra ID)"]
        P2D["Copilot Studio Channel<br/>OpenAPI Custom Connector<br/>(via devtunnel / Container Apps)"]
        P2A --> P2B
        P2A --> P2C
        P2B --> P2D
        P2C --> P2D
    end

    Phase1 --> Gate
    Gate -->|Yes| Phase2
    Gate -->|No| P1A
```

## Quality Gate Principle

If a change breaks `pytest -v` locally, it does not promote to **Azure AI Foundry** or **Copilot Studio**. Live cloud services remain swappable outer-ring adapters—never hard dependencies of the domain core.