# Threat Model

## Assets

- Compliance assessment reports
- Azure OpenAI credentials
- Sentinel workspace identifiers
- Policy evidence artifacts

## Trust Boundaries

- Browser to Streamlit UI
- Streamlit UI to FastAPI API
- FastAPI to Azure Monitor and Azure OpenAI
- Local filesystem persistence under `reports/`

## Primary Risks

### Prompt Injection

Risk:
Untrusted text could try to alter model behavior.

Mitigation:
`src/ai/safe_llm.py` checks for known prompt-injection phrases and only sends structured evidence to the model.

### Evidence Fabrication

Risk:
An LLM could invent facts or scores.

Mitigation:
Scoring and gap detection are deterministic. The model generates explanation only.

### Secret Exposure

Risk:
Credentials are committed or leaked in logs.

Mitigation:
No hardcoded secrets, `.env` for local use, and Azure-ready settings for Key Vault and managed identity.

### Monitoring Blind Spots

Risk:
Logging appears healthy when required tables are missing or stale.

Mitigation:
Gap analysis explicitly checks missing sources, freshness, connector failures, orphaned alerts, and retention.

### Report Tampering

Risk:
Stored reports are changed without trace.

Mitigation:
Every assessment run writes a separate report artifact and an audit log entry.

