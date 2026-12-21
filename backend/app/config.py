from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str
    gemini_api_key: str
    qdrant_url: str
    upload_dir: str = "storage/uploads"
    gemini_model: str = "gemini-3.5-flash-lite"
    model_config = {"env_file": ".env"}

settings = Settings()