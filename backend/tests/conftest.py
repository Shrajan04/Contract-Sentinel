import os
import sys
from pathlib import Path

# dummy settings so tests never touch the real services (env vars override .env)
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["DATABASE_URL"] = "postgresql+psycopg://test:test@localhost:1/test"
os.environ["QDRANT_URL"] = "http://localhost:1"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
