from google import genai
from google.genai import types

from app.config import settings

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768  # smaller vectors = cheaper/faster, still good quality

_client = genai.Client(api_key=settings.gemini_api_key)


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), 50):  # batches of 50
        batch = texts[i : i + 50]
        result = _client.models.embed_content(
            model=EMBED_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type, output_dimensionality=EMBED_DIM
            ),
        )
        vectors.extend(e.values for e in result.embeddings)
    return vectors