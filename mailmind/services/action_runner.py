"""Batch Gmail actions (trash/archive) with SQLite audit trail."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.models.action_log import ActionLog
from mailmind.models.email import Account, Email, EmailLabel
from mailmind.models.label import Label
from mailmind.services.gmail.auth import get_credentials
from mailmind.services.gmail.client import GmailClient

GMAIL_CHUNK_SIZE = 20


@dataclass(frozen=True)
class BatchResult:
    """Outcome of a batch trash/archive run."""

    batch_id: str
    succeeded: int
    failed: int
    skipped: int


def _select_emails_for_label(db: Session, label_name: str, limit: int | None) -> list[Email]:
    label_id = db.scalar(select(Label.id).where(Label.name == label_name))
    if label_id is None:
        return []

    q = (
        select(Email)
        .join(EmailLabel, EmailLabel.email_id == Email.id)
        .where(EmailLabel.label_id == label_id)
        .order_by(Email.received_at.desc())
    )
    if limit is not None:
        q = q.limit(limit)
    return list(db.scalars(q).unique().all())


def _default_client(account: Account) -> GmailClient:
    return GmailClient(get_credentials(account.email_address))


def run_action(
    action: str,
    label: str,
    limit: int | None,
    dry_run: bool,
    db: Session,
    gmail_client: GmailClient | None = None,
    gmail_client_factory: Callable[[Account], GmailClient] | None = None,
    on_step: Callable[[Email, ActionLog], None] | None = None,
) -> BatchResult:
    """Execute trash or archive on emails that have the given MailMind label.

    Creates one ``action_log`` row per email (``pending``, then ``skipped`` / ``success`` / ``failed``).
    When ``dry_run`` is True, Gmail is never called and rows end as ``skipped``.

    For multiple accounts, either omit ``gmail_client`` and resolve credentials per ``Account`` via
    ``gmail_client_factory`` (default), or pass a single ``gmail_client`` only when every email belongs
    to one account (tests).
    """
    if action not in ("trash", "archive"):
        raise ValueError(f"Unsupported action: {action!r}")

    batch_id = str(uuid.uuid4())
    emails = _select_emails_for_label(db, label, limit)

    factory = gmail_client_factory or _default_client

    entries: list[tuple[Email, ActionLog]] = []
    for email in emails:
        log = ActionLog(
            email_id=email.id,
            action_type=action,
            source="cli",
            dry_run=1 if dry_run else 0,
            status="pending",
            batch_id=batch_id,
        )
        db.add(log)
        entries.append((email, log))

    db.flush()

    succeeded = failed = skipped = 0

    if not entries:
        return BatchResult(batch_id=batch_id, succeeded=0, failed=0, skipped=0)

    if dry_run:
        for email, log in entries:
            log.status = "skipped"
            skipped += 1
            if on_step:
                on_step(email, log)
        db.flush()
        return BatchResult(batch_id=batch_id, succeeded=0, failed=0, skipped=skipped)

    accounts_by_id: dict[int, Account] = {}
    acc_ids = {e.account_id for e, _ in entries}
    for acc in db.scalars(select(Account).where(Account.id.in_(acc_ids))):
        accounts_by_id[acc.id] = acc

    # Resolve Gmail client per account unless a single shared client is injected.
    clients_by_account: dict[int, GmailClient] = {}

    def client_for(email: Email) -> GmailClient:
        if gmail_client is not None:
            return gmail_client
        acc = accounts_by_id.get(email.account_id)
        if acc is None:
            raise RuntimeError(f"Missing account for email id={email.id}")
        if acc.id not in clients_by_account:
            clients_by_account[acc.id] = factory(acc)
        return clients_by_account[acc.id]

    # Process in chunks of up to GMAIL_CHUNK_SIZE messages (sequential API calls).
    for start in range(0, len(entries), GMAIL_CHUNK_SIZE):
        chunk = entries[start : start + GMAIL_CHUNK_SIZE]
        for email, log in chunk:
            try:
                client = client_for(email)
                if action == "trash":
                    client.trash_message(email.provider_id)
                else:
                    client.archive_message(email.provider_id)
                log.status = "success"
                succeeded += 1
            except Exception as exc:  # noqa: BLE001 — surface Gmail/API failures per row
                log.status = "failed"
                log.error_msg = str(exc)[:2000]
                failed += 1
            if on_step:
                on_step(email, log)
        db.flush()

    return BatchResult(batch_id=batch_id, succeeded=succeeded, failed=failed, skipped=skipped)
