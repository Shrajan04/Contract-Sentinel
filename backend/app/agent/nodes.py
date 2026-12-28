import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from langgraph.types import interrupt
from sqlalchemy import select

from app.agent.state import AgentState
from app.config import settings
from app.db import SessionLocal
from app.models import (
    AuditLog,
    Contract,
    ContractClause,
    Finding,
    PolicyClause,
    ReviewStatus,
)
from app.services.chunker import split_into_clauses
from app.services.embeddings import embed_texts
from app.services.extract import extract_text
from app.services.vectorstore import search

from app.guardrails.input_guard import find_injection
from app.guardrails.pipeline import safe_assess
from app.models import Severity


def ingest_contract(state: AgentState) -> dict:
    path = state["file_path"]
    clauses = split_into_clauses(extract_text(path))
    with SessionLocal() as db:
        meta = Path(path).parent / "meta.json"   # written by the upload endpoint
        name = json.loads(meta.read_text(encoding="utf-8"))["filename"] if meta.exists() else Path(path).name
        contract = Contract(filename=name, status="analyzing")
        db.add(contract)
        db.flush()
        contract_id = contract.id
        for c in clauses:
            db.add(ContractClause(
                contract_id=contract_id,
                position=c.position,
                heading=c.heading,      # NEW: save the title from the chunker
                text=c.text,
            ))
        db.add(AuditLog(actor="system", action="contract.ingested", entity_type="contract",
                        entity_id=contract_id, payload={"clauses": len(clauses)}))
        db.commit()
    return {"contract_id": str(contract_id)}

CLAUSE_NUMBER = re.compile(r"^\s*(?:(?:Section|Article|Clause)\s+)?\d+(?:\.\d+)*[.:)]*\s*")


def is_heading_only(text: str, heading: str | None) -> bool:
    """True for a bare section title such as "2. Services": there is nothing to check."""
    if not heading or find_injection(text):
        return False
    return CLAUSE_NUMBER.sub("", text.strip()).strip(" .:") == heading.strip(" .:")


def analyze_clauses(state: AgentState) -> dict:
    contract_id = uuid.UUID(state["contract_id"])
    finding_ids: list[str] = []
    with SessionLocal() as db:
        clauses = db.scalars(
            select(ContractClause)
            .where(ContractClause.contract_id == contract_id)
            .order_by(ContractClause.position)
        ).all()

        heartbeat = Path(state["file_path"]).parent / "heartbeat"
        to_check = [cc for cc in clauses if not is_heading_only(cc.text, cc.heading)]

        # 1. retrieve the closest policy clauses: one batched embedding, then local lookups
        heartbeat.touch()
        vectors = embed_texts([cc.text for cc in to_check], task_type="RETRIEVAL_QUERY")
        retrieved: list[list[PolicyClause]] = []
        for vec in vectors:
            policy_rows: list[PolicyClause] = []
            for hit in search(vec, limit=3, policy_id=state.get("policy_id")):
                pc = db.scalar(
                    select(PolicyClause).where(PolicyClause.qdrant_point_id == uuid.UUID(str(hit.id)))
                )
                if pc:
                    policy_rows.append(pc)
            retrieved.append(policy_rows)

        # 2. guarded LLM calls, several clauses at a time. Threads get plain strings only:
        #    the database session stays in this thread.
        def assess(job):
            text, policy_texts = job
            heartbeat.touch()   # tells the API this job is still making progress
            result = safe_assess(text, policy_texts)
            heartbeat.touch()
            return result

        jobs = [(cc.text, [p.text for p in rows]) for cc, rows in zip(to_check, retrieved)]
        with ThreadPoolExecutor(max_workers=max(1, settings.analysis_workers)) as pool:
            results = list(pool.map(assess, jobs))   # same order as the clauses

        for cc, policy_rows, res in zip(to_check, retrieved, results):
            if res.blocked:
                # fail closed: a human must read this clause
                finding = Finding(
                    contract_clause_id=cc.id,
                    policy_clause_id=None,
                    severity=Severity.high,
                    issue="NEEDS MANUAL REVIEW (automated check blocked): " + "; ".join(res.flags),
                    suggested_redline=None,
                )
            elif res.assessment.compliant:
                if res.flags:
                    db.add(AuditLog(actor="guardrail", action="guardrail.flags", entity_type="contract_clause",
                                    entity_id=cc.id, payload={"flags": res.flags, "model": res.model}))
                continue
            else:
                a = res.assessment
                n = a.policy_clause_number
                matched = policy_rows[n - 1] if 1 <= n <= len(policy_rows) else None
                low_conf = any(f.startswith("low confidence") for f in res.flags)
                finding = Finding(
                    contract_clause_id=cc.id,
                    policy_clause_id=matched.id if matched else None,
                    severity=a.severity,
                    issue=("[LOW CONFIDENCE] " if low_conf else "") + a.issue,
                    suggested_redline=a.suggested_redline,
                )

            db.add(finding)
            db.flush()
            finding_ids.append(str(finding.id))
            db.add(AuditLog(
                actor="guardrail" if res.flags else "agent",
                action="finding.blocked" if res.blocked else "finding.created",
                entity_type="finding", entity_id=finding.id,
                payload={"flags": res.flags, "model": res.model, "verifier_model": res.verifier_model},
            ))

        contract = db.get(Contract, contract_id)
        contract.status = "in_review"
        db.commit()
    return {"finding_ids": finding_ids}


def human_review(state: AgentState) -> dict:
    ids = state.get("finding_ids", [])
    if not ids:
        return {"decisions": []}

    with SessionLocal() as db:
        payload = []
        for fid in ids:
            f = db.get(Finding, uuid.UUID(fid))
            pol = db.get(PolicyClause, f.policy_clause_id) if f.policy_clause_id else None
            cc = f.contract_clause
            payload.append({
                "finding_id": fid,
                "severity": f.severity.value,
                "clause": cc.text,
                "contract_text": cc.text,                         # the UI reads this name
                "heading": cc.heading,
                "policy_text": pol.text if pol else None,         # None when no policy clause matched
                "policy_heading": pol.heading if pol else None,
                "issue": f.issue,
                "suggested_redline": f.suggested_redline,
            })

    # The graph STOPS here. Whatever is passed to Command(resume=...) comes back as `decisions`.
    decisions = interrupt({"findings": payload})
    return {"decisions": decisions}


def finalize(state: AgentState) -> dict:
    contract_id = uuid.UUID(state["contract_id"])
    with SessionLocal() as db:
        for d in state.get("decisions", []):
            # the UI calls it clause_id, but the value is the finding id
            f = db.get(Finding, uuid.UUID(d["clause_id"]))
            if f is None:
                raise ValueError(f"Unknown finding {d['clause_id']}")
            action = d["action"]  # "approve" | "edit" | "reject"
            if action == "approve":
                f.review_status = ReviewStatus.approved
                f.final_redline = f.suggested_redline
            elif action == "edit":
                f.review_status = ReviewStatus.edited
                f.final_redline = d["edited_text"]
            elif action == "reject":
                f.review_status = ReviewStatus.rejected
                f.final_redline = None
            else:
                raise ValueError(f"Unknown action {action!r}")
            f.reviewer = d.get("reviewer") or "reviewer"
            f.reviewed_at = datetime.now(timezone.utc)
            db.add(AuditLog(
                actor=f.reviewer,
                action=f"finding.{f.review_status.value}",
                entity_type="finding",
                entity_id=f.id,
                payload={"contract_id": str(contract_id), "final_redline": f.final_redline,
                         "comment": d.get("comment")},
            ))

        contract = db.get(Contract, contract_id)
        contract.status = "done"
        db.commit()
    return {}
