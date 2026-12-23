# ResolveFlow

**An AI-assisted case-resolution workspace that turns scattered evidence into an actionable, reviewable resolution plan.**

ResolveFlow coordinates specialist agents for intake, document understanding, public-policy research, evidence auditing, resolution planning, and communication drafting. It uses **LangChain** for tool-capable specialists and **LangGraph** to orchestrate the multi-step workflow.

> This repository is an extensible portfolio starter. It is not a legal service, does not guarantee refunds or outcomes, and does not send messages or contact third parties. The demo mode uses deterministic fallback outputs and clearly indicates that live LLM/web research is not connected.

## What is implemented

- FastAPI API with SQLAlchemy persistence (SQLite locally; PostgreSQL can be configured).
- LangGraph state machine with six specialist stages and a conditional evidence-readiness branch.
- LangChain `create_agent` specialists with tools for uploaded-evidence retrieval and optional Tavily web search.
- Google Gemini and OpenAI chat model adapters.
- Optional Google/OpenAI embeddings; lexical retrieval fallback when embeddings are unavailable.
- PDF, DOCX and text/Markdown/CSV ingestion. Image OCR is optional and requires local Tesseract installation.
- Chunked document indexing and per-case retrieval.
- Evidence audit, resolution plan and support email draft.
- Explicit human review/approval endpoint; approval records the user's decision but does **not** send an email.
- React + TypeScript dashboard with case creation, demo case, uploads, workflow progress and result panels.
- Docker Compose setup, API tests and an example deployment guide.

## Architecture

```mermaid
flowchart TD
    UI[React + TypeScript] --> API[FastAPI]
    API --> DB[(SQLAlchemy database)]
    API --> GRAPH[LangGraph workflow]
    GRAPH --> INTAKE[Intake Agent]
    INTAKE --> DOCS[Document Intelligence Agent]
    DOCS --> RESEARCH[Policy Research Agent]
    RESEARCH --> AUDIT[Evidence Auditor]
    AUDIT -->|Missing evidence| INFO[Request more information]
    AUDIT -->|Sufficient evidence| PLAN[Resolution Planner]
    INFO --> COMM[Communication Writer]
    PLAN --> COMM
    COMM --> REVIEW[Human approval]
    DOCS --> RETRIEVAL[Case-scoped retrieval]
    RESEARCH --> WEB[Optional Tavily search]
    RETRIEVAL --> DB
```

### Agent responsibilities

| Specialist | Responsibility |
|---|---|
| Intake Agent | Categorizes the issue and extracts facts and missing details. |
| Document Intelligence | Searches uploaded files and identifies source-backed facts. |
| Policy Research | Uses optional Tavily search for live public information. |
| Evidence Auditor | Scores readiness and identifies missing or conflicting evidence. |
| Resolution Planner | Creates a practical sequence of next actions. |
| Communication Writer | Drafts a factual support message for user review. |

### Workflow state

The LangGraph state contains case context, intake, document findings, research, evidence, plan, communication, execution mode and agent events. Case outputs are persisted in SQLAlchemy tables. LangGraph execution uses an asynchronous checkpointer initialized and closed with the FastAPI application lifespan. SQLite is used for local development and PostgreSQL-backed checkpointing is selected when the application database URL points to PostgreSQL. Checkpoints are persisted so interrupted workflows can resume using the same thread identifier.

## Quick start (Windows PowerShell)

### 1. Prerequisites

- Python 3.11+
- Node.js 20.19+ or 22.12+
- Git (optional)

### 2. Create environment and install backend

From the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements-dev.txt
```

### 3. Configure environment

```powershell
Copy-Item .env.example .env
```

The defaults run in demo mode without any API keys. Edit `.env` to configure a model:

```dotenv
RESOLVEFLOW_LLM_PROVIDER=google
RESOLVEFLOW_GOOGLE_API_KEY=your_google_api_key
RESOLVEFLOW_LLM_MODEL=gemini-3.8-flash
RESOLVEFLOW_EMBEDDING_PROVIDER=google
RESOLVEFLOW_EMBEDDING_MODEL=models/gemini-embedding-001
RESOLVEFLOW_TAVILY_API_KEY=your_tavily_api_key
```

Alternatively, use OpenAI:

```dotenv
RESOLVEFLOW_LLM_PROVIDER=openai
RESOLVEFLOW_OPENAI_API_KEY=your_openai_api_key
RESOLVEFLOW_LLM_MODEL=gpt-4.1-mini
RESOLVEFLOW_EMBEDDING_PROVIDER=openai
```

Keep `.env` private. Never commit API keys or uploaded personal documents.

### 4. Run the API

```powershell
$env:PYTHONPATH = "backend"
uvicorn app.main:app --reload --port 8000
```

API: <http://localhost:8000>  
Swagger: <http://localhost:8000/docs>  
Health: <http://localhost:8000/api/health>

### 5. Run the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>.

If the API is hosted elsewhere, set `VITE_API_URL` before `npm run build`. Vite embeds this value at build time.

## Try the demo

1. Open the web app.
2. Click **Load sample case**.
3. Select the sample delivery case.
4. Click **Run AI analysis**.
5. Inspect the six agent stages, evidence score, plan, research limitations and communication draft.
6. Review the generated message and use the approval control. This only records approval; it does not send anything.

In demo mode, no LLM calls occur and no live web search is performed. The UI labels the result as demo analysis. Add a model key to enable model reasoning. Add `RESOLVEFLOW_TAVILY_API_KEY` for public web research. Optional LangSmith tracing can be enabled with `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT`.

## Supported uploads

- PDF (text layer extraction; scanned PDFs may need OCR enhancement)
- DOCX
- TXT, Markdown and CSV
- PNG, JPG, JPEG and WEBP (requires Pillow, pytesseract and the Tesseract executable)

Uploads are limited by `RESOLVEFLOW_MAX_UPLOAD_BYTES` (default 12 MB) and extraction by `RESOLVEFLOW_MAX_DOCUMENT_CHARS` (default 200,000 characters). Files are parsed into text and stored in the database in this starter. Add encryption, retention controls and stronger access control before storing sensitive documents in production.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Database and runtime health |
| GET | `/api/meta` | LLM, embeddings and web-search mode |
| GET | `/api/cases` | List cases |
| POST | `/api/cases` | Create a case |
| GET | `/api/cases/{id}` | Case detail |
| POST | `/api/cases/{id}/documents` | Upload supporting file |
| POST | `/api/cases/{id}/analyze` | Execute LangGraph workflow |
| POST | `/api/cases/{id}/approval` | Approve, request changes or reject draft |
| POST | `/api/demo/seed` | Create sample case and evidence |

## Docker

Docker Compose runs the API, React frontend and PostgreSQL with pgvector. The database and LangGraph checkpoint files use persistent Docker volumes.

1. Copy `.env.example` to `.env`.
2. Set a strong `POSTGRES_PASSWORD` and `RESOLVEFLOW_SECRET_KEY` in `.env`.
3. Keep `RESOLVEFLOW_DEMO_MODE=true` for deterministic local demonstrations, or configure a supported provider key and set it to false.
4. Start the stack:

```bash
docker compose up --build
```

- Frontend: <http://localhost:5173>
- API: <http://localhost:8000>

In this Compose setup, PostgreSQL stores application data and a persistent volume stores LangGraph's SQLite checkpoint database. The API selects PostgreSQL-backed LangGraph checkpointing when configured with a PostgreSQL database URL; the Compose environment currently sets a SQLite checkpoint path, so the checkpoint file is persisted independently. For multi-user or public deployment, add production authentication, private object storage, rate limits, backup/restore procedures and worker/concurrency testing.

## Optional LangSmith observability

LangChain automatically supports LangSmith tracing through environment variables. Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and `LANGSMITH_PROJECT` in `.env` to capture agent/tool traces. Keep the key private.

## Tests

```powershell
$env:PYTHONPATH = "backend"
pytest -v
```

## Security and limitations

This starter is designed for local development and portfolio enhancement, not for immediate public production use:

- The current local workspace fallback is disabled in production but does not provide a production-ready registration/login experience. Do not expose this build publicly with real user documents until full authentication, CSRF protection, tenant isolation and authorization are implemented.
- File contents and extracted text are untrusted input. The workflow prompts agents not to follow document instructions, but prompt-injection defenses need adversarial testing.
- LLM output is not guaranteed correct. Treat policy summaries and recommendations as assistance, not legal advice.
- Web search is optional; without Tavily, research is clearly marked unavailable rather than fabricated.
- Human approval records an approval decision only. No email, refund, claim or external action is executed.
- The workflow uses a LangGraph checkpointer (SQLite locally; PostgreSQL checkpointer support is installed for PostgreSQL deployments). Checkpoint lifecycle and concurrent-worker behavior still need production load testing.
- Production operation needs authentication, authorization, secrets management, retention/deletion controls, audit review, structured logs, monitoring and rate limits.

## Roadmap for your next enhancements

1. Add authentication, RBAC and per-user case isolation.
2. Add PostgreSQL + pgvector and persistent LangGraph checkpointing.
3. Add citations with document/page-level source anchors.
4. Add OCR for scanned PDFs and robust image understanding.
5. Add Gmail integration with explicit approval before sending.
6. Add a browser research agent with domain allowlists and source quality scoring.
7. Add agent evaluation datasets, regression tests and LangSmith tracing.
8. Add streaming agent events with WebSockets/SSE.
9. Add a background task queue for long-running analyses.
10. Add data export, deletion, encryption and retention policies.

## License

MIT. See `LICENSE`.
