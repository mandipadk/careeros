"""Calendar scheduling endpoints."""
from flask import Blueprint, jsonify, request

bp = Blueprint("calendar", __name__, url_prefix="/api")


@bp.get("/calendar/slots")
def slots():
    from backend.app.services.calendar import free_slots, CalendarScopeMissing
    from backend.app.services.gmail import GmailNotConfigured, GmailAuthExpired
    try:
        return jsonify({"slots": free_slots(
            days_ahead=request.args.get("days", 7, type=int),
            slot_minutes=request.args.get("minutes", 30, type=int),
        )})
    except CalendarScopeMissing as e:
        return jsonify({"error": str(e), "needs_reconnect": True}), 409
    except (GmailNotConfigured, GmailAuthExpired) as e:
        return jsonify({"error": str(e), "needs_reconnect": True}), 409
    except Exception as e:  # noqa: BLE001
        if "insufficient" in str(e).lower() or "403" in str(e):
            return jsonify({"error": "Calendar access not granted — re-run `make gmail-auth`.", "needs_reconnect": True}), 409
        return jsonify({"error": str(e)}), 502


@bp.post("/calendar/event")
def event():
    data = request.get_json(force=True)
    from backend.app.services.calendar import create_event, CalendarScopeMissing
    try:
        res = create_event(
            summary=data.get("summary", "Intro call"),
            start_iso=data["start"], end_iso=data["end"],
            attendee_email=data.get("attendee_email"),
            description=data.get("description", ""),
        )
        return jsonify(res)
    except CalendarScopeMissing as e:
        return jsonify({"error": str(e), "needs_reconnect": True}), 409
    except KeyError:
        return jsonify({"error": "start and end are required"}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 502
