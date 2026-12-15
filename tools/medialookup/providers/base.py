from __future__ import annotations

from dataclasses import dataclass, field



@dataclass
class Candidate:
    provider: str
    id: str
    kind: str  # movie | series | anime
    title: str
    year: int | None = None
    extra: str = ""
    raw: dict = field(default_factory=dict)

    def label(self):
        year = f" ({self.year})" if self.year else ""
        extra = f" - {self.extra}" if self.extra else ""
        return f"[{self.provider}] {self.title}{year} <{self.kind}>{extra}"


class Provider:
    """Base class. A provider implements only the capabilities it has.

    capabilities: any of "search", "find_imdb", "details", "enrich".
    Info dicts use the keys: kind, title_original, title_en, title_fa, year, country,
    genres, ids. Keys starting with "_" are internal and never reach the output.
    """

    name = ""
    label = ""
    needs_key = False
    env_var = None
    options = ()  # optional extra settings, e.g. ("pin",)
    key_url = ""
    capabilities = frozenset()

    def __init__(self, cfg):
        self.cfg = cfg

    @property
    def key(self):
        return self.cfg.key(self.name, self.env_var)[0]

    def enabled(self):
        return self.cfg.is_enabled(self.name)

    def ready(self):
        return self.enabled() and (not self.needs_key or bool(self.key))

    def status(self):
        if not self.enabled():
            return "disabled"
        if self.needs_key and not self.key:
            return "no key"
        return "ready"

    def search(self, query, kind="auto", year=None):
        return []

    def find_by_imdb(self, imdb_id):
        return []

    def details(self, cand):
        raise NotImplementedError

    def enrich(self, info):
        """Fill gaps in info in place. Must never overwrite existing values."""

    def test(self):
        """Make one cheap request; return a short message or raise."""
        raise NotImplementedError
