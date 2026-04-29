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
    processed_count: int = 0
    skipped_existing_count: int = 0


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


def _provider_ids_present(session: Session, account_id: int, ids: list[str]) -> set[str]:
    """Return Gmail ``provider_id`` values from ``ids`` that already exist (batched ``IN``)."""
    if not ids:
        return set()
    chunk_sz = 500
    found: set[str] = set()
    for start in range(0, len(ids), chunk_sz):
        chunk = ids[start : start + chunk_sz]
        rows = session.scalars(
            select(Email.provider_id).where(
                Email.account_id == account_id,
                Email.provider_id.in_(chunk),
            )
        ).all()
        found.update(rows)
    return found


def _has_attachments(payload: dict) -> int:
    for part in payload.get("parts", []) or []:
        if part.get("filename"):
            return 1
        if _has_attachments(part):
            return 1
    return 0


def _apply_new_email(
    *,
    account_id: int,
    message: dict,
    payload: dict,
    headers: dict[str, str],
) -> Email:
    sender_name, sender_email = _parse_sender(headers.get("from"))
    received_at = _parse_received_at(headers.get("date"), message.get("internalDate"))
    label_ids = message.get("labelIds", []) or []
    provider_id = message["id"]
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
    return Email(
        account_id=account_id,
        provider_id=provider_id,
        **values,
    )


def sync_emails(
    account: Account,
    query: str,
    limit: int | None,
    db_session: Session,
    progress_callback: Callable[[int, int], None] | None = None,
) -> SyncResult:
    """Fetch Gmail messages that are not already stored for this account.

    Message IDs from ``users.messages.list`` are compared to ``emails.provider_id``;
    **existing rows are skipped** (no ``messages.get`` call), reducing Gmail API usage.

    ``limit`` caps how many **new** rows to insert. ``None`` pages through Gmail until no
    more list results exist, inserting every message not yet in the database.

    Rows are inserts only during fetch — already-synced mail is never refreshed here.
    """
    creds = get_credentials(account.email_address)
    client = GmailClient(creds)

    result = SyncResult()
    page_token: str | None = None
    page_size = 500

    if is_verbose():
        from rich.console import Console

        Console(stderr=True).print(
            f"[dim]sync_emails account={account.email_address!r} "
            f"query={query!r} max_new={limit!r}[/]"
        )

    while True:
        if limit is not None and result.new_count >= limit:
            break

        batch, page_token = client.list_messages_page(query, page_size, page_token)
        if not batch:
            break

        ids = [m["id"] for m in batch if m.get("id")]
        if not ids:
            if not page_token:
                break
            continue

        existing = _provider_ids_present(db_session, account.id, ids)
        unseen = list(dict.fromkeys(i for i in ids if i not in existing))
        result.skipped_existing_count += len(ids) - len(unseen)

        for msg_id in unseen:
            if limit is not None and result.new_count >= limit:
                break

            message = client.get_message(msg_id)
            payload = message.get("payload", {})
            headers = parse_header_map(payload)
            provider_id = message.get("id")
            if not provider_id:
                continue

            email_row = _apply_new_email(
                account_id=account.id,
                message=message,
                payload=payload,
                headers=headers,
            )
            db_session.add(email_row)
            result.new_count += 1
            result.processed_count += 1
            db_session.flush()

            if progress_callback:
                done = result.new_count
                goal = limit if limit is not None else max(done, 1)
                progress_callback(done, goal)

        if limit is not None and result.new_count >= limit:
            break
        if not page_token:
            break

    account.last_synced_at = datetime.utcnow()
    return result
