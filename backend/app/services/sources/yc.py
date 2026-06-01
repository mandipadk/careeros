"""Y Combinator company directory via the public Algolia index.

config: { "batch": "W26", "tags": ["AI","B2B"], "limit": 40 }
"""
import requests

from backend.app.services.sources.base import Prospect

# Public read-only Algolia credentials used by the YC website.
APP_ID = "45BWZJ1SGC"
API_KEY = "MjBjYjRiMzY0NzdhZWY0NjExY2NhZjYxMGIxYjc2MTAwNWFkNTkwNTc4NjgxYjU0YzFhYTY2ZGQ5OGY5NDMxZnJlc3RyaWN0SW5kaWNlcz0lNUIlMjJZQ0NvbXBhbnlfcHJvZHVjdGlvbiUyMiU1RA=="
INDEX = "YCCompany_production"


def fetch(cfg):
    batch = cfg.get("batch", "")
    tags = cfg.get("tags", [])
    limit = int(cfg.get("limit", 40))
    # Algolia public creds rotate occasionally; allow override via source config.
    app_id = cfg.get("algolia_app_id", APP_ID)
    api_key = cfg.get("algolia_api_key", API_KEY)

    facet_filters = []
    if batch:
        facet_filters.append([f"batch:{batch}"])
    for t in tags:
        facet_filters.append([f"tags:{t}"])

    url = f"https://{app_id.lower()}-dsn.algolia.net/1/indexes/{INDEX}/query"
    headers = {
        "X-Algolia-Application-Id": app_id,
        "X-Algolia-API-Key": api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "query": cfg.get("query", ""),
        "hitsPerPage": limit,
        "page": 0,
    }
    if facet_filters:
        payload["facetFilters"] = facet_filters

    r = requests.post(url, json=payload, headers=headers, timeout=15)
    r.raise_for_status()
    hits = r.json().get("hits", [])

    out = []
    for h in hits:
        out.append(Prospect(
            name=h.get("name", ""),
            url=h.get("website", "") or "",
            tagline=h.get("one_liner", "") or h.get("long_description", "")[:200],
            source_kind="yc",
            external_id=str(h.get("id", h.get("objectID", ""))),
            batch=h.get("batch", batch),
            raw={"team_size": h.get("team_size"), "industries": h.get("industries", []),
                 "tags": h.get("tags", [])},
        ))
    return out
