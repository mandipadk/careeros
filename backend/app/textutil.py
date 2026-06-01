"""Text hygiene with no app imports (safe to import anywhere).

The em-dash (and the prose en-dash) is a well-known tell of AI-generated text and
reads poorly to recruiters, so we strip them everywhere outward-facing: emails,
answers, résumé bullets, cover letters, dossiers, etc. Replacements favour the
comma; numeric ranges (3–8) keep a hyphen since that reads as "to".
"""
import re

EM = "—"  # —  em dash
EN = "–"  # –  en dash
_HORIZ = "―"  # ― horizontal bar
_MINUS = "−"  # − minus sign

_RANGE_EN = re.compile(r"(?<=\d)\s*[–—]\s*(?=\d)")   # 3–8 / 3—8  -> 3-8
_SPACED = re.compile(r"\s*[—―–]\s*")            # word — word -> word, word
_TIDY_DOUBLE = re.compile(r",\s*,+")
_TIDY_SPACE_COMMA = re.compile(r"\s+,")
_TIDY_COLON_COMMA = re.compile(r"([:;])\s*,")
_TIDY_COMMA_PUNCT = re.compile(r",\s*([.;:!?)])")


def sanitize(text):
    """Replace em/en dashes with appropriate punctuation. Idempotent. Non-strings
    pass through unchanged."""
    if not isinstance(text, str) or (EM not in text and EN not in text
                                     and _HORIZ not in text and _MINUS not in text):
        return text
    text = text.replace(_MINUS, "-")
    text = _RANGE_EN.sub("-", text)        # numeric ranges -> hyphen ("to")
    text = _SPACED.sub(", ", text)          # clause-joining dash -> comma
    text = text.replace(EM, ", ").replace(EN, ", ").replace(_HORIZ, ", ")
    text = _TIDY_DOUBLE.sub(", ", text)
    text = _TIDY_SPACE_COMMA.sub(",", text)
    text = _TIDY_COLON_COMMA.sub(r"\1 ", text)
    text = _TIDY_COMMA_PUNCT.sub(r"\1", text)
    return text


def sanitize_obj(obj):
    """Recursively sanitize all string values in a dict/list structure. Dict keys
    are left untouched; only values are cleaned."""
    if isinstance(obj, str):
        return sanitize(obj)
    if isinstance(obj, list):
        return [sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_obj(v) for k, v in obj.items()}
    return obj


# Style instruction appended to every model call so output avoids the tells in
# the first place (the deterministic sanitize above is the safety net).
STYLE_INSTRUCTION = (
    "Write in a natural, human voice. Never use em dashes or en dashes (— or –); "
    "use a comma, semicolon, or colon instead. Avoid AI cliches and filler."
)


def time_context():
    """A dynamic 'today is ...' line so the model calibrates to the present and
    treats its own training knowledge as possibly stale."""
    from datetime import datetime
    now = datetime.now()
    return (f"Today's date is {now:%B} {now.day}, {now.year}. Reason about what is "
            f"current and credible as of now; your training data may be stale, so do "
            f"not present outdated facts or trends as current.")


def with_style(system):
    """Append the house style instruction and today's date to a system prompt."""
    parts = [time_context(), STYLE_INSTRUCTION]
    if system:
        parts.insert(0, system)
    return "\n\n".join(parts)


def has_dashes(text) -> bool:
    return isinstance(text, str) and any(c in text for c in (EM, EN, _HORIZ))
