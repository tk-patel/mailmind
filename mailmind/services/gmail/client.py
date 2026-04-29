"""Thin Gmail API wrapper with retry/backoff."""

from __future__ import annotations

import base64
import time
from collections.abc import Callable
from email.header import decode_header, make_header
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from rich.console import Console

from mailmind.core.exceptions import FetchError
from mailmind.core.verbose import is_verbose


def _vv(msg: str) -> None:
    if not is_verbose():
        return
    Console(stderr=True).print(f"[dim]{msg}[/]")


class GmailClient:
    """Small convenience client around Gmail REST operations."""

    def __init__(self, credentials: Credentials) -> None:
        self._service = build("gmail", "v1", credentials=credentials, cache_discovery=False)

    def _with_backoff(self, fn: Callable[[], Any]) -> Any:
        delays = [1, 2, 4, 8]
        for attempt, delay in enumerate(delays, start=1):
            try:
                return fn()
            except HttpError as exc:
                status = getattr(exc.resp, "status", None)
                if status in (429, 500, 502, 503, 504) and attempt < len(delays):
                    time.sleep(delay)
                    continue
                raise FetchError(f"Gmail API request failed with status={status}") from exc
        raise FetchError("Gmail API request failed after retries.")

    def list_messages_page(
        self, query: str, max_results: int, page_token: str | None = None
    ) -> tuple[list[dict], str | None]:
        """Fetch one page of message refs (``id`` / ``threadId``) from ``messages.list``.

        ``max_results`` is capped at 500 (Gmail API maximum per request).
        """
        batch = max(1, min(500, max_results))
        request = self._service.users().messages().list(
            userId="me",
            q=query or None,
            maxResults=batch,
            pageToken=page_token,
        )
        response = self._with_backoff(lambda: request.execute())
        batch_msgs = response.get("messages") or []
        next_token = response.get("nextPageToken")
        _vv(
            f"gmail.list_messages_page q={query!r} batch={batch} "
            f"page_token={'set' if page_token else 'none'} next={'set' if next_token else 'none'} "
            f"→ {len(batch_msgs)} ids"
        )
        return batch_msgs, next_token

    def list_messages(self, query: str, max_results: int | None) -> list[dict]:
        """List message IDs that match a query.

        When ``max_results`` is ``None``, paginates until all matching IDs are collected
        (Gmail returns at most 500 per page). When set, stops after that many messages.
        """
        page_cap = 500
        messages: list[dict] = []
        page_token: str | None = None

        while True:
            if max_results is not None:
                remaining = max_results - len(messages)
                if remaining <= 0:
                    break
                batch = min(page_cap, remaining)
            else:
                batch = page_cap

            batch_msgs, page_token = self.list_messages_page(query, batch, page_token)
            if not batch_msgs:
                break
            messages.extend(batch_msgs)
            if not page_token:
                break
            if max_results is not None and len(messages) >= max_results:
                messages = messages[:max_results]
                break

        _vv(f"gmail.list_messages q={query!r} max={max_results} → {len(messages)} ids total")
        return messages

    def get_message(self, msg_id: str) -> dict:
        """Fetch one full message and include decoded body fields."""
        request = self._service.users().messages().get(userId="me", id=msg_id, format="full")
        message = self._with_backoff(lambda: request.execute())

        text_body, html_body = _extract_body(message.get("payload", {}))
        message["decoded_text_body"] = text_body
        message["decoded_html_body"] = html_body
        _vv(f"gmail.get_message id={msg_id}")
        return message

    def trash_message(self, msg_id: str) -> None:
        request = self._service.users().messages().trash(userId="me", id=msg_id)
        self._with_backoff(lambda: request.execute())
        _vv(f"gmail.trash_message id={msg_id}")

    def archive_message(self, msg_id: str) -> None:
        request = (
            self._service.users()
            .messages()
            .modify(userId="me", id=msg_id, body={"removeLabelIds": ["INBOX"]})
        )
        self._with_backoff(lambda: request.execute())
        _vv(f"gmail.archive_message id={msg_id}")


def _decode_mime_header(value: str | None) -> str | None:
    if not value:
        return value
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _decode_body_data(data: str | None) -> str | None:
    if not data:
        return None
    try:
        decoded = base64.urlsafe_b64decode(data.encode("utf-8"))
        return decoded.decode("utf-8", errors="replace")
    except Exception:
        return None


def _extract_body(payload: dict) -> tuple[str | None, str | None]:
    text_body: str | None = None
    html_body: str | None = None

    mime_type = payload.get("mimeType")
    body_data = payload.get("body", {}).get("data")
    if mime_type == "text/plain":
        text_body = _decode_body_data(body_data)
    elif mime_type == "text/html":
        html_body = _decode_body_data(body_data)

    for part in payload.get("parts", []) or []:
        part_text, part_html = _extract_body(part)
        if part_text and not text_body:
            text_body = part_text
        if part_html and not html_body:
            html_body = part_html

    return text_body, html_body


def parse_header_map(payload: dict) -> dict[str, str]:
    headers = payload.get("headers", []) or []
    result: dict[str, str] = {}
    for header in headers:
        name = header.get("name")
        value = header.get("value")
        if name and value:
            result[name.lower()] = _decode_mime_header(value) or value
    return result
