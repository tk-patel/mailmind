"""Application settings and config file loading.

Priority order (highest wins):
  1. Environment variables (MAILMIND_* prefix)
  2. ~/.mailmind/.env   — user-level dotenv
  3. .env               — project/cwd-level dotenv (takes priority over user-level)
  4. ~/.mailmind/config.toml
  5. Built-in defaults
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import toml
from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


APP_DIR = Path.home() / ".mailmind"
DEFAULT_CONFIG_PATH = APP_DIR / "config.toml"

# Dotenv files loaded in order; later entries take priority.
_ENV_FILES = [
    str(APP_DIR / ".env"),  # user-level (~/.mailmind/.env)
    ".env",                  # project/cwd-level
]


class DatabaseSettings(BaseModel):
    path: Path = APP_DIR / "mailmind.db"


class VectorSettings(BaseModel):
    path: Path = APP_DIR / "chroma_db"


class GmailSettings(BaseModel):
    """Gmail-specific config. Set client_secret_path to your OAuth2 JSON file."""
    client_secret_path: Path | None = None


class OpenAISettings(BaseModel):
    api_key: str | None = None
    base_url: str | None = None


class AnthropicSettings(BaseModel):
    api_key: str | None = None


class OllamaSettings(BaseModel):
    base_url: str = "http://localhost:11434"
    default_model: str = "llama3.1:8b"


class LMStudioSettings(BaseModel):
    base_url: str = "http://localhost:1234/v1"
    api_key: str = "lm-studio"
    default_model: str = ""


class AISettings(BaseModel):
    default_provider: str = "ollama"
    default_model: str = ""
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    anthropic: AnthropicSettings = Field(default_factory=AnthropicSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    lmstudio: LMStudioSettings = Field(default_factory=LMStudioSettings)

    def resolved_model(self, override: str | None = None) -> str:
        """Return the best model name for the active provider."""
        if override:
            return override
        if self.default_model:
            return self.default_model
        provider = self.default_provider
        if provider == "lmstudio" and self.lmstudio.default_model:
            return self.lmstudio.default_model
        if provider == "ollama" and self.ollama.default_model:
            return self.ollama.default_model
        # Per-provider fallbacks if nothing is set
        fallbacks = {
            "openai": "gpt-4o-mini",
            "anthropic": "claude-3-haiku-20240307",
            "ollama": "llama3.1:8b",
            "lmstudio": "",
        }
        return fallbacks.get(provider, "")


class TomlConfigSettingsSource(PydanticBaseSettingsSource):
    """Load settings from ~/.mailmind/config.toml when present."""

    def __call__(self) -> dict[str, Any]:
        config_path = DEFAULT_CONFIG_PATH.expanduser()
        if not config_path.exists():
            return {}

        data = toml.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return data

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        data = self()
        if field_name in data:
            return data[field_name], field_name, False
        return None, field_name, False


class Settings(BaseSettings):
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    vector: VectorSettings = Field(default_factory=VectorSettings)
    gmail: GmailSettings = Field(default_factory=GmailSettings)
    ai: AISettings = Field(default_factory=AISettings)

    model_config = SettingsConfigDict(
        env_prefix="MAILMIND_",
        env_nested_delimiter="__",
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            TomlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )

    def ensure_runtime_paths(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        self.database.path.expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.vector.path.expanduser().mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_runtime_paths()
    return settings
