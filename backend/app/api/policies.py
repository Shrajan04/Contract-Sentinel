import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Policy, PolicyClause
from app.services.ingest import ingest_policy
from app.services.vectorstore import delete_points

router = APIRouter(prefix="/policies", tags=["policies"])
ALLOWED = {".pdf", ".docx", ".txt"}


@router.post("", status_code=201)
def upload_policy(file: UploadFile, name: str = Form(...), db: Session = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type {suffix!r}. Allowed: {sorted(ALLOWED)}")

    # ingest_policy wants a path on disk, so write the upload to a temp file first
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / (file.filename or f"policy{suffix}")
        with path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        try:
            policy = ingest_policy(db, str(path), name)
        except ValueError as e:
            raise HTTPException(422, str(e))

    return {"id": str(policy.id), "name": policy.name}


@router.get("")
def list_policies(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Policy, func.count(PolicyClause.id))
        .outerjoin(PolicyClause, PolicyClause.policy_id == Policy.id)
        .group_by(Policy.id)
        .order_by(Policy.created_at.desc())
    ).all()
    return [
        {"id": str(p.id), "name": p.name, "filename": p.source_filename,
         "version": p.version, "created_at": p.created_at, "clause_count": n}
        for p, n in rows
    ]


@router.get("/{policy_id}")
def get_policy(policy_id: uuid.UUID, db: Session = Depends(get_db)):
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(404, "Unknown policy")
    clauses = db.scalars(
        select(PolicyClause).where(PolicyClause.policy_id == policy_id).order_by(PolicyClause.position)
    ).all()
    return {
        "id": str(policy.id), "name": policy.name, "filename": policy.source_filename,
        "clauses": [{"id": str(c.id), "position": c.position, "heading": c.heading, "text": c.text} for c in clauses],
    }


@router.delete("/{policy_id}", status_code=204)
def delete_policy(policy_id: uuid.UUID, db: Session = Depends(get_db)):
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(404, "Unknown policy")
    point_ids = [
        str(pid) for pid in db.scalars(
            select(PolicyClause.qdrant_point_id).where(PolicyClause.policy_id == policy_id)
        ) if pid
    ]
    delete_points(point_ids)   # vectors first
    db.delete(policy)          # clauses go too (ondelete CASCADE)
    db.commit()