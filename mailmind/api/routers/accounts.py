"""Accounts routes — list connected accounts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from mailmind.api.deps import get_db
from mailmind.api.schemas import AccountOut
from mailmind.models.email import Account

router = APIRouter(prefix="/accounts", tags=["Accounts"])


@router.get("", response_model=list[AccountOut], summary="List connected accounts")
def list_accounts(db: Session = Depends(get_db)) -> list[AccountOut]:
    """Return all connected Gmail accounts."""
    accounts = list(db.scalars(select(Account).order_by(Account.created_at.asc())))
    return [AccountOut.model_validate(a) for a in accounts]


@router.get("/{account_id}", response_model=AccountOut, summary="Get account by ID")
def get_account(account_id: int, db: Session = Depends(get_db)) -> AccountOut:
    """Return details for a single connected account."""
    account = db.scalar(select(Account).where(Account.id == account_id))
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return AccountOut.model_validate(account)


@router.delete("/{account_id}", status_code=204, summary="Disconnect account")
def delete_account(account_id: int, db: Session = Depends(get_db)) -> None:
    """Remove a connected Gmail account and all its data.

    Note: This only removes local data. The OAuth token is revoked.
    """
    account = db.scalar(select(Account).where(Account.id == account_id))
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")

    try:
        from mailmind.services.gmail.auth import revoke_account
        revoke_account(account.email_address)
    except Exception:  # noqa: BLE001
        pass

    db.delete(account)
