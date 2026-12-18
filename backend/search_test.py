import sys

from app.services.embeddings import embed_texts
from app.services.vectorstore import search

query = " ".join(sys.argv[1:])
vec = embed_texts([query], task_type="RETRIEVAL_QUERY")[0]
for hit in search(vec, limit=3):
    print(f"{hit.score:.3f}  {hit.payload['heading']}")