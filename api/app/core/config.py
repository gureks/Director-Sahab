from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Director Sahab Studio API"
    APP_ENV: str = "development"

    DATABASE_URL: str = "postgresql+asyncpg://director:director_dev_pass@localhost:5432/director_sahab"
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET: str = "dev-jwt-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    ADMIN_EMAIL: str = "admin@directorsahab.dev"
    ADMIN_PASSWORD: str = "change-me-in-production"

    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001,http://127.0.0.1:3000,http://127.0.0.1:3001"

    DEFAULT_LLM_MODEL: str = "gemini-2.5-flash"
    USD_TO_INR_RATE: float = 92.69
    HEYGEN_COST_PER_MIN_USD: float = 1.00
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    HEYGEN_API_KEY: str = ""

    VOICESTUDIO_BASE_URL: str = "http://voicestudio:3900"
    OMNIVOICE_API_KEY: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
