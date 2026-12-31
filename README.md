# Contract Sentinel

**AI-powered contract compliance review with human-in-the-loop redlining.**

Contract Sentinel ingests your company's policy documents, analyzes incoming contracts clause by clause against those policies, flags risks, and proposes redlines. Nothing is finalized until a human reviewer approves, edits, or rejects each suggestion.

---

## Features

- **Policy ingestion**: upload policy PDFs/DOCX; they are split into clauses by heading, embedded, and indexed for semantic search.
- **Contract analysis**: uploaded contracts are extracted (PyMuPDF / python-docx, with Gemini vision for scanned documents) and each clause is matched against the most relevant policy clauses.
- **Agentic RAG workflow**: a LangGraph agent retrieves policy context, assesses compliance, and drafts redline suggestions.
- **Human-in-the-loop review**: the graph pauses at an interrupt; reviewers approve, edit, or reject findings, then the run resumes from a persisted checkpoint.
- **Guardrails (fail-closed)**: input guard, output guard, and a grounding verifier that rejects assessments not supported by retrieved policy text.
- **Audit trail**: all metadata, findings, and reviewer decisions are stored in PostgreSQL.
- **Review UI**: React dashboard with contract list, status tracking, findings review, and dark/light themes.

## Architecture

```
React + Vite UI
      |  REST
FastAPI  --- BackgroundTasks --> LangGraph agent
  |                                 |-- extract -> match -> assess -> guardrails -> [INTERRUPT: human review] -> finalize
  |                                 |-- Gemini (LLM + embeddings)
  |                                 '-- PostgresSaver checkpointer
  |-- PostgreSQL  (metadata, audit, checkpoints)
  '-- Qdrant      (policy clause vectors)
```

## Tech Stack

| Layer | Technology |
|---|---|
| API | Python, FastAPI |
| Orchestration | LangGraph (PostgresSaver checkpoints) |
| LLM / Embeddings | Gemini API (`gemini-embedding-001`, 768 dims) |
| Vector store | Qdrant (local) |
| Database | PostgreSQL 16, SQLAlchemy, Alembic |
| Document parsing | PyMuPDF, python-docx, Gemini vision (scans) |
| Frontend | React, Vite |
| Tooling | uv, Docker Compose |

## Project Structure

```
contract-sentinel/
├── backend/
│   ├── app/
│   │   ├── agent/        # LangGraph state, nodes, graph
│   │   ├── guardrails/   # input_guard, output_guard, pipeline
│   │   ├── routers/      # contracts, policies endpoints
│   │   ├── services/     # extract, chunker, embeddings, vectorstore, ingest
│   │   ├── config.py  db.py  models.py  llm.py  main.py
│   ├── alembic/          # migrations
│   ├── scripts/          # CLI helpers (ingest, run_analysis)
│   └── pyproject.toml
├── frontend/             # React + Vite review UI
└── docker-compose.yml    # PostgreSQL + Qdrant
```

## Getting Started

### Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- Docker Desktop
- A Gemini API key

### 1. Start infrastructure

```bash
docker compose up -d
```

PostgreSQL is exposed on host port **5433** (to avoid clashing with a native install on 5432); Qdrant on 6333.

### 2. Configure the backend

```bash
cd backend
uv sync
cp .env.example .env   # then fill in the values below
```

```env
DATABASE_URL=postgresql+psycopg://sentinel:<password>@localhost:5433/contract_sentinel
QDRANT_URL=http://localhost:6333
GEMINI_API_KEY=<your key>
UPLOAD_DIR=./uploads
```

### 3. Migrate and run

```bash
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

### 4. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

## Usage

1. **Upload a policy** (`POST /policies`): it is chunked by clause and indexed.
2. **Upload a contract** (`POST /contracts`): analysis starts in the background.
3. **Track status** (`GET /contracts/{id}`): moves through processing to awaiting review.
4. **Review findings**: approve, edit, or reject each suggested redline in the UI (or via the resume endpoint).
5. **Finalize**: the agent resumes from its checkpoint and records the outcome in the audit log.

## Safety and Compliance Design

- **Fail-closed**: if a guardrail check errors or cannot verify grounding, the finding is withheld rather than shown.
- **Grounded outputs**: every assessment must cite retrieved policy text, which a verifier checks.
- **Human authority**: the system recommends; reviewers decide.
- **Auditability**: decisions and checkpoints are persisted.

## Roadmap

- Per-analysis policy selection
- Multi-user auth and roles
- Export of approved redlines to DOCX
- Evaluation suite for assessment quality

