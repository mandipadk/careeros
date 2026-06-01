"""Hacker News 'Ask HN: Who is hiring?' via the Algolia HN Search API.

config: { "limit": 40, "keywords": ["intern","new grad","backend"], "thread_id": <optional> }

Each top-level comment in the monthly thread is one posting. We optionally use
Claude to extract {company, url, role} from the free-text comment.
"""
import re

import requests

from backend.app.services.sources.base import Prospect

SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
ITEMS = "https://hn.algolia.com/api/v1/items/{}"
URL_RE = re.compile(r"https?://[^\s)>\]]+")


def _latest_thread_id():
    # search_by_date returns newest first; match the canonical thread title
    # ("Ask HN: Who is hiring? (Month Year)") and skip meta-discussion posts.
    r = requests.get(SEARCH, params={"query": "Ask HN: Who is hiring?",
                                     "tags": "story", "hitsPerPage": 20}, timeout=15)
    r.raise_for_status()
    for hit in r.json().get("hits", []):
        title = (hit.get("title", "") or "").lower().strip()
        if title.startswith("ask hn: who is hiring?"):
            return hit.get("objectID")
    return None


def fetch(cfg):
    limit = int(cfg.get("limit", 40))
    keywords = [k.lower() for k in cfg.get("keywords", [])]
    thread_id = cfg.get("thread_id") or _latest_thread_id()
    if not thread_id:
        return []

    r = requests.get(ITEMS.format(thread_id), timeout=20)
    r.raise_for_status()
    children = r.json().get("children", []) or []

    out = []
    for c in children:
        text = c.get("text") or ""
        if not text:
            continue
        plain = re.sub(r"<[^>]+>", " ", text)
        if keywords and not any(k in plain.lower() for k in keywords):
            continue
        urls = URL_RE.findall(text)
        first_line = plain.strip().split("\n")[0][:200]
        # Heuristic company name: text before first | or first 6 words.
        name = re.split(r"[|–\-—]", first_line)[0].strip()[:80] or "HN posting"
        out.append(Prospect(
            name=name,
            url=urls[0] if urls else "",
            tagline=first_line,
            source_kind="hn_hiring",
            external_id=str(c.get("id", "")),
            job_url=f"https://news.ycombinator.com/item?id={c.get('id')}",
            raw={"comment": plain[:1200]},
        ))
        if len(out) >= limit:
            break
    return out
