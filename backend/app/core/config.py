"""Central settings. Values come from backend/.env or environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "AgentFlow"
    app_env: str = "development"
    frontend_origin: str = "http://localhost:5173"

    # Database and cache
    database_url: str = "postgresql+asyncpg://agentflow:agentflow@localhost:5432/agentflow"
    redis_url: str = "redis://localhost:6379/0"

    # Key used to encrypt provider API keys saved in the database.
    # Create one with:
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    encryption_key: str = ""

    # Login. Create a secret with:
    # python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str = ""
    jwt_expire_minutes: int = 720  # 12 hours
    # While False, the API also works without a token (so screens keep working).
    # Set AUTH_REQUIRED=true once the frontend Login page sends the token.
    auth_required: bool = False

    # Cloud models (OpenAI compatible endpoints)
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = ""
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = ""

    # Local models (both expose an OpenAI compatible API)
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.1:8b"
    vllm_base_url: str = "http://localhost:8001/v1"
    vllm_model: str = "Qwen/Qwen2.5-3B-Instruct"


@lru_cache
def get_settings() -> Settings:
    return Settings()
