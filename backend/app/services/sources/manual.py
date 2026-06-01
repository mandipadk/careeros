"""Manual add via Claude research — turn a name (+optional url) into a prospect."""
from backend.app.services import claude
from backend.app.services.sources.base import Prospect


def research(name, url=""):
    if not claude.available():
        return Prospect(name=name, url=url, tagline="", source_kind="manual")
    out = claude.complete_json(
        f"""Research the startup '{name}'{(' (' + url + ')') if url else ''} for a SWE
internship search. Return JSON:
{{"name": "...", "url": "domain.com (no scheme)", "tagline": "one sentence on what they build",
  "batch": "YC batch if known else empty"}}.
If you don't recognize it, still return best-guess fields with an empty tagline.""",
        max_tokens=300, default={"name": name, "url": url, "tagline": ""},
    )
    return Prospect(
        name=out.get("name", name), url=out.get("url", url) or url,
        tagline=out.get("tagline", ""), batch=out.get("batch", ""),
        source_kind="manual",
    )
