import uuid
from datetime import datetime, timezone

from langgraph.types import interrupt
from sqlalchemy import select

from app.agent.state import AgentState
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
from app.services.llm import assess_clause
from app.services.vectorstore import search


def ingest_contract(state: AgentState) -> dict:
    path = state["file_path"]
    clauses = split_into_clauses(extract_text(path))
    with SessionLocal() as db:
        contract = Contract(filename=path.replace("\\", "/").split("/")[-1], status="analyzing")
        db.add(contract)
        db.flush()
        contract_id = contract.id
        for c in clauses:
            db.add(ContractClause(contract_id=contract_id, position=c.position, text=c.text))
        db.add(AuditLog(actor="system", action="contract.ingested", entity_type="contract",
                        entity_id=contract_id, payload={"clauses": len(clauses)}))
        db.commit()
    return {"contract_id": str(contract_id)}


def analyze_clauses(state: AgentState) -> dict:
    contract_id = uuid.UUID(state["contract_id"])
    finding_ids: list[str] = []
    with SessionLocal() as db:
        clauses = db.scalars(
            select(ContractClause)
            .where(ContractClause.contract_id == contract_id)
            .order_by(ContractClause.position)
        ).all()

        for cc in clauses:
            # 1. retrieve the closest policy clauses
            vec = embed_texts([cc.text], task_type="RETRIEVAL_QUERY")[0]
            policy_rows: list[PolicyClause] = []
            for hit in search(vec, limit=3):
                pc = db.scalar(
                    select(PolicyClause).where(PolicyClause.qdrant_point_id == uuid.UUID(str(hit.id)))
                )
                if pc:
                    policy_rows.append(pc)

            # 2. ask Gemini
            result = assess_clause(cc.text, [p.text for p in policy_rows])
            if result.compliant:
                continue

            # 3. save the finding
            n = result.policy_clause_number
            matched = policy_rows[n - 1] if 1 <= n <= len(policy_rows) else None
            finding = Finding(
                contract_clause_id=cc.id,
                policy_clause_id=matched.id if matched else None,
                severity=result.severity,
                issue=result.issue,
                suggested_redline=result.suggested_redline or None,
            )
            db.add(finding)
            db.flush()
            finding_ids.append(str(finding.id))
            db.add(AuditLog(actor="agent", action="finding.created", entity_type="finding",
                            entity_id=finding.id,
                            payload={"severity": result.severity.value, "model": "gemini"}))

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
            payload.append({
                "finding_id": fid,
                "severity": f.severity.value,
                "clause": f.contract_clause.text,
                "issue": f.issue,
                "suggested_redline": f.suggested_redline,
            })

    # The graph STOPS here. Whatever is passed to Command(resume=...) comes back as `decisions`.
    decisions = interrupt({"findings": payload})
    return {"decisions": decisions}


def finalize(state: AgentState) -> dict:
    with SessionLocal() as db:
        for d in state.get("decisions", []):
            f = db.get(Finding, uuid.UUID(d["finding_id"]))
            action = d["action"]  # "approve" | "edit" | "reject"
            if action == "approve":
                f.review_status = ReviewStatus.approved
                f.final_redline = f.suggested_redline
            elif action == "edit":
                f.review_status = ReviewStatus.edited
                f.final_redline = d["final_redline"]
            else:
                f.review_status = ReviewStatus.rejected
            f.reviewer = d.get("reviewer", "reviewer")
            f.reviewed_at = datetime.now(timezone.utc)
            db.add(AuditLog(actor=f.reviewer, action=f"finding.{f.review_status.value}",
                            entity_type="finding", entity_id=f.id,
                            payload={"final_redline": f.final_redline}))

        contract = db.get(Contract, uuid.UUID(state["contract_id"]))
        contract.status = "done"
        db.commit()
    return {}