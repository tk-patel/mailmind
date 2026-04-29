"""Tests for classification JSON parsing and ``ClassificationResult`` validation."""

from __future__ import annotations

import pytest

from mailmind.services.ai.provider import ClassificationResult, _extract_json, _parse_classification


def test_classification_result_invalid_enums_coerced() -> None:
    raw = {
        "importance_label": "not-a-real-label",
        "category": "bogus",
        "sentiment": "weird",
        "importance_score": "not-a-float",
        "summary": "ok",
        "action_suggestion": "none",
        "topics": [],
        "entities": {"people": [], "companies": [], "dates": []},
    }
    r = ClassificationResult.model_validate(raw)
    assert r.importance_label == "inbox"
    assert r.category == "notification"
    assert r.sentiment == "neutral"
    assert r.importance_score == 0.5


@pytest.mark.parametrize(
    ("blob", "expected_summary"),
    [
        ('```json\n{"summary": "x", "importance_label": "inbox"}\n```', "x"),
        ('Here you go:\n{"summary": "y", "importance_label": "archive"}', "y"),
    ],
)
def test_extract_json_markdown_and_prefix(blob: str, expected_summary: str) -> None:
    data = _extract_json(blob)
    assert data["summary"] == expected_summary


def test_parse_classification_malformed_returns_defaults() -> None:
    result = _parse_classification("not json at all {{{")
    assert result.summary == ""
    assert result.importance_label == "inbox"


def test_embedded_json_extracted() -> None:
    text = """noise prefix {"importance_label": "trash", "importance_score": 0.2, "category": "work",
    "summary": "hi", "action_suggestion": "del", "sentiment": "urgent",
    "topics": [], "entities": {"people": [], "companies": [], "dates": []}} trailing"""
    data = _extract_json(text)
    parsed = ClassificationResult.model_validate(data)
    assert parsed.importance_label == "trash"
    assert parsed.sentiment == "urgent"
