"""Anthropic wrapper: model routing, concurrency cap, retry/backoff, JSON helpers.

All text returned here is run through textutil.sanitize (no em/en dashes) and
every call carries the house style instruction, so the no-dash rule holds system
wide without each call site having to remember it."""
import json
import re
import threading
import time

from backend import config
from backend.app.textutil import sanitize, sanitize_obj, with_style

_client = None
_client_lock = threading.Lock()
# Cap concurrent Claude calls across background threads.
_semaphore = threading.Semaphore(3)


class ClaudeUnavailable(RuntimeError):
    pass


def available() -> bool:
    """True when AI calls can be made — either an Anthropic key or, for the
    Vertex provider, a configured GCP project (uses ADC for auth)."""
    if config.AI_PROVIDER == "vertex":
        return bool(config.VERTEX_PROJECT_ID)
    return bool(config.ANTHROPIC_API_KEY)


def _get_client():
    global _client
    with _client_lock:
        if _client is None:
            import anthropic
            if config.AI_PROVIDER == "vertex":
                if not config.VERTEX_PROJECT_ID:
                    raise ClaudeUnavailable(
                        "AI_PROVIDER=vertex but ANTHROPIC_VERTEX_PROJECT_ID is not set"
                    )
                _client = anthropic.AnthropicVertex(
                    project_id=config.VERTEX_PROJECT_ID, region=config.VERTEX_REGION
                )
            else:
                if not config.ANTHROPIC_API_KEY:
                    raise ClaudeUnavailable("ANTHROPIC_API_KEY is not set")
                _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client


def _complete_raw(prompt, system=None, model=None, max_tokens=1024, temperature=0.4, smart=False):
    """Raw assistant text (no sanitize), with style instruction + retry/backoff."""
    model = model or (config.MODEL_SMART if smart else config.MODEL_CHEAP)
    client = _get_client()
    kwargs = {
        "model": model, "max_tokens": max_tokens, "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
        "system": with_style(system),
    }

    last_err = None
    with _semaphore:
        for attempt in range(4):
            try:
                resp = client.messages.create(**kwargs)
                return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                msg = str(exc).lower()
                if "overloaded" in msg or "rate" in msg or "429" in msg or "529" in msg:
                    time.sleep(2 ** attempt)
                    continue
                raise
    raise ClaudeUnavailable(f"Claude call failed after retries: {last_err}")


def complete(prompt, system=None, model=None, max_tokens=1024, temperature=0.4, smart=False):
    """Return sanitized assistant text for a single user prompt."""
    return sanitize(_complete_raw(prompt, system=system, model=model,
                                  max_tokens=max_tokens, temperature=temperature, smart=smart))


def search_available() -> bool:
    """Whether to attempt the server-side web_search tool. Supported on the
    direct Anthropic API and on Vertex; complete_with_search() falls back to a
    plain completion if a given backend rejects the tool, so this stays True
    whenever AI is configured at all."""
    return available()


def complete_with_search(prompt, system=None, model=None, max_tokens=2000, max_searches=4):
    """Run a completion with Anthropic's server-side web_search tool. Returns
    (text, sources[]). Falls back to a plain completion if search isn't available."""
    if not search_available():
        return complete(prompt, system=system, model=model, max_tokens=max_tokens), []
    client = _get_client()
    kwargs = {
        "model": model or config.MODEL_CHEAP,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
        "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}],
        "system": with_style(system),
    }
    with _semaphore:
        for attempt in range(3):
            try:
                resp = client.messages.create(**kwargs)
                text, sources = "", []
                for b in resp.content:
                    bt = getattr(b, "type", None)
                    if bt == "text":
                        text += b.text
                    elif bt == "web_search_tool_result":
                        for item in (getattr(b, "content", None) or []):
                            url = getattr(item, "url", None)
                            if url:
                                sources.append({"url": url, "title": getattr(item, "title", "")})
                return sanitize(text.strip()), sources
            except Exception as exc:  # noqa: BLE001
                msg = str(exc).lower()
                if attempt < 2 and ("overloaded" in msg or "rate" in msg or "429" in msg or "529" in msg):
                    time.sleep(2 ** attempt)
                    continue
                # On any hard failure, degrade to a no-search completion.
                return complete(prompt, system=system, model=model, max_tokens=max_tokens), []
    return "", []


def complete_json(prompt, system=None, model=None, max_tokens=1500, smart=False,
                  default=None, temperature=0.2):
    """Like complete() but parse a JSON object/array out of the response. Parses
    the raw text (so sanitize can't disturb JSON syntax), then sanitizes every
    string value in the result."""
    try:
        text = _complete_raw(prompt, system=system, model=model, max_tokens=max_tokens,
                             temperature=temperature, smart=smart)
    except Exception:
        # API/auth/connection failure (e.g. expired Vertex ADC). Degrade to the
        # caller's default so features fall back gracefully instead of 500ing.
        if default is not None:
            return default
        raise
    parsed = _extract_json(text)
    if parsed is None:
        if default is not None:
            return default
        raise ValueError(f"Could not parse JSON from model output: {text[:200]}")
    return sanitize_obj(parsed)


def _extract_json(text):
    text = text.strip()
    # Strip ```json fences if present
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Find the first {...} or [...] block
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                continue
    return None
