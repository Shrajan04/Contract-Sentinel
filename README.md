# Contract Sentinel

AI-assisted contract compliance review: it checks a contract clause by clause against your company's policies, flags violations and proposes redlines, and a human reviewer makes the final call.

[Report Bug](https://github.com/Shrajan04/Contract-Sentinel/issues) · [Request Feature](https://github.com/Shrajan04/Contract-Sentinel/issues)

## Overview

You upload your policy documents, then a contract. A LangGraph agent splits the contract into clauses, retrieves the most relevant policy clauses from Qdrant, and asks Gemini whether each clause complies. The run then pauses until a reviewer approves, edits or rejects every finding.

![Architecture: the React UI calls FastAPI, which runs a LangGraph agent that extracts and splits the contract, assesses each clause using Qdrant and Gemini, pauses for human review, then finalizes. Records and checkpoints are stored in PostgreSQL.](docs/architecture.svg)

## Key Features

- **Policy-grounded review:** each clause is compared with the three closest policy clauses, from all policies or one you select.
- **Human-in-the-loop approval:** the agent pauses at an interrupt and resumes from a PostgreSQL checkpoint once the review is submitted.
- **Guardrails:** clauses with prompt-injection phrases, or with no trustworthy model answer, are flagged for manual review. Findings the grounding check can't support are marked low confidence.
- **Redline export:** download a completed review as a DOCX file.
- **Audit trail:** findings and reviewer decisions are recorded in PostgreSQL.
- **Web UI:** manage policies, start analyses, track status and review findings, in dark or light theme.

## Tech Stack

- **Frontend:** React, JavaScript, Vite, Tailwind CSS, TanStack Query, React Router
- **Backend:** Python, FastAPI, SQLAlchemy, Alembic
- **AI and orchestration:** LangGraph, Gemini API (assessment and embeddings)
- **Database and storage:** PostgreSQL 16, Qdrant
- **Tooling:** uv, Docker Compose, pytest

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 20.19+ or 22.12+
- Docker Desktop
- Git
- A Gemini API key

### Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/Shrajan04/Contract-Sentinel.git
   cd Contract-Sentinel
   ```

2. Start PostgreSQL and Qdrant:

   ```bash
   docker compose up -d
   ```

   PostgreSQL listens on host port **5433**, to avoid clashing with a native install, and Qdrant on **6333**.

3. Set up the backend:

   ```bash
   cd backend
   python -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   If you use [uv](https://docs.astral.sh/uv/), run `uv sync` instead, then put `uv run` in front of the Python commands below.

4. Configure the environment. In `backend/`, copy the template and add your Gemini API key:

   ```bash
   cp .env.example .env
   ```

   | Variable | Required | Purpose |
   |---|---|---|
   | `GEMINI_API_KEY` | Yes | Gemini API access |
   | `DATABASE_URL` | Yes | PostgreSQL connection |
   | `QDRANT_URL` | Yes | Qdrant connection |
   | `GEMINI_MODEL` | No | Main model |
   | `GEMINI_FALLBACK_MODEL` | No | Used when the main model fails |
   | `ANALYSIS_WORKERS` | No | Clauses checked at the same time (default 3) |
   | `LLM_MIN_INTERVAL` | No | Seconds between model calls (default 4.2) |

5. Create the database tables:

   ```bash
   alembic upgrade head
   ```

6. Set up the frontend, starting from the repository root:

   ```bash
   cd frontend
   npm install
   ```

   The UI calls `http://127.0.0.1:8000` by default. Set `VITE_API` in `frontend/.env` to change it.

## Running the Application

Start the backend from `backend/`:

```bash
uvicorn app.main:app --reload
```

Start the frontend from `frontend/`:

```bash
npm run dev
```

Open http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.

## Usage

1. **Upload a policy.** Use the Policies page, or from `backend/`:

   ```bash
   python ingest_policy.py sample_policy.txt "Sample Policy"
   ```

2. **Upload a contract** (PDF, DOCX or TXT). Analysis runs in the background. `backend/sample_contract.txt` is there to try.
3. **Review the findings.** Approve, edit or reject each one.
4. **Export** the completed review as a DOCX redline.

Scanned PDFs are not supported, as there is no OCR step.

## Testing

From `backend/` (the tests need `uv`):

```bash
uv run pytest
```

[`backend/eval/run_eval.py`](backend/eval/run_eval.py) runs the pipeline over a folder of contracts and reports findings, errors and timing. Precision and recall need hand-labelled expectations in `backend/eval/expected.json`.

## Project Structure

```
Contract-Sentinel/
├── backend/
│   ├── app/
│   │   ├── agent/        # LangGraph state, nodes and graph
│   │   ├── api/          # contract and policy endpoints
│   │   ├── guardrails/   # input guard, output guard, pipeline
│   │   ├── services/     # extraction, chunking, embeddings, LLM, export
│   │   └── main.py       # FastAPI app (with config.py, db.py, models.py)
│   ├── alembic/          # database migrations
│   ├── eval/             # evaluation runner
│   ├── tests/            # pytest suite
│   └── pyproject.toml
├── frontend/             # React + Vite UI
└── docker-compose.yml    # PostgreSQL and Qdrant
```

## Roadmap

- [x] Policy ingestion and clause-level analysis
- [x] Human review UI
- [x] Per-analysis policy selection
- [x] DOCX redline export
- [ ] Labelled evaluation set for precision and recall
- [ ] User authentication and roles
- [ ] Production deployment
