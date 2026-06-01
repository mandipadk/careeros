"""Common prospect shape + adapter protocol."""
from dataclasses import dataclass, field


@dataclass
class Prospect:
    name: str
    url: str = ""
    tagline: str = ""
    source_kind: str = ""
    external_id: str = ""
    batch: str = ""
    job_title: str = ""
    job_location: str = ""
    job_url: str = ""
    job_description: str = ""
    raw: dict = field(default_factory=dict)


def fetch_for_source(source):
    """Dispatch a DiscoverySource row to its adapter -> list[Prospect]."""
    kind = source.kind
    cfg = source.config or {}
    if kind == "yc":
        from backend.app.services.sources import yc
        return yc.fetch(cfg)
    if kind == "hn_hiring":
        from backend.app.services.sources import hn_hiring
        return hn_hiring.fetch(cfg)
    if kind in ("lever", "greenhouse", "ashby"):
        from backend.app.services.sources import ats
        return ats.fetch(kind, cfg)
    return []
