"""Central application configuration.

Loads every setting from environment variables (typically defined in a
local ``.env`` file) and exposes them through a single, typed ``settings``
object. Import this module anywhere you need configuration:

    from config import settings
    print(settings.llm_model)

Using one config object (instead of reading ``os.environ`` everywhere)
keeps the codebase clean and makes the available options easy to discover.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Sensible default base URLs for each supported provider. If the user does
# not set LLM_BASE_URL we fall back to the correct one for their provider.
PROVIDER_DEFAULT_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
}


class Settings(BaseSettings):
    """Strongly-typed application settings.

    Every attribute maps to an environment variable of the same name in
    upper case (pydantic-settings handles the conversion automatically).
    """

    # ---- LLM provider ----------------------------------------------
    llm_provider: str = Field(default="gemini")
    llm_model: str = Field(default="gemini-2.0-flash")
    llm_api_key: str = Field(default="")
    llm_base_url: str = Field(default="")
    llm_temperature: float = Field(default=0.2)
    llm_max_tokens: int = Field(default=4000)

    # ---- Backend ----------------------------------------------------
    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)
    backend_url: str = Field(default="http://127.0.0.1:8000")

    # ---- Storage ----------------------------------------------------
    database_path: str = Field(default="database/reviews.db")

    # ---- Logging ----------------------------------------------------
    log_level: str = Field(default="INFO")
    log_file: str = Field(default="logs/app.log")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # Ignore unknown variables instead of crashing.
    )

    @property
    def resolved_base_url(self) -> str:
        """Return the configured base URL, or the provider default."""
        if self.llm_base_url.strip():
            return self.llm_base_url.strip()
        return PROVIDER_DEFAULT_URLS.get(
            self.llm_provider.lower(), PROVIDER_DEFAULT_URLS["openai"]
        )

    @property
    def is_api_key_set(self) -> bool:
        """True when a non-placeholder API key has been provided."""
        key = self.llm_api_key.strip()
        return bool(key) and key != "your_api_key_here"


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton ``Settings`` instance.

    ``lru_cache`` ensures the ``.env`` file is parsed only once per process.
    """
    return Settings()


# Convenient module-level singleton for simple imports.
settings = get_settings()
