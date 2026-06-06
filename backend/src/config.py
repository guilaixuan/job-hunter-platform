from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Application
    app_env: str = "development"
    app_debug: bool = True
    app_port: int = 8000

    # Database
    database_url: str = "postgresql+asyncpg://hunter:hunter123@localhost:5432/job_hunter"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret_key: str = "change-me-to-a-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # DeepSeek AI
    deepseek_api_key: str = "sk-your-key-here"
    deepseek_base_url: str = "https://api.deepseek.com/v1"

    # MinIO Object Storage
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "resumes"

    # CORS
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
