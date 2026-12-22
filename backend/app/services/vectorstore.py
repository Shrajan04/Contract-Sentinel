from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.config import settings
from app.services.embeddings import EMBED_DIM

from qdrant_client.models import PointIdsList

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


def search(vector: list[float], limit: int = 5):
    ensure_collection()
    return client.query_points(
        collection_name=COLLECTION, query=vector, limit=limit, with_payload=True
    ).points

def delete_points(point_ids: list[str]) -> None:
    if not point_ids:
        return
    client.delete(collection_name=COLLECTION, points_selector=PointIdsList(points=point_ids))