"""Gmail OAuth flow and credential lifecycle."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from sqlalchemy import select

from mailmind.core.config import APP_DIR, get_settings
from mailmind.core.database import get_session, init_db
from mailmind.core.exceptions import AuthError
from mailmind.models.email import Account
from mailmind.utils.token_store import delete_token, load_token, save_token, token_path_for_email

SCOPES = (
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.readonly",
)


def _client_secret_path() -> Path:
    # 1. MAILMIND_GMAIL__CLIENT_SECRET_PATH via settings (preferred)
    settings_path = get_settings().gmail.client_secret_path
    if settings_path:
        resolved = settings_path.expanduser()
        if resolved.exists():
            return resolved

    # 2. Legacy bare env var (backward compat)
    env_value = os.environ.get("MAILMIND_GMAIL_CLIENT_SECRET_PATH")
    if env_value:
        env_path = Path(env_value).expanduser()
        if env_path.exists():
            return env_path

    package_root = Path(__file__).resolve().parents[3]
    candidate_paths = [
        APP_DIR / "google_client_secret.json",
        Path.cwd() / "google_client_secret.json",
        Path.cwd().parent / "google_client_secret.json",
        Path.cwd() / "mailmind" / "google_client_secret.json",
        package_root / "google_client_secret.json",
        package_root / "mailmind" / "google_client_secret.json",
    ]
    for path in candidate_paths:
        if path.exists():
            return path

    raise AuthError(
        "Missing Gmail OAuth client file. Set MAILMIND_GMAIL_CLIENT_SECRET_PATH "
        "or place google_client_secret.json in ~/.mailmind/, project root, or mailmind/."
    )


def _credentials_to_token_dict(creds: Credentials) -> dict:
    return {
        "token": creds.token,
        "refresh_token": creds.refresh_token,
        "token_uri": creds.token_uri,
        "client_id": creds.client_id,
        "client_secret": creds.client_secret,
        "scopes": list(creds.scopes or SCOPES),
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
    }


def _credentials_from_token_dict(token_dict: dict) -> Credentials:
    creds = Credentials.from_authorized_user_info(token_dict, scopes=SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return creds


def _resolve_account_identity(creds: Credentials) -> tuple[str, str | None]:
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    profile = service.users().getProfile(userId="me").execute()
    email_address = profile.get("emailAddress")
    if not email_address:
        raise AuthError("Unable to resolve Gmail address from profile.")

    id_token = getattr(creds, "id_token", None) or {}
    display_name = id_token.get("name") if isinstance(id_token, dict) else None
    return email_address.strip().lower(), display_name


def connect_account() -> Account:
    """Run OAuth flow and create/update local account record."""
    init_db()
    flow = InstalledAppFlow.from_client_secrets_file(
        str(_client_secret_path()),
        scopes=list(SCOPES),
    )
    creds = flow.run_local_server(port=0)

    if not creds.valid:
        raise AuthError("OAuth flow completed but credentials are invalid.")

    email_address, display_name = _resolve_account_identity(creds)
    token_path = token_path_for_email(email_address)
    save_token(email_address, _credentials_to_token_dict(creds))

    with get_session() as session:
        account = session.scalar(select(Account).where(Account.email_address == email_address))
        if account is None:
            account = Account(
                provider="gmail",
                email_address=email_address,
                display_name=display_name,
                token_path=str(token_path),
                is_active=1,
            )
            session.add(account)
        else:
            account.token_path = str(token_path)
            account.display_name = display_name or account.display_name
            account.is_active = 1

        session.flush()
        session.refresh(account)
        session.expunge(account)
        return account


def get_credentials(email: str) -> Credentials:
    """Load credentials from encrypted store and refresh if needed."""
    init_db()
    email_address = email.strip().lower()
    with get_session() as session:
        account = session.scalar(select(Account).where(Account.email_address == email_address))
        if account is None:
            raise AuthError(f"No account found for {email_address}")
        if not account.is_active:
            raise AuthError(f"Account {email_address} is inactive.")

    try:
        token_dict = load_token(email_address)
    except FileNotFoundError as exc:
        raise AuthError(f"No token found for {email_address}") from exc

    creds = _credentials_from_token_dict(token_dict)
    if not creds.valid:
        raise AuthError(f"Credentials for {email_address} are invalid.")

    if creds.expiry:
        expiry = creds.expiry.astimezone(UTC)
        if expiry <= datetime.now(UTC) and creds.refresh_token:
            creds.refresh(Request())

    save_token(email_address, _credentials_to_token_dict(creds))
    return creds


def revoke_account(email: str) -> None:
    """Deactivate account and remove local token."""
    init_db()
    email_address = email.strip().lower()
    with get_session() as session:
        account = session.scalar(select(Account).where(Account.email_address == email_address))
        if account is None:
            raise AuthError(f"No account found for {email_address}")
        account.is_active = 0

    delete_token(email_address)
