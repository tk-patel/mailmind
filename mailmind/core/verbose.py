"""CLI-controlled verbose diagnostics (shared across CLI and services).

Enabled via ``mailmind --verbose …``. Avoid importing Rich here.
"""

from __future__ import annotations

_verbose = False


def set_verbose(enabled: bool) -> None:
    global _verbose
    _verbose = bool(enabled)


def is_verbose() -> bool:
    return _verbose


def approx_token_count(text: str) -> int:
    """Rough token estimate (~4 chars per token) for debug output."""
    return max(1, len(text) // 4)
