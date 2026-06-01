"""ATS public job-board JSON: Greenhouse, Lever, Ashby. No scraping.

config per source:
  greenhouse: { "boards": ["stripe","ramp"] }   (board token = slug)
  lever:      { "boards": ["netflix"] }
  ashby:      { "boards": ["ramp"] }
optional: { "keywords": ["intern","new grad","software"] }
"""
import html
import re

import requests

from backend.app.services.sources.base import Prospect

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str, limit: int = 6000) -> str:
    if not s:
        return ""
    text = _TAG_RE.sub(" ", html.unescape(s))
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()[:limit]

KEYWORD_DEFAULT = [
    "software engineer", "software developer", "software engineering",
    "backend engineer", "frontend engineer", "full stack", "full-stack", "fullstack",
    "platform engineer", "infrastructure engineer", "systems engineer", "data engineer",
    "engineering intern", "software intern", "member of technical staff",
]


def fetch(kind, cfg):
    boards = cfg.get("boards", [])
    keywords = [k.lower() for k in cfg.get("keywords", KEYWORD_DEFAULT)]
    out = []
    for board in boards:
        try:
            if kind == "greenhouse":
                out += _greenhouse(board, keywords)
            elif kind == "lever":
                out += _lever(board, keywords)
            elif kind == "ashby":
                out += _ashby(board, keywords)
        except requests.RequestException:
            continue
    return out


def _match(title, keywords):
    t = (title or "").lower()
    return any(k in t for k in keywords) if keywords else True


def _greenhouse(board, keywords):
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        if not _match(j.get("title"), keywords):
            continue
        out.append(Prospect(
            name=board, url=f"https://{board}.com", tagline=j.get("title", ""),
            source_kind="greenhouse", external_id=str(j.get("id", "")),
            job_title=j.get("title", ""),
            job_location=(j.get("location") or {}).get("name", ""),
            job_url=j.get("absolute_url", ""),
            job_description=_strip_html(j.get("content", "")),
            raw={"company_board": board},
        ))
    return out


def _lever(board, keywords):
    url = f"https://api.lever.co/v0/postings/{board}?mode=json"
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    out = []
    for j in r.json():
        if not _match(j.get("text"), keywords):
            continue
        cats = j.get("categories", {}) or {}
        out.append(Prospect(
            name=board, url=f"https://{board}.com", tagline=j.get("text", ""),
            source_kind="lever", external_id=str(j.get("id", "")),
            job_title=j.get("text", ""), job_location=cats.get("location", ""),
            job_url=j.get("hostedUrl", ""),
            job_description=_strip_html(j.get("descriptionPlain") or j.get("description", "")),
            raw={"company_board": board},
        ))
    return out


def _ashby(board, keywords):
    url = f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=false"
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        if not _match(j.get("title"), keywords):
            continue
        out.append(Prospect(
            name=board, url=f"https://{board}.com", tagline=j.get("title", ""),
            source_kind="ashby", external_id=str(j.get("id", "")),
            job_title=j.get("title", ""), job_location=j.get("location", ""),
            job_url=j.get("jobUrl", ""),
            job_description=_strip_html(j.get("descriptionPlain") or j.get("descriptionHtml", "")),
            raw={"company_board": board},
        ))
    return out
