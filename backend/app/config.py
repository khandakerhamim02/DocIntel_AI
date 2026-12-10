from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./backend/docintel.db"
    REDIS_URL: str = "redis://localhost:6379/0"
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    UPLOAD_DIR: str = "backend/uploads"

    model_config = SettingsConfigDict(env_file="backend/.env", extra="ignore")

settings = Settings()