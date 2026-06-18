from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "OPENROUTER_API_KEY"),
    )
    llm_model: str = Field(
        default="google/gemma-4-26b-a4b-it:free",
        validation_alias=AliasChoices("LLM_MODEL", "OPENROUTER_MODEL"),
    )
    llm_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        validation_alias=AliasChoices("LLM_BASE_URL", "OPENROUTER_BASE_URL"),
    )
    llm_referer: str = Field(
        default="https://github.com/diplom-mirea-vps/comfort-ml",
        validation_alias=AliasChoices("LLM_REFERER", "OPENROUTER_REFERER"),
    )
    llm_title: str = Field(
        default="comfort-ml",
        validation_alias=AliasChoices("LLM_TITLE", "OPENROUTER_TITLE"),
    )

    llm_timeout_seconds: float = Field(default=15.0, alias="LLM_TIMEOUT_SECONDS")
    llm_temperature: float = Field(default=0.2, alias="LLM_TEMPERATURE")
    llm_max_retries: int = Field(default=2, alias="LLM_MAX_RETRIES")

    min_confidence_threshold: float = Field(
        default=0.6, alias="MIN_CONFIDENCE_THRESHOLD"
    )
    manual_override_cooldown_minutes: int = Field(
        default=15, alias="MANUAL_OVERRIDE_COOLDOWN_MINUTES"
    )

    decision_log_path: str = Field(
        default="./logs/decisions.jsonl", alias="DECISION_LOG_PATH"
    )
    decision_log_enabled: bool = Field(default=True, alias="DECISION_LOG_ENABLED")

    service_host: str = Field(default="0.0.0.0", alias="SERVICE_HOST")
    service_port: int = Field(default=8000, alias="SERVICE_PORT")


settings = Settings()
