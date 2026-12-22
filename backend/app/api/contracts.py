import shutil
import traceback
import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from langgraph.types import Command
from pydantic import BaseModel

from app.api.deps import get_graph

router = APIRouter(prefix="/contracts", tags=["contracts"])

UPLOAD_DIR = Path("uploads")
ALLOWED = {".pdf", ".docx", ".txt"}


def _cfg(contract_id: str) -> dict:
    # thread_id is how LangGraph finds this contract's checkpoint
    return {"configurable": {"thread_id": contract_id}}


def _dir(contract_id: str) -> Path:
    return UPLOAD_DIR / contract_id


def _write_error(contract_id: str) -> None:
    (_dir(contract_id) / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")


# ---------- background jobs (sync functions: FastAPI runs them in a thread) ----------

def _run_analysis(graph, contract_id: str, file_path: str) -> None:
    try:
        graph.invoke({"contract_path": file_path}, _cfg(contract_id))
    except Exception:
        _write_error(contract_id)


def _resume_analysis(graph, contract_id: str, decisions) -> None:
    try:
        graph.invoke(Command(resume=decisions), _cfg(contract_id))
    except Exception:
        _write_error(contract_id)


# ---------- schemas ----------

class ClauseDecision(BaseModel):
    clause_id: str
    action: Literal["approve", "edit", "reject"]
    edited_text: Optional[str] = None
    comment: Optional[str] = None


class ReviewRequest(BaseModel):
    decisions: list[ClauseDecision]


# ---------- endpoints ----------

@router.post("", status_code=202)
async def upload_contract(file: UploadFile, background: BackgroundTasks, graph=Depends(get_graph)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type {suffix!r}. Allowed: {sorted(ALLOWED)}")

    contract_id = str(uuid.uuid4())
    folder = _dir(contract_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"original{suffix}"      # never trust the client's filename on disk
    with path.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    background.add_task(_run_analysis, graph, contract_id, str(path.resolve()))
    return {"contract_id": contract_id, "status": "processing"}


@router.get("/{contract_id}")
def get_contract(contract_id: str, graph=Depends(get_graph)):
    if not _dir(contract_id).exists():
        raise HTTPException(404, "Unknown contract")

    err = _dir(contract_id) / "error.txt"
    if err.exists():
        return {"contract_id": contract_id, "status": "failed", "error": err.read_text(encoding="utf-8")[-2000:]}

    snap = graph.get_state(_cfg(contract_id))
    if not snap.values:
        return {"contract_id": contract_id, "status": "processing"}

    if snap.next:  # graph is paused at the interrupt: waiting for a human
        pending = [i.value for t in snap.tasks for i in t.interrupts]
        return {"contract_id": contract_id, "status": "awaiting_review", "review_payload": pending}

    return {"contract_id": contract_id, "status": "completed", "result": snap.values}


@router.post("/{contract_id}/review", status_code=202)
def submit_review(contract_id: str, body: ReviewRequest, background: BackgroundTasks, graph=Depends(get_graph)):
    snap = graph.get_state(_cfg(contract_id))
    if not snap.next:
        raise HTTPException(409, "This contract is not waiting for review")

    decisions = [d.model_dump() for d in body.decisions]
    background.add_task(_resume_analysis, graph, contract_id, decisions)
    return {"contract_id": contract_id, "status": "processing"}


@router.get("/{contract_id}/audit")
def audit_trail(contract_id: str, graph=Depends(get_graph)):
    if not _dir(contract_id).exists():
        raise HTTPException(404, "Unknown contract")
    history = []
    for snap in graph.get_state_history(_cfg(contract_id)):
        history.append({
            "step": snap.metadata.get("step"),
            "next": list(snap.next),
            "created_at": snap.created_at,
        })
    return {"contract_id": contract_id, "history": list(reversed(history))}