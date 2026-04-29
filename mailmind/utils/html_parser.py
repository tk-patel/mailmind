"""Strip HTML markup from email bodies, returning clean plain text."""

from __future__ import annotations

import html
import re


_TAG_RE = re.compile(r"<[^>]+>", re.DOTALL)
_MULTI_NL = re.compile(r"\n{3,}")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")


def html_to_text(raw: str) -> str:
    """Convert an HTML string to readable plain text.

    Strips tags, decodes HTML entities, collapses whitespace.
    """
    if not raw:
        return ""

    # Replace common block-level tags with newlines before stripping
    text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li|tr|h[1-6])\s*>", "\n", text, flags=re.IGNORECASE)

    # Strip all remaining tags
    text = _TAG_RE.sub("", text)

    # Decode HTML entities (&amp; &lt; &nbsp; etc.)
    text = html.unescape(text)

    # Collapse excessive whitespace
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NL.sub("\n\n", text)
    return text.strip()


_HTML_DETECT_RE = re.compile(r"<(?:html|body|div|table|td|tr|span|p|a)\b", re.IGNORECASE)


def clean_email_body(body_text: str | None, body_html: str | None) -> str:
    """Return the best available plain-text representation of an email body.

    If body_text looks like it contains embedded HTML markup, it is cleaned
    the same way as body_html. Otherwise body_text is returned as-is.
    """
    if body_text and body_text.strip():
        if _HTML_DETECT_RE.search(body_text):
            return html_to_text(body_text)
        return body_text.strip()
    if body_html:
        return html_to_text(body_html)
    return ""
