"""Gmail integration: OAuth (Desktop flow), send, reply polling.

Run `python -m backend.app.services.gmail authorize` once to grant access.
Token is stored at secrets/google_token.json and auto-refreshed.
"""
import base64
import sys
from datetime import datetime, timezone
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime

from backend import config


class GmailNotConfigured(RuntimeError):
    pass


class GmailAuthExpired(RuntimeError):
    pass


# ── Auth ────────────────────────────────────────────────────────────────
def _load_credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    if not config.GOOGLE_TOKEN_FILE.exists():
        raise GmailNotConfigured(
            "Gmail not authorized. Run `make gmail-auth` after placing "
            "secrets/google_client_secret.json."
        )
    creds = Credentials.from_authorized_user_file(str(config.GOOGLE_TOKEN_FILE), config.GMAIL_SCOPES)
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            config.GOOGLE_TOKEN_FILE.write_text(creds.to_json())
        except Exception as exc:  # refresh tokens expire ~7d on Testing consent
            raise GmailAuthExpired(f"Gmail token refresh failed — re-run `make gmail-auth`: {exc}")
    return creds


def get_service():
    from googleapiclient.discovery import build
    creds = _load_credentials()
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def authorize():
    """Interactive: open browser, capture token. Used by `make gmail-auth`."""
    import json

    from google_auth_oauthlib.flow import InstalledAppFlow

    if not config.GOOGLE_CLIENT_SECRET_FILE.exists():
        print(f"✗ Missing {config.GOOGLE_CLIENT_SECRET_FILE}")
        print("  Create an OAuth *Desktop app* client in Google Cloud Console")
        print("  (Gmail API enabled), download it, and save it there.")
        sys.exit(1)

    secret = json.loads(config.GOOGLE_CLIENT_SECRET_FILE.read_text())
    is_web = "web" in secret
    port = config.GMAIL_OAUTH_PORT
    redirect_uri = f"http://localhost:{port}/" if port else "http://localhost:<random port>/"

    if is_web:
        print("⚠  This is a *Web application* OAuth client.")
        if not port:
            print("   Web clients reject random redirect ports, which causes")
            print("   'Error 400: redirect_uri_mismatch'. Either:")
            print("   (a) Recreate the client as Application type 'Desktop app' (easiest), or")
            print("   (b) Keep it, but pick a fixed port and register the redirect URI:")
            print("         1. Set GMAIL_OAUTH_PORT=8765 in your .env")
            print("         2. In the Cloud Console, add Authorized redirect URI:")
            print("              http://localhost:8765/")
            print("         3. Re-run `make gmail-auth`")
            sys.exit(1)
        print(f"   Using fixed port {port}. Ensure this redirect URI is registered")
        print(f"   on the client in the Cloud Console: {redirect_uri}")

    print(f"→ Opening browser for consent (redirect: {redirect_uri}) …")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(config.GOOGLE_CLIENT_SECRET_FILE), config.GMAIL_SCOPES)
    creds = flow.run_local_server(port=port)
    config.GOOGLE_TOKEN_FILE.write_text(creds.to_json())
    print(f"✓ Gmail authorized. Token saved to {config.GOOGLE_TOKEN_FILE}")


def profile_email():
    try:
        svc = get_service()
        return svc.users().getProfile(userId="me").execute().get("emailAddress", "")
    except Exception:
        return ""


# ── Send ────────────────────────────────────────────────────────────────
def send_email(to_email, subject, body, thread_id=None, in_reply_to=None):
    """Send a plaintext email. Returns {'id', 'threadId'}."""
    svc = get_service()
    msg = MIMEText(body)
    msg["to"] = to_email
    msg["subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    payload = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id
    return svc.users().messages().send(userId="me", body=payload).execute()


# ── Reply polling ───────────────────────────────────────────────────────
def poll_replies():
    """Walk live outbound threads, record any new inbound messages as replies.

    Returns the number of new replies recorded. No-op (returns 0) if Gmail
    isn't configured, so the scheduler can run harmlessly before setup.
    """
    from backend.app.common import log_event
    from backend.app.extensions import db
    from backend.app.models import Company, Reply, SentEmail, FollowUp

    if not config.GOOGLE_TOKEN_FILE.exists():
        return 0
    try:
        svc = get_service()
    except (GmailNotConfigured, GmailAuthExpired):
        return 0

    me = (profile_email() or config_profile_email()).lower()

    # Distinct threads from outbound emails to companies still "live".
    live_statuses = ("sent", "replied", "call")
    rows = (db.session.query(SentEmail)
            .join(Company, SentEmail.company_id == Company.id)
            .filter(Company.status.in_(live_statuses), SentEmail.gmail_thread_id != "")
            .all())
    threads = {}
    for s in rows:
        threads.setdefault(s.gmail_thread_id, s)

    seen = {r.gmail_message_id for r in db.session.query(Reply.gmail_message_id).all() if r.gmail_message_id}
    new_count = 0

    for thread_id, sent in threads.items():
        try:
            thread = svc.users().threads().get(userId="me", id=thread_id, format="metadata",
                                               metadataHeaders=["From", "Subject", "Date"]).execute()
        except Exception:
            continue
        for m in thread.get("messages", []):
            mid = m.get("id")
            if mid in seen:
                continue
            headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
            sender = headers.get("from", "").lower()
            if me and me in sender:
                continue  # our own outbound message
            # Inbound message we haven't recorded.
            body = _fetch_body(svc, mid)
            received = _parse_date(headers.get("date"))
            reply = Reply(
                company_id=sent.company_id, sent_email_id=sent.id,
                gmail_thread_id=thread_id, gmail_message_id=mid,
                from_email=headers.get("from", ""), subject=headers.get("subject", ""),
                snippet=m.get("snippet", ""), body=body, received_at=received,
                is_handled=False,
            )
            db.session.add(reply)
            seen.add(mid)
            new_count += 1

            co = db.session.get(Company, sent.company_id)
            if co and co.status == "sent":
                co.status = "replied"
            # Cancel any pending follow-up on this thread.
            for fu in db.session.query(FollowUp).filter_by(company_id=sent.company_id, status="pending").all():
                fu.status = "cancelled"
            log_event("reply_received", company_id=sent.company_id, from_email=headers.get("from", ""))

    if new_count:
        db.session.commit()
        _classify_new_replies()
    return new_count


def _fetch_body(svc, message_id):
    try:
        full = svc.users().messages().get(userId="me", id=message_id, format="full").execute()
        return _extract_text(full.get("payload", {}))
    except Exception:
        return ""


def _extract_text(payload):
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", "replace")
    for part in payload.get("parts", []) or []:
        text = _extract_text(part)
        if text:
            return text
    data = payload.get("body", {}).get("data")
    if data:
        return base64.urlsafe_b64decode(data).decode("utf-8", "replace")
    return ""


def _parse_date(value):
    if not value:
        return datetime.now(timezone.utc)
    try:
        return parsedate_to_datetime(value)
    except Exception:
        return datetime.now(timezone.utc)


def _classify_new_replies():
    """Best-effort sentiment + intent tagging on unclassified replies via Claude."""
    from backend.app.extensions import db
    from backend.app.models import Reply
    from backend.app.services import claude, emailgen

    if not claude.available():
        return
    pending = db.session.query(Reply).filter(
        (Reply.intent == "") | (Reply.intent.is_(None))
    ).all()
    for r in pending[:10]:
        emailgen.classify_reply(r)
    db.session.commit()


def config_profile_email():
    """Fallback to the configured profile email if Gmail profile lookup fails."""
    from backend.app.extensions import db
    from backend.app.models import Profile
    p = db.session.get(Profile, 1)
    return (p.email if p else "") or ""


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "authorize":
        authorize()
    else:
        print("usage: python -m backend.app.services.gmail authorize")
