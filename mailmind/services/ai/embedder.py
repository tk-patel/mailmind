"""Text embedding service.

Generates vector embeddings using configured AI providers for semantic search.
"""

from __future__ import annotations

from mailmind.core.verbose import approx_token_count, is_verbose
from mailmind.services.ai.provider import AIProvider


def embed_text(text: str, provider: AIProvider, max_chars: int = 8000) -> list[float]:
    """Generate a vector embedding for the given text.

    Text is truncated to ``max_chars`` before embedding to stay within provider limits.
    """
    truncated = text[:max_chars] if len(text) > max_chars else text
    if is_verbose():
        from rich.console import Console

        Console(stderr=True).print(f"[dim]embed_text ~{approx_token_count(truncated)} tok[/]")
    return provider.embed(truncated)
