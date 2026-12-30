"""Make sure every policy clause point in Qdrant carries policy_id in its payload.

Run from backend/:  uv run python reindex_policies.py
Only points that are missing are embedded again (that uses Gemini quota).
"""
from sqlalchemy import select

from app.db import SessionLocal
from app.models import PolicyClause
from app.services.embeddings import embed_texts
from app.services.vectorstore import COLLECTION, client, ensure_collection, upsert_clauses


def main() -> None:
    ensure_collection()
    with SessionLocal() as db:
        rows = db.scalars(select(PolicyClause).where(PolicyClause.qdrant_point_id.is_not(None))).all()

    ids = [str(r.qdrant_point_id) for r in rows]
    found = {str(p.id) for p in client.retrieve(COLLECTION, ids=ids)} if ids else set()

    def payload(r):
        return {"policy_id": str(r.policy_id), "heading": r.heading, "text": r.text}

    for r in rows:
        if str(r.qdrant_point_id) in found:
            client.set_payload(COLLECTION, payload=payload(r), points=[str(r.qdrant_point_id)])

    missing = [r for r in rows if str(r.qdrant_point_id) not in found]
    if missing:
        vectors = embed_texts([r.text for r in missing])
        upsert_clauses([(str(r.qdrant_point_id), v, payload(r)) for r, v in zip(missing, vectors)])

    print(f"{len(found)} points updated, {len(missing)} re-created")


if __name__ == "__main__":
    main()
