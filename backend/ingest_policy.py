import sys

from app.db import SessionLocal
from app.services.ingest import ingest_policy

if __name__ == "__main__":
    path, name = sys.argv[1], sys.argv[2]
    with SessionLocal() as db:
        policy = ingest_policy(db, path, name)
        print(f"Ingested '{policy.name}' with {len(policy.clauses)} clauses")