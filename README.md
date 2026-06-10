# Sentinel AI Compliance Orchestrator

SACO is a mock-first compliance intelligence platform that ingests Microsoft Sentinel-style evidence, maps it to ISO 27001, HITRUST, and NIST controls, calculates readiness scores deterministically in Python, and uses AI only to explain the outcome in auditor-friendly language.

The repo runs locally without Azure credentials and can later be wired to Azure Monitor, Azure OpenAI, Key Vault, and Container Apps through the abstraction layers already in the codebase.

## What You Get

- FastAPI backend at `http://127.0.0.1:8000`
- Streamlit web app at `http://127.0.0.1:8501`
- Mock Sentinel evidence and AI governance policy evidence
- Deterministic gap analysis and scoring
- Audit-ready report persistence under `reports/`
- Docker, `make`, and one-click `./start.sh` workflows

## Quick Start

### Option 1: Docker

```bash
docker compose up --build
```

Legacy Docker Compose binary also works:

```bash
docker-compose up --build
```

Open:

- API docs: `http://127.0.0.1:8000/docs`
- Web app: `http://127.0.0.1:8501`

### Option 2: Local One-Click Start

```bash
chmod +x start.sh
./start.sh
```

To use a different Streamlit port:

```bash
./start.sh 8601
```

`start.sh` does all of the following:

- Creates `venv` if it does not exist
- Installs `requirements.txt`
- Creates `.env` from `.env.example` if needed
- Removes Python and Streamlit caches
- Kills any process already bound to the API and UI ports
- Starts the FastAPI backend and the Streamlit web app

### Option 3: Makefile

```bash
make setup
make dev
```

## Mock Mode and Azure Integration

By default `.env` sets `MOCK_MODE=true`, so the platform works immediately with no tenant-specific configuration.

When you are ready to connect live Azure services:

1. Set `MOCK_MODE=false`.
2. Provide `SENTINEL_WORKSPACE_ID`.
3. Provide `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, and optionally `AZURE_OPENAI_DEPLOYMENT`.
4. Run in an environment with Azure authentication available to `DefaultAzureCredential`.

### Live Integration Notes

- `src/sentinel/client.py` uses `azure-monitor-query` and `DefaultAzureCredential` for real Log Analytics queries.
- `src/ai/openai_client.py` uses `AsyncAzureOpenAI` for narrative generation.
- If live Azure connectivity is not configured correctly, SACO falls back to deterministic mock narratives instead of pretending the connection worked.

## Architecture

```text
Sentinel telemetry / mock seed data
        |
        v
GapAnalyzer (deterministic)
        |
        v
ScoringEngine (deterministic)
        |
        v
ComplianceAI (explanation only)
        |
        v
AssessmentRepository -> Streamlit UI / FastAPI API
```

## CISO Walkthrough

### Control Scope Clarification

Two ISO references matter here:

- `ISO/IEC 27001:2013` Annex A.12.4 addresses logging and monitoring. That 2013 edition was published in October 2013.
- `ISO/IEC 27001:2022` moved the equivalent logging concept to Annex A.8.15, published in October 2022.

This project uses the user-requested `A.12.4` label in its walkthrough because that is still how many audit programs refer to the legacy logging control.

`ISO/IEC 27001:2022` Annex A.5.1 is formally about information security policies. In SACO, that is implemented as AI-specific policy governance because the platform itself uses AI and therefore must prove that AI use is controlled by approved policy rather than informal practice.

### How SACO Solves ISO 27001 A.12.4 Logging

SACO addresses logging through deterministic checks against required telemetry sources and monitoring hygiene:

- It verifies required Sentinel tables exist and are producing data.
- It detects stale ingestion when data freshness falls outside the threshold.
- It flags connector health failures that break monitoring reliability.
- It identifies orphaned alerts that never become incidents.
- It validates retention periods so evidence survives audit windows.

This matters for a CISO because the platform does not simply say "logging is enabled." It proves whether log evidence is complete, fresh, reviewable, and retained well enough to support assurance and investigations. Every finding is tied to evidence IDs and persisted in a report.

### How SACO Solves ISO 27001 A.5.1 Policies for AI

SACO operationalizes AI policy governance in three ways:

- It validates a formal AI policy artifact for owner, approval, required sections, and review cadence.
- It constrains the LLM to explanation only. The model never scores controls and never invents evidence.
- It audit-logs each assessment run, so the organization can prove the policy is enforced through system behavior.

This is the key point: SACO does not rely on an AI policy document sitting in a folder. It turns policy expectations into executable control checks.

### Auditor Story

For an auditor or assessor, SACO can show:

- The policy artifact that governs AI use in the platform
- The telemetry evidence that proves logging coverage and health
- The deterministic algorithm used to calculate readiness
- The audit trail showing when assessments ran and what they produced

That gives the CISO a defensible narrative for both logging assurance and controlled AI usage.

## Why This MVP Does Not Use LangChain

LangChain is not necessary for the current design because the workflow is simple and security-sensitive:

- deterministic evidence collection
- deterministic scoring
- one bounded explanation step

Adding LangChain now would increase dependencies and abstraction without improving the trust model. It becomes more useful later if you want:

- multi-step agent workflows
- retrieval over large policy libraries
- tool-calling across multiple control frameworks
- long-running remediation copilots

For the current MVP and for Azure deployment later, the direct SDK approach is cleaner and easier to defend in an audit.

## Azure Web-App Direction

Yes, this can become an Azure-hosted web app later. The practical path is:

1. Keep FastAPI as the backend service.
2. Keep Streamlit for the first internal web UI, or replace it later with React if you want a more controlled enterprise front end.
3. Containerize both and deploy to Azure Container Apps.
4. Move secrets to Key Vault and use managed identity.
5. Replace mock Sentinel with live Log Analytics queries.

This repo is already structured to support that migration.

## API Endpoints

- `GET /health`
- `GET /api/v1/latest`
- `POST /api/v1/run`
- `GET /api/v1/history`
- `GET /api/v1/controls`

## Testing

### Local

```bash
make test
```

### Docker

```bash
docker compose up --build
```

or:

```bash
docker-compose up --build
```

Then browse to the UI and click `Run Assessment`.

## Project Layout

```text
.
├── .env
├── .env.example
├── .streamlit/config.toml
├── CISO_BRIEF.md
├── ARCHITECTURE.md
├── THREAT_MODEL.md
├── Dockerfile
├── Makefile
├── README.md
├── data
│   ├── control_mappings
│   ├── policies
│   └── seed
├── docker-compose.yml
├── reports
├── requirements.txt
├── src
├── start.sh
├── tests
└── ui.py
```


# # # 

grep -RIn "KEY_VAULT_URL=" 