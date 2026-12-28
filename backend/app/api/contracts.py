import json
import shutil
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote, unquote

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Header, HTTPException, Request, Response, UploadFile
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_graph
from app.db import get_db
from app.models import AuditLog, Contract, ContractClause, Finding, Policy, PolicyClause
from app.services.export import build_redline_docx

router = APIRouter(prefix="/contracts", tags=["contracts"])

UPLOAD_DIR = Path("uploads")
ALLOWED = {".pdf", ".docx", ".txt"}
STALE_SECONDS = 600          # no progress for this long = timed out
_RUNNING: set[str] = set()   # contracts with a background job in this server process

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _cfg(contract_id: str) -> dict:
    # thread_id is how LangGraph finds this contract's checkpoint
    return {"configurable": {"thread_id": contract_id}}


def _dir(contract_id: str) -> Path:
    return UPLOAD_DIR / contract_id


def _require(contract_id: str) -> Path:
    folder = _dir(contract_id)
    if not folder.is_dir():
        raise HTTPException(404, "Unknown contract")
    return folder


def _meta(contract_id: str) -> dict:
    path = _dir(contract_id) / "meta.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_error(contract_id: str) -> None:
    (_dir(contract_id) / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")


def _idle_seconds(contract_id: str) -> float:
    """Seconds since the job last made progress (heartbeat file, else upload time)."""
    beat = _dir(contract_id) / "heartbeat"
    if beat.exists():
        return time.time() - beat.stat().st_mtime
    uploaded = _meta(contract_id).get("uploaded_at")
    if not uploaded:
        return 0
    return (datetime.now(timezone.utc) - datetime.fromisoformat(uploaded)).total_seconds()


def _processing(contract_id: str, snap):
    if _idle_seconds(contract_id) > STALE_SECONDS:
        return "failed", snap, []
    return "processing", snap, []


def _snapshot_status(graph, contract_id: str):
    """Returns (status_string, snapshot_or_None, pending_interrupts)."""
    if (_dir(contract_id) / "error.txt").exists():
        return "failed", None, []
    snap = graph.get_state(_cfg(contract_id))
    # while a job runs, the old interrupt can still be in the checkpoint
    if contract_id in _RUNNING or not snap.values:
        return _processing(contract_id, snap)
    pending = [i.value for t in snap.tasks for i in t.interrupts]
    if pending:                      # a real interrupt exists: waiting for a human
        return "awaiting_review", snap, pending
    if snap.next:                    # still running, not paused
        return _processing(contract_id, snap)
    return "completed", snap, []


def _status(graph, contract_id: str) -> str:
    return _snapshot_status(graph, contract_id)[0]   # always a plain string


def _error_tail(contract_id: str) -> str:
    path = _dir(contract_id) / "error.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")[-2000:]
    return "Timed out: no progress for more than 10 minutes."


# ---------- background jobs (sync functions: FastAPI runs them in a thread) ----------

def _start(contract_id: str) -> None:
    _RUNNING.add(contract_id)
    (_dir(contract_id) / "heartbeat").touch()


def _run_job(graph, contract_id: str, graph_input) -> None:
    try:
        graph.invoke(graph_input, _cfg(contract_id))
    except Exception:
        _write_error(contract_id)
    finally:
        _RUNNING.discard(contract_id)


def _run_analysis(graph, contract_id: str, file_path: str, policy_id: str | None = None) -> None:
    _run_job(graph, contract_id, {"file_path": file_path, "policy_id": policy_id})


def _resume_analysis(graph, contract_id: str, decisions) -> None:
    _run_job(graph, contract_id, Command(resume=decisions))


# ---------- schemas ----------

class ClauseDecision(BaseModel):
    clause_id: str          # the UI sends the finding id here
    action: Literal["approve", "edit", "reject"]
    edited_text: Optional[str] = None
    comment: Optional[str] = None


class ReviewRequest(BaseModel):
    decisions: list[ClauseDecision]


# ---------- endpoints ----------

@router.post("", status_code=202)
async def upload_contract(
    file: UploadFile,
    background: BackgroundTasks,
    policy_id: Optional[str] = Form(None),
    graph=Depends(get_graph),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type {suffix!r}. Allowed: {sorted(ALLOWED)}")

    policy_id = policy_id or None
    if policy_id:
        try:
            policy = db.get(Policy, uuid.UUID(policy_id))
        except ValueError:
            raise HTTPException(400, "policy_id is not a valid id")
        if not policy:
            raise HTTPException(404, "Unknown policy")

    contract_id = str(uuid.uuid4())
    folder = _dir(contract_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"original{suffix}"      # never trust the client's filename on disk
    with path.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    (folder / "meta.json").write_text(
        json.dumps({"filename": file.filename, "policy_id": policy_id,
                    "uploaded_at": datetime.now(timezone.utc).isoformat()}),
        encoding="utf-8",
    )

    _start(contract_id)
    background.add_task(_run_analysis, graph, contract_id, str(path.resolve()), policy_id)
    return {"contract_id": contract_id, "status": "processing"}


@router.get("")
def list_contracts(graph=Depends(get_graph)):
    items = []
    if UPLOAD_DIR.exists():
        for folder in UPLOAD_DIR.glob("*"):
            if not folder.is_dir():
                continue
            meta = _meta(folder.name)
            status = _status(graph, folder.name)     # a string
            items.append({
                "id": folder.name,
                "filename": meta.get("filename", folder.name),
                "uploaded_at": meta.get("uploaded_at"),
                "status": status,
                "error": _error_tail(folder.name) if status == "failed" else None,
            })
    items.sort(key=lambda x: x["uploaded_at"] or "", reverse=True)
    return items


@router.get("/{contract_id}")
def get_contract(contract_id: str, graph=Depends(get_graph)):
    _require(contract_id)
    status, snap, pending = _snapshot_status(graph, contract_id)
    if status == "failed":
        return {"contract_id": contract_id, "status": "failed", "error": _error_tail(contract_id)}
    if status == "awaiting_review":
        return {"contract_id": contract_id, "status": status, "review_payload": pending}
    if status == "completed":
        return {"contract_id": contract_id, "status": status, "result": snap.values}
    return {"contract_id": contract_id, "status": status}


@router.post("/{contract_id}/review", status_code=202)
def submit_review(
    contract_id: str,
    body: ReviewRequest,
    background: BackgroundTasks,
    x_reviewer: Optional[str] = Header(None),
    graph=Depends(get_graph),
):
    status, _, pending = _snapshot_status(graph, contract_id)
    if status != "awaiting_review":
        raise HTTPException(409, "This contract is not waiting for review")

    # Check everything now: an error inside the background job would mark the contract failed
    expected = {f["finding_id"] for p in pending for f in p["findings"]}
    received = [d.clause_id for d in body.decisions]
    if len(received) != len(set(received)) or set(received) != expected:
        raise HTTPException(400, "Send exactly one decision for every finding of this contract")
    if any(d.action == "edit" and not (d.edited_text or "").strip() for d in body.decisions):
        raise HTTPException(400, "An edit decision needs edited_text")

    # the UI percent-encodes the name because headers cannot carry every character
    reviewer = unquote(x_reviewer or "").strip()[:255] or "reviewer"
    decisions = [{**d.model_dump(), "reviewer": reviewer} for d in body.decisions]
    _start(contract_id)
    background.add_task(_resume_analysis, graph, contract_id, decisions)
    return {"contract_id": contract_id, "status": "processing"}


@router.post("/{contract_id}/retry", status_code=202)
def retry_contract(
    contract_id: uuid.UUID,
    background: BackgroundTasks,
    graph=Depends(get_graph),
    db: Session = Depends(get_db),
):
    cid = str(contract_id)
    folder = _require(cid)
    if _status(graph, cid) != "failed":
        raise HTTPException(409, "Only failed contracts can be retried")
    if cid in _RUNNING:
        raise HTTPException(409, "The earlier job is still running. Try again in a few minutes.")
    original = next((p for p in folder.glob("original.*") if p.suffix in ALLOWED), None)
    if not original:
        raise HTTPException(410, "The uploaded file is no longer available")
    policy_id = _meta(cid).get("policy_id")
    if policy_id and not db.get(Policy, uuid.UUID(policy_id)):
        raise HTTPException(409, "The selected policy was deleted. Upload the contract again.")

    # drop the rows of the failed run (the audit log is append-only and stays)
    old = graph.get_state(_cfg(cid)).values.get("contract_id")
    if old:
        row = db.get(Contract, uuid.UUID(old))
        if row:
            db.delete(row)
            db.commit()
    (folder / "error.txt").unlink(missing_ok=True)
    graph.checkpointer.delete_thread(cid)

    _start(cid)
    background.add_task(_run_analysis, graph, cid, str(original.resolve()), policy_id)
    return {"contract_id": cid, "status": "processing"}


def _findings_data(graph, db: Session, contract_id: str):
    """(database contract id, clauses in order, {clause id: [(finding, policy clause)]})"""
    _require(contract_id)
    db_id = graph.get_state(_cfg(contract_id)).values.get("contract_id")
    if not db_id:
        raise HTTPException(409, "This contract has not been analysed yet")
    db_id = uuid.UUID(db_id)
    clauses = db.scalars(
        select(ContractClause).where(ContractClause.contract_id == db_id).order_by(ContractClause.position)
    ).all()
    rows = db.execute(
        select(Finding, PolicyClause)
        .join(ContractClause, Finding.contract_clause_id == ContractClause.id)
        .outerjoin(PolicyClause, Finding.policy_clause_id == PolicyClause.id)
        .where(ContractClause.contract_id == db_id)
    ).all()
    by_clause: dict = {}
    for finding, policy_clause in rows:
        by_clause.setdefault(finding.contract_clause_id, []).append((finding, policy_clause))
    return db_id, clauses, by_clause


@router.get("/{contract_id}/findings")
def contract_findings(contract_id: str, graph=Depends(get_graph), db: Session = Depends(get_db)):
    db_id, clauses, by_clause = _findings_data(graph, db, contract_id)

    findings = []
    for c in clauses:
        for f, pc in by_clause.get(c.id, []):
            findings.append({
                "id": str(f.id), "position": c.position, "heading": c.heading, "contract_text": c.text,
                "severity": f.severity.value, "issue": f.issue,
                "policy_heading": pc.heading if pc else None, "policy_text": pc.text if pc else None,
                "suggested_redline": f.suggested_redline, "final_redline": f.final_redline,
                "review_status": f.review_status.value, "reviewer": f.reviewer, "reviewed_at": f.reviewed_at,
            })

    entity_ids = [db_id, *(c.id for c in clauses), *(uuid.UUID(f["id"]) for f in findings)]
    logs = db.scalars(
        select(AuditLog).where(AuditLog.entity_id.in_(entity_ids)).order_by(AuditLog.created_at)
    ).all()
    return {
        "contract_id": contract_id,
        "filename": _meta(contract_id).get("filename"),
        "findings": findings,
        "audit_log": [
            {"id": str(a.id), "actor": a.actor, "action": a.action, "entity_type": a.entity_type,
             "entity_id": str(a.entity_id), "payload": a.payload, "created_at": a.created_at}
            for a in logs
        ],
    }


@router.get("/{contract_id}/export")
def export_contract(
    contract_id: str, format: str = "docx", graph=Depends(get_graph), db: Session = Depends(get_db)
):
    if format != "docx":
        raise HTTPException(400, "Only format=docx is supported")
    _require(contract_id)
    if _status(graph, contract_id) != "completed":
        raise HTTPException(409, "Export is available after the review is completed")

    _, clauses, by_clause = _findings_data(graph, db, contract_id)
    filename = _meta(contract_id).get("filename", "contract")
    content = build_redline_docx(filename, clauses, {k: [f for f, _ in v] for k, v in by_clause.items()})
    out_name = quote(f"{Path(filename).stem}-redline.docx")
    return Response(content, media_type=DOCX_TYPE,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{out_name}"})


@router.get("/{contract_id}/audit")
def audit_trail(contract_id: str, graph=Depends(get_graph)):
    _require(contract_id)
    history = []
    for snap in graph.get_state_history(_cfg(contract_id)):
        history.append({
            "step": snap.metadata.get("step"),
            "next": list(snap.next),
            "created_at": snap.created_at,
        })
    return {"contract_id": contract_id, "history": list(reversed(history))}


@router.delete("/{contract_id}", status_code=204)
def delete_contract(contract_id: uuid.UUID, request: Request):
    cid = str(contract_id)          # UUID type blocks path tricks like ../
    folder = UPLOAD_DIR / cid
    if not folder.exists():
        raise HTTPException(404, "Contract not found")
    shutil.rmtree(folder)           # removes the PDF and meta.json
    try:                            # removes the saved agent state
        request.app.state.graph.checkpointer.delete_thread(cid)
    except Exception:
        pass
