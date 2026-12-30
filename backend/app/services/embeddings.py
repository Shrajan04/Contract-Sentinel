import time

from google import genai
from google.genai import errors, types

from app.config import settings

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768  # smaller vectors = cheaper/faster, still good quality

MAX_ATTEMPTS = 4

_client = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=120_000))


def _embed_batch(batch: list[str], task_type: str):
    # No fallback model here: vectors from another model cannot be compared with the stored ones.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return _client.models.embed_content(
                model=EMBED_MODEL,
                contents=batch,
                config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM),
            )
        except errors.APIError as e:
            if attempt == MAX_ATTEMPTS or not (e.code == 429 or e.code >= 500):
                raise
            time.sleep(min(30, 3 * 2 ** attempt))


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 50):  # batches of 50
        batch = texts[i : i + 50]
        result = _embed_batch(batch, task_type)
        vectors.extend(e.values for e in result.embeddings)
    return vectors