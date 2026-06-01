"""Google Calendar scheduling — free/busy slot finding + event creation with a
Meet link and attendee invite. Reuses the Gmail OAuth credentials (calendar
scopes added). Degrades clearly when the token lacks the calendar scope."""
import uuid
from datetime import datetime, time, timedelta

from backend import config
from backend.app.services.gmail import GmailAuthExpired, GmailNotConfigured, _load_credentials


class CalendarScopeMissing(RuntimeError):
    pass


def _local_tz():
    return datetime.now().astimezone().tzinfo


def has_calendar_scope() -> bool:
    """Read the GRANTED scopes from the saved token file. (Credentials loaded
    via from_authorized_user_file report the *requested* scopes, not what the
    user actually granted, so we can't trust creds.scopes here.)"""
    if not config.GOOGLE_TOKEN_FILE.exists():
        return False
    try:
        import json
        granted = json.loads(config.GOOGLE_TOKEN_FILE.read_text()).get("scopes") or []
    except Exception:
        return False
    return config.CALENDAR_SCOPE in granted


def _service():
    from googleapiclient.discovery import build
    if not has_calendar_scope():
        raise CalendarScopeMissing("Calendar access not granted — re-run `make gmail-auth` to enable scheduling.")
    creds = _load_credentials()
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def free_slots(days_ahead=7, slot_minutes=30, day_start=10, day_end=17, limit=6):
    """Return up to `limit` open weekday business-hour slots, avoiding busy times."""
    svc = _service()
    tz = _local_tz()
    now = datetime.now(tz)
    window_end = now + timedelta(days=days_ahead)
    fb = svc.freebusy().query(body={
        "timeMin": now.isoformat(), "timeMax": window_end.isoformat(),
        "items": [{"id": "primary"}],
    }).execute()
    busy = []
    for b in fb.get("calendars", {}).get("primary", {}).get("busy", []):
        busy.append((datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])))

    slots = []
    day = now.date()
    for _ in range(days_ahead + 1):
        if day.weekday() < 5:  # Mon–Fri
            cursor = datetime.combine(day, time(day_start), tzinfo=tz)
            end_of_day = datetime.combine(day, time(day_end), tzinfo=tz)
            while cursor + timedelta(minutes=slot_minutes) <= end_of_day:
                slot_end = cursor + timedelta(minutes=slot_minutes)
                if cursor > now and not any(cursor < be and slot_end > bs for bs, be in busy):
                    slots.append({
                        "start": cursor.isoformat(), "end": slot_end.isoformat(),
                        "label": cursor.strftime("%a %b %-d, %-I:%M %p"),
                    })
                    if len(slots) >= limit:
                        return slots
                cursor = slot_end
        day += timedelta(days=1)
    return slots


def create_event(summary, start_iso, end_iso, attendee_email=None, description=""):
    svc = _service()
    body = {
        "summary": summary, "description": description,
        "start": {"dateTime": start_iso}, "end": {"dateTime": end_iso},
        "conferenceData": {"createRequest": {
            "requestId": uuid.uuid4().hex,
            "conferenceSolutionKey": {"type": "hangoutsMeet"},
        }},
    }
    if attendee_email:
        body["attendees"] = [{"email": attendee_email}]
    event = svc.events().insert(
        calendarId="primary", body=body, conferenceDataVersion=1,
        sendUpdates="all" if attendee_email else "none",
    ).execute()
    return {"id": event.get("id"), "htmlLink": event.get("htmlLink"),
            "meet": event.get("hangoutLink", "")}
