"""Config routes — list AI models, set default model."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from mailmind.api.deps import get_settings_dep
from mailmind.api.schemas import ModelInfo, ModelsResponse, SetModelRequest
from mailmind.core.config import Settings

router = APIRouter(prefix="/config", tags=["Config"])


@router.get("/models", response_model=ModelsResponse, summary="List available AI models")
def list_models(settings: Settings = Depends(get_settings_dep)) -> ModelsResponse:
    """Return configured AI providers and their current models."""
    available = [
        ModelInfo(
            provider="ollama",
            model=settings.ai.ollama.default_model,
            description="Local Ollama model (requires Ollama running at base_url)",
        ),
        ModelInfo(
            provider="lmstudio",
            model=settings.ai.lmstudio.default_model or "—",
            description="LM Studio OpenAI-compatible local server",
        ),
        ModelInfo(
            provider="openai",
            model="gpt-4o-mini",
            description="OpenAI API (requires OPENAI_API_KEY)",
        ),
        ModelInfo(
            provider="anthropic",
            model="claude-3-haiku-20240307",
            description="Anthropic API (requires ANTHROPIC_API_KEY)",
        ),
    ]
    return ModelsResponse(
        default_provider=settings.ai.default_provider,
        default_model=settings.ai.resolved_model(),
        available=available,
    )


@router.put("/model", response_model=ModelsResponse, summary="Set default AI model")
def set_model(
    body: SetModelRequest,
    settings: Settings = Depends(get_settings_dep),
) -> ModelsResponse:
    """Update the default AI provider and model for this session.

    Note: Changes are not persisted to config.toml; use env vars or config file for permanent changes.
    """
    settings.ai.default_provider = body.provider
    settings.ai.default_model = body.model

    available = [
        ModelInfo(
            provider="ollama",
            model=settings.ai.ollama.default_model,
            description="Local Ollama model",
        ),
        ModelInfo(
            provider="lmstudio",
            model=settings.ai.lmstudio.default_model or "—",
            description="LM Studio local server",
        ),
        ModelInfo(
            provider="openai",
            model="gpt-4o-mini",
            description="OpenAI API",
        ),
        ModelInfo(
            provider="anthropic",
            model="claude-3-haiku-20240307",
            description="Anthropic API",
        ),
    ]
    return ModelsResponse(
        default_provider=settings.ai.default_provider,
        default_model=settings.ai.resolved_model(),
        available=available,
    )
