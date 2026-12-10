from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables / .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Director Sahab Studio API"
    APP_ENV: str = "development"

    DATABASE_URL: str = Field(..., min_length=1)
    REDIS_URL: str = Field(..., min_length=1)

    JWT_SECRET: str = Field(..., min_length=8)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    ADMIN_EMAIL: str = Field(..., min_length=3)
    ADMIN_PASSWORD: str = Field(..., min_length=1)

    DOMAIN_NAME: str = "localhost"
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:3001"
    ALLOWED_HOSTS: str = "*"

    DEFAULT_LLM_MODEL: str = "gemini-3.5-flash"
    FALLBACK_LLM_MODEL: str = "gemini-2.5-flash"
    USD_TO_INR_RATE: float = 92.69
    HEYGEN_COST_PER_MIN_USD: float = 1.00
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    HEYGEN_API_KEY: str = ""

    VOICESTUDIO_BASE_URL: str = "http://host.docker.internal:3900"
    OMNIVOICE_API_KEY: str = ""
    YTDLP_COOKIES_FILE: str = ""

    MAX_PARALLEL_WORKERS: int = 3
    WORKER_RETRY_ATTEMPTS: int = 3
    WORKER_TIMEOUT_SECS: int = 300

    UNSPLASH_ACCESS_KEY: str = ""
    OPENVERSE_API_TOKEN: str = ""
    HEYGEN_API_KEY: str = ""
    HEYGEN_API_URL: str = "https://api.heygen.com/v3/videos"
    HEYGEN_COST_PER_SEC_USD: float = 0.01
    HIGGSFIELD_API_KEY: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.DOMAIN_NAME and self.DOMAIN_NAME != "localhost":
            https_origin = f"https://{self.DOMAIN_NAME}"
            if https_origin not in origins:
                origins.append(https_origin)
        return origins

    @property
    def allowed_host_list(self) -> list[str]:
        hosts = [h.strip() for h in self.ALLOWED_HOSTS.split(",") if h.strip()]
        if self.DOMAIN_NAME and self.DOMAIN_NAME not in hosts and "*" not in hosts:
            hosts.append(self.DOMAIN_NAME)
        return hosts or ["*"]


settings = Settings()
