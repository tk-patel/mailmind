"""Gmail fetch/sync pipeline into local Email rows."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parseaddr

from dateutil import parser as date_parser
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.core.verbose import is_verbose
from mailmind.models.email import Account, Email
from mailmind.services.gmail.auth import get_credentials
from mailmind.services.gmail.client import GmailClient, parse_header_map


@dataclass(slots=True)
class SyncResult:
    new_count: int = 0
    updated_count: int = 0
    processed_count: int = 0


def _json_list_from_header(value: str | None) -> str | None:
    if not value:
        return None
    items = [item.strip() for item in value.split(",") if item.strip()]
    return json.dumps(items) if items else None


def _parse_sender(from_value: str | None) -> tuple[str | None, str]:
    display_name, sender_email = parseaddr(from_value or "")
    return (display_name or None), (sender_email or "unknown@unknown.local")


def _parse_received_at(date_value: str | None, fallback_epoch_ms: str | None) -> datetime:
    if date_value:
        try:
            parsed = date_parser.parse(date_value)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=UTC).replace(tzinfo=None)
            return parsed.astimezone(UTC).replace(tzinfo=None)
        except Exception:
            pass

    if fallback_epoch_ms:
        try:
            dt = datetime.fromtimestamp(int(fallback_epoch_ms) / 1000, tz=UTC)
            return dt.replace(tzinfo=None)
        except Exception:
            pass

    return datetime.utcnow()


def _has_attachments(payload: dict) -> int:
    for part in payload.get("parts", []) or []:
        if part.get("filename"):
            return 1
        if _has_attachments(part):
            return 1
    return 0


def sync_emails(
    account: Account,
    query: str,
    limit: int | None,
    db_session: Session,
    progress_callback: Callable[[int, int], None] | None = None,
) -> SyncResult:
    """Fetch Gmail messages and upsert them by provider message ID.

    ``limit`` is the maximum number of messages to sync, or ``None`` to sync every
    message returned by Gmail for the query (paginated list + full fetches).
    """
    creds = get_credentials(account.email_address)
    client = GmailClient(creds)
    listed = client.list_messages(query=query, max_results=limit)
    total = len(listed)
    if is_verbose():
        from rich.console import Console

        Console(stderr=True).print(f"[dim]sync_emails account={account.email_address!r} listed={total}[/]")

    result = SyncResult()
    for idx, item in enumerate(listed, start=1):
        message = client.get_message(item["id"])
        payload = message.get("payload", {})
        headers = parse_header_map(payload)

        sender_name, sender_email = _parse_sender(headers.get("from"))
        received_at = _parse_received_at(headers.get("date"), message.get("internalDate"))
        label_ids = message.get("labelIds", []) or []
        provider_id = message.get("id")
        if not provider_id:
            continue

        email_row = db_session.scalar(
            select(Email).where(
                Email.account_id == account.id,
                Email.provider_id == provider_id,
            )
        )

        values = {
            "thread_id": message.get("threadId"),
            "subject": headers.get("subject"),
            "sender_name": sender_name,
            "sender_email": sender_email,
            "recipients": _json_list_from_header(headers.get("to")),
            "cc": _json_list_from_header(headers.get("cc")),
            "received_at": received_at,
            "body_text": message.get("decoded_text_body"),
            "body_html": message.get("decoded_html_body"),
            "snippet": message.get("snippet"),
            "has_attachments": _has_attachments(payload),
            "size_bytes": int(message.get("sizeEstimate", 0) or 0),
            "is_read": 0 if "UNREAD" in label_ids else 1,
            "provider_labels": json.dumps(label_ids),
            "raw_headers": json.dumps(headers),
            "fetched_at": datetime.utcnow(),
        }

        if email_row is None:
            email_row = Email(
                account_id=account.id,
                provider_id=provider_id,
                **values,
            )
            db_session.add(email_row)
            result.new_count += 1
        else:
            for key, value in values.items():
                setattr(email_row, key, value)
            result.updated_count += 1

        result.processed_count += 1
        if progress_callback:
            progress_callback(idx, total)

    account.last_synced_at = datetime.utcnow()
    return result
