import uuid

from sqlalchemy.orm import Session

from app.models import Policy, PolicyClause
from app.services.chunker import split_into_clauses
from app.services.embeddings import embed_texts
from app.services.extract import extract_text
from app.services.vectorstore import upsert_clauses


def ingest_policy(db: Session, path: str, name: str) -> Policy:
    text = extract_text(path)
    clauses = split_into_clauses(text)
    if not clauses:
        raise ValueError("No text found in file (scanned PDF?).")

    vectors = embed_texts([c.text for c in clauses])

    policy = Policy(name=name, source_filename=path.replace("\\", "/").split("/")[-1])
    db.add(policy)
    db.flush()  # gives policy.id

    points = []
    for c, vec in zip(clauses, vectors):
        point_id = uuid.uuid4()
        db.add(
            PolicyClause(
                policy_id=policy.id,
                position=c.position,
                heading=c.heading,
                text=c.text,
                qdrant_point_id=point_id,
            )
        )
        points.append(
            (str(point_id), vec, {"policy_id": str(policy.id), "heading": c.heading, "text": c.text})
        )

    upsert_clauses(points)
    db.commit()
    return policy