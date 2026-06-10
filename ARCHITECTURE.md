# Architecture

## Design Principles

- Deterministic logic first: scoring and gap detection are implemented in Python, not by the LLM.
- AI as explainer only: the model is limited to narrative generation from structured evidence.
- Mock first: the platform runs with no Azure credentials and seeded Sentinel evidence.
- Auditability first: assessment outputs are stored locally and every run is audit-logged.

## Runtime Components

### Backend

- `src/main.py`: FastAPI app and health endpoints
- `src/api/routes/assessment.py`: assessment routes
- `src/orchestrator.py`: coordinates the full assessment lifecycle
- `src/storage.py`: persists reports under `reports/`

### Compliance Engine

- `src/compliance/gap_analyzer.py`: deterministic telemetry and policy checks
- `src/compliance/scoring_engine.py`: deterministic 0-100 readiness scoring
- `src/compliance/policy_evaluator.py`: policy governance evidence checks

### Integrations

- `src/sentinel/client.py`: mock seed mode or Azure Log Analytics mode
- `src/ai/openai_client.py`: mock narrative mode or Azure OpenAI mode
- `src/ai/safe_llm.py`: prompt-injection guard and structured prompt assembly

### Presentation

- `ui.py`: Streamlit entrypoint
- `src/dashboard.py`: dashboard rendering, charts, walkthrough, and API client fallback

## Persistence

- `reports/latest_assessment.json`: current report
- `reports/assessment_history.json`: recent run history
- `reports/audit.log`: audit trail

## Azure Evolution Path

1. Replace mock Sentinel with live Log Analytics queries.
2. Store secrets in Key Vault and use managed identity.
3. Deploy API and UI containers to Azure Container Apps.
4. Persist reports in Azure Storage if required.

