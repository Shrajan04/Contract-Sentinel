from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.config import settings
from app.services.embeddings import EMBED_DIM

COLLECTION = "policy_clauses"
client = QdrantClient(url=settings.qdrant_url)


def ensure_collection() -> None:
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
        )


def upsert_clauses(points: list[tuple[str, list[float], dict]]) -> None:
    ensure_collection()
    client.upsert(
        collection_name=COLLECTION,
        points=[PointStruct(id=pid, vector=vec, payload=payload) for pid, vec, payload in points],
    )


def _policy_filter(policy_id: str) -> Filter:
    return Filter(must=[FieldCondition(key="policy_id", match=MatchValue(value=policy_id))])


def search(vector: list[float], limit: int = 5, policy_id: str | None = None):
    ensure_collection()
    return client.query_points(
        collection_name=COLLECTION, query=vector, limit=limit, with_payload=True,
        query_filter=_policy_filter(policy_id) if policy_id else None,
    ).points

def delete_policy_points(policy_id: str) -> None:
    ensure_collection()
    client.delete(collection_name=COLLECTION,
                  points_selector=FilterSelector(filter=_policy_filter(policy_id)))
