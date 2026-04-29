"""AI provider abstraction layer.

Supports Ollama (local), OpenAI, Anthropic, and LM Studio (OpenAI-compatible).
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field, field_validator

from mailmind.core.config import AISettings
from mailmind.core.verbose import approx_token_count, is_verbose


def _verbose_diag(kind: str, detail: str) -> None:
    if not is_verbose():
        return
    from rich.console import Console

    Console(stderr=True).print(f"[dim]{kind}: {detail}[/]")


def _verbose_tokens(kind: str, text: str) -> None:
    if not is_verbose():
        return
    _verbose_diag(kind, f"~{approx_token_count(text)} tok ({len(text)} chars)")


# ---------------------------------------------------------------------------
# Shared response model
# ---------------------------------------------------------------------------


class Entities(BaseModel):
    people: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)


class ClassificationResult(BaseModel):
    importance_label: str = "inbox"
    importance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    category: str = "notification"
    summary: str = ""
    action_suggestion: str = ""
    sentiment: str = "neutral"
    topics: list[str] = Field(default_factory=list)
    entities: Entities = Field(default_factory=Entities)

    @field_validator("importance_label")
    @classmethod
    def validate_importance_label(cls, v: str) -> str:
        allowed = {"inbox", "archive", "trash", "review"}
        return v if v in allowed else "inbox"

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        allowed = {"newsletter", "transactional", "personal", "work", "promotional", "notification"}
        return v if v in allowed else "notification"

    @field_validator("sentiment")
    @classmethod
    def validate_sentiment(cls, v: str) -> str:
        allowed = {"positive", "neutral", "negative", "urgent"}
        return v if v in allowed else "neutral"

    @field_validator("importance_score", mode="before")
    @classmethod
    def clamp_score(cls, v: Any) -> float:
        try:
            f = float(v)
            return max(0.0, min(1.0, f))
        except (TypeError, ValueError):
            return 0.5


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are an email triage assistant. Analyze emails and respond with structured JSON only — no markdown, no explanation, no extra text.

Classification rules:
- importance_label: "inbox" (needs attention), "archive" (safe to archive), "trash" (can be deleted), "review" (needs human review)
- category: "newsletter", "transactional", "personal", "work", "promotional", "notification"
- sentiment: "positive", "neutral", "negative", "urgent"
- importance_score: 0.0–1.0 confidence that this email belongs in the chosen label

Respond ONLY with valid JSON:
{
  "importance_label": "archive",
  "importance_score": 0.85,
  "category": "newsletter",
  "summary": "2-3 sentence summary of the email.",
  "action_suggestion": "No action required. Safe to archive.",
  "sentiment": "neutral",
  "topics": ["topic1", "topic2"],
  "entities": {
    "people": [],
    "companies": ["ExampleCorp"],
    "dates": []
  }
}"""

_USER_TEMPLATE = """From: {sender_name} <{sender_email}>
Subject: {subject}
Date: {received_at}
---
{body}"""


def build_prompt(
    sender_name: str,
    sender_email: str,
    subject: str,
    received_at: str,
    body: str,
    max_body_chars: int = 6000,
) -> str:
    return _USER_TEMPLATE.format(
        sender_name=sender_name or "",
        sender_email=sender_email,
        subject=subject or "(no subject)",
        received_at=received_at,
        body=body[:max_body_chars] if body else "(no body)",
    )


def _extract_json(text: str) -> dict:
    """Extract first JSON object from text (handles markdown code fences)."""
    # Strip markdown code fences
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    # Find first { ... } block
    start = cleaned.find("{")
    end = cleaned.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(cleaned[start:end])
    return json.loads(cleaned)


def _parse_classification(raw: str) -> ClassificationResult:
    """Parse raw LLM text into a ClassificationResult, with fallback."""
    try:
        data = _extract_json(raw)
        return ClassificationResult.model_validate(data)
    except Exception:
        return ClassificationResult()


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------


class AIProvider(ABC):
    """Common interface for all AI providers."""

    @abstractmethod
    def classify(self, text: str) -> ClassificationResult:
        """Classify an email text, returning structured metadata."""

    @abstractmethod
    def summarize(self, text: str) -> str:
        """Return a 2-3 sentence summary of the email."""

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        """Return a vector embedding for the given text."""

    @abstractmethod
    def chat(self, messages: list[dict[str, str]]) -> str:
        """Send a chat message and return the assistant reply."""


# ---------------------------------------------------------------------------
# Ollama provider
# ---------------------------------------------------------------------------


class OllamaProvider(AIProvider):
    def __init__(self, base_url: str, model: str) -> None:
        import ollama as _ollama

        self._ollama = _ollama
        self._client = _ollama.Client(host=base_url)
        self.model = model
        self.embed_model = "nomic-embed-text"

    def classify(self, text: str) -> ClassificationResult:
        _verbose_tokens("ollama.classify", text)
        response = self._client.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
            format="json",
        )
        raw = response["message"]["content"]
        return _parse_classification(raw)

    def summarize(self, text: str) -> str:
        response = self._client.chat(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "Summarize this email in 2-3 sentences. Reply with the summary only.",
                },
                {"role": "user", "content": text},
            ],
        )
        return response["message"]["content"].strip()

    def embed(self, text: str) -> list[float]:
        _verbose_tokens("ollama.embed", text)
        response = self._client.embeddings(model=self.embed_model, prompt=text)
        return response["embedding"]

    def chat(self, messages: list[dict[str, str]]) -> str:
        if is_verbose():
            combined = "".join(m.get("content", "") for m in messages)
            n = len(combined)
            _verbose_diag(
                "ollama.chat",
                f"messages total {n} chars (~{approx_token_count(combined)} tok)",
            )
        response = self._client.chat(model=self.model, messages=messages)
        return response["message"]["content"].strip()


# ---------------------------------------------------------------------------
# OpenAI provider (also used for LM Studio)
# ---------------------------------------------------------------------------


class OpenAIProvider(AIProvider):
    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str | None = None,
    ) -> None:
        from openai import OpenAI

        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)
        self.model = model

    def _chat_json(self, messages: list[dict[str, str]]) -> str:
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return resp.choices[0].message.content or "{}"

    def classify(self, text: str) -> ClassificationResult:
        _verbose_tokens("openai.classify", text)
        raw = self._chat_json(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ]
        )
        return _parse_classification(raw)

    def summarize(self, text: str) -> str:
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "Summarize this email in 2-3 sentences. Reply with the summary only.",
                },
                {"role": "user", "content": text},
            ],
            temperature=0.2,
        )
        return (resp.choices[0].message.content or "").strip()

    def embed(self, text: str) -> list[float]:
        _verbose_tokens("openai.embed", text)
        resp = self._client.embeddings.create(
            model="text-embedding-3-small",
            input=text[:8000],
        )
        return resp.data[0].embedding

    def chat(self, messages: list[dict[str, str]]) -> str:
        if is_verbose():
            combined = "".join(m.get("content", "") for m in messages)
            _verbose_diag(
                "openai.chat",
                f"messages ~{approx_token_count(combined)} tok ({len(combined)} chars)",
            )
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.4,
        )
        return (resp.choices[0].message.content or "").strip()


# ---------------------------------------------------------------------------
# LM Studio provider (OpenAI-compatible local API)
# ---------------------------------------------------------------------------


_LMSTUDIO_JSON_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "classification",
        "strict": False,
        "schema": {
            "type": "object",
            "properties": {
                "importance_label": {"type": "string", "enum": ["inbox", "archive", "trash", "review"]},
                "importance_score": {"type": "number"},
                "category": {
                    "type": "string",
                    "enum": ["newsletter", "transactional", "personal", "work", "promotional", "notification"],
                },
                "summary": {"type": "string"},
                "action_suggestion": {"type": "string"},
                "sentiment": {"type": "string", "enum": ["positive", "neutral", "negative", "urgent"]},
                "topics": {"type": "array", "items": {"type": "string"}},
                "entities": {
                    "type": "object",
                    "properties": {
                        "people": {"type": "array", "items": {"type": "string"}},
                        "companies": {"type": "array", "items": {"type": "string"}},
                        "dates": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["people", "companies", "dates"],
                    "additionalProperties": False,
                },
            },
            "required": [
                "importance_label",
                "importance_score",
                "category",
                "summary",
                "action_suggestion",
                "sentiment",
                "topics",
                "entities",
            ],
            "additionalProperties": False,
        },
    },
}


class LMStudioProvider(OpenAIProvider):
    """LM Studio exposes an OpenAI-compatible REST API at localhost:1234."""

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        super().__init__(api_key=api_key, model=model, base_url=base_url)
        self._embed_model = "text-embedding-nomic-embed-text-v1.5"

    def _chat_json(self, messages: list[dict[str, str]]) -> str:
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            response_format=_LMSTUDIO_JSON_SCHEMA,  # type: ignore[arg-type]
            temperature=0.1,
        )
        return resp.choices[0].message.content or "{}"

    def embed(self, text: str) -> list[float]:
        _verbose_tokens("lmstudio.embed", text)
        resp = self._client.embeddings.create(
            model=self._embed_model,
            input=text[:8000],
        )
        return resp.data[0].embedding


# ---------------------------------------------------------------------------
# Anthropic provider
# ---------------------------------------------------------------------------


class AnthropicProvider(AIProvider):
    def __init__(self, api_key: str, model: str = "claude-haiku-20240307") -> None:
        from anthropic import Anthropic

        self._client = Anthropic(api_key=api_key)
        self.model = model

    def classify(self, text: str) -> ClassificationResult:
        _verbose_tokens("anthropic.classify", text)
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=512,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
        )
        raw = resp.content[0].text
        return _parse_classification(raw)

    def summarize(self, text: str) -> str:
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=256,
            system="Summarize this email in 2-3 sentences. Reply with the summary only.",
            messages=[{"role": "user", "content": text}],
        )
        return resp.content[0].text.strip()

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError("Anthropic does not provide an embedding API.")

    def chat(self, messages: list[dict[str, str]]) -> str:
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user_msgs = [m for m in messages if m["role"] != "system"]
        if is_verbose():
            payload = system + "".join(m.get("content", "") for m in user_msgs)
            _verbose_diag(
                "anthropic.chat",
                f"prompt ~{approx_token_count(payload)} tok ({len(payload)} chars)",
            )
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system,
            messages=user_msgs,  # type: ignore[arg-type]
        )
        return resp.content[0].text.strip()


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def get_provider(settings: AISettings, override_provider: str | None = None, override_model: str | None = None) -> AIProvider:
    """Return the configured AI provider instance.

    Model resolution order:
      1. override_model CLI flag
      2. MAILMIND_AI__DEFAULT_MODEL / ai.default_model
      3. Provider-specific default (e.g. ai.lmstudio.default_model)
      4. Built-in fallback per provider
    """
    provider_name = override_provider or settings.default_provider
    model = settings.resolved_model(override_model)

    if provider_name == "ollama":
        return OllamaProvider(base_url=settings.ollama.base_url, model=model or "llama3.1:8b")

    if provider_name == "openai":
        if not settings.openai.api_key:
            raise ValueError(
                "OpenAI API key not configured. "
                "Set MAILMIND_AI__OPENAI__API_KEY in your .env file."
            )
        return OpenAIProvider(
            api_key=settings.openai.api_key,
            model=model or "gpt-4o-mini",
            base_url=settings.openai.base_url,
        )

    if provider_name == "anthropic":
        if not settings.anthropic.api_key:
            raise ValueError(
                "Anthropic API key not configured. "
                "Set MAILMIND_AI__ANTHROPIC__API_KEY in your .env file."
            )
        return AnthropicProvider(api_key=settings.anthropic.api_key, model=model or "claude-3-haiku-20240307")

    if provider_name == "lmstudio":
        lm = settings.lmstudio
        if not model:
            raise ValueError(
                "No model configured for LM Studio. "
                "Set MAILMIND_AI__DEFAULT_MODEL or MAILMIND_AI__LMSTUDIO__DEFAULT_MODEL in your .env file."
            )
        return LMStudioProvider(
            base_url=lm.base_url,
            api_key=lm.api_key,
            model=model,
        )

    raise ValueError(
        f"Unknown AI provider '{provider_name}'. "
        "Choose from: ollama, openai, anthropic, lmstudio."
    )
