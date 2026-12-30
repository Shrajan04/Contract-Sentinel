from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str
    gemini_api_key: str
    qdrant_url: str
    upload_dir: str = "storage/uploads"
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str | None = None
    analysis_workers: int = 3          # clauses checked at the same time (1 = one by one)
    llm_min_interval: float = 4.2      # seconds between model calls (free tier: 15 a minute)
    model_config = {"env_file": ".env"}

settings = Settings()