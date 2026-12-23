"""Wikidata: keyless cross-reference of IDs plus original titles, countries and genres.

Property ids are checked against their live labels before use (see PROPS), so a wrong or
changed id is skipped instead of producing wrong data.
"""
import re

from .. import net
from ..util import year_of
from .base import Candidate, Provider

API = "https://www.wikidata.org/w/api.php"
# name -> (property id, text that must appear in the property's English label, lowercase)
PROPS = {
    "imdb": ("P345", "imdb id"),
    "tmdb_movie": ("P4947", "tmdb movie"),
    "tmdb_tv": ("P4983", "tmdb tv"),
    "tvdb_series": ("P4835", "thetvdb series"),
    "tvdb_movie": ("P12196", "thetvdb movie"),
    "mal": ("P4086", "myanimelist anime"),
    "anilist": ("P8729", "anilist anime"),
    "title": ("P1476", "title"),
    "country": ("P495", "country of origin"),
    "date": ("P577", "publication date"),
    "genre": ("P136", "genre"),
    "language": ("P364", "original language"),
    "iso2": ("P297", "3166-1 alpha-2"),
    "iso639": ("P218", "639-1"),
}


def values(entity, pid):
    out = []
    for c in (entity.get("claims") or {}).get(pid, []):
        snak = c.get("mainsnak") or {}
        if snak.get("snaktype") == "value" and c.get("rank") != "deprecated":
            out.append(snak["datavalue"]["value"])
    return out


class Wikidata(Provider):
    name = "wikidata"
    label = "Wikidata (no key; cross-site ids, original titles, countries, genres)"
    key_url = ""
    capabilities = frozenset({"search", "find_imdb", "details", "enrich"})

    def __init__(self, cfg):
        super().__init__(cfg)
        self._ok = None

    def _api(self, **params):
        return net.request_json(API, params={"format": "json", **params})

    def props(self):
        """Verified property ids: name -> pid. Unverified ones are left out."""
        if self._ok is None:
            ids = "|".join(pid for pid, _ in PROPS.values())
            ents = self._api(action="wbgetentities", ids=ids, props="labels", languages="en").get("entities", {})
            self._ok = {}
            for name, (pid, expect) in PROPS.items():
                label = ((ents.get(pid) or {}).get("labels") or {}).get("en", {}).get("value", "").lower()
                if expect in label:
                    self._ok[name] = pid
        return self._ok

    def _entities(self, qids, props="claims|labels|descriptions", langs="en|fa"):
        qids = list(qids)
        out = {}
        for i in range(0, len(qids), 50):
            res = self._api(action="wbgetentities", ids="|".join(qids[i:i + 50]), props=props, languages=langs)
            out.update(res.get("entities", {}))
        return out

    def _kind(self, entity):
        p = self.props()
        has = lambda *names: any(n in p and values(entity, p[n]) for n in names)  # noqa: E731
        if has("tmdb_tv", "tvdb_series"):
            return "series"
        if has("tmdb_movie", "tvdb_movie"):
            return "movie"
        return None

    def _year(self, entity):
        p = self.props()
        years = [year_of(v.get("time", "").lstrip("+")) for v in values(entity, p["date"])] if "date" in p else []
        years = [y for y in years if y]
        return min(years) if years else None

    def _candidates(self, qids):
        out = []
        for qid, ent in self._entities(qids).items():
            kind = self._kind(ent)
            if not kind:
                continue
            labels = ent.get("labels") or {}
            title = (labels.get("en") or {}).get("value") or (labels.get("fa") or {}).get("value") or qid
            desc = ((ent.get("descriptions") or {}).get("en") or {}).get("value", "")
            out.append(Candidate("wikidata", qid, kind, title, self._year(ent), desc, {}))
        return out

    def search(self, query, kind="auto", year=None):
        if kind == "anime":
            return []
        lang = "fa" if any("؀" <= c <= "ۿ" for c in query) else "en"
        res = self._api(action="wbsearchentities", search=query, language=lang, uselang=lang,
                        type="item", limit=8)
        cands = self._candidates([r["id"] for r in res.get("search", [])])
        if kind in ("movie", "series"):
            cands = [c for c in cands if c.kind == kind]
        return cands

    def _qids_by_imdb(self, imdb_id):
        pid = self.props().get("imdb")
        if not pid:
            return []
        res = self._api(action="query", list="search", srsearch=f"haswbstatement:{pid}={imdb_id}", srlimit=3)
        return [r["title"] for r in res.get("query", {}).get("search", []) if re.fullmatch(r"Q\d+", r["title"])]

    def find_by_imdb(self, imdb_id):
        return self._candidates(self._qids_by_imdb(imdb_id))

    def details(self, cand):
        p = self.props()
        ent = self._entities([cand.id])[cand.id]
        kind = self._kind(ent) or cand.kind
        ids = {"wikidata": cand.id}
        pairs = [("imdb", "imdb"), ("tmdb", "tmdb_tv" if kind == "series" else "tmdb_movie"),
                 ("tvdb", "tvdb_series" if kind == "series" else "tvdb_movie")]
        for out_key, name in pairs:
            vals = values(ent, p[name]) if name in p else []
            if vals:
                ids[out_key] = int(vals[0]) if out_key != "imdb" and str(vals[0]).isdigit() else vals[0]
        extra = {k: values(ent, p[k])[0] for k in ("mal", "anilist") if k in p and values(ent, p[k])}

        related = []
        for name in ("country", "genre", "language"):
            related += [v["id"] for v in (values(ent, p[name]) if name in p else []) if isinstance(v, dict)]
        rel = self._entities(related, props="claims|labels", langs="en") if related else {}

        def codes(name, code_name):
            res = []
            for v in (values(ent, p[name]) if name in p else []):
                code = values(rel.get(v.get("id"), {}), p[code_name]) if code_name in p and isinstance(v, dict) else []
                if code:
                    res.append(code[0])
            return res

        labels = ent.get("labels") or {}
        titles = values(ent, p["title"]) if "title" in p else []
        original = titles[0]["text"] if titles and isinstance(titles[0], dict) else None
        en = (labels.get("en") or {}).get("value") or original
        genres = [((rel.get(v["id"]) or {}).get("labels", {}).get("en") or {}).get("value")
                  for v in (values(ent, p["genre"]) if "genre" in p else []) if isinstance(v, dict)]
        langs = codes("language", "iso639")
        return {"kind": kind, "title_original": original or en, "title_en": en,
                "title_fa": (labels.get("fa") or {}).get("value"), "year": self._year(ent),
                "country": codes("country", "iso2"), "genres": [g for g in genres if g],
                "ids": ids, "_extra_ids": extra, "_animation": bool(extra),
                "_language": langs[0] if langs else None}

    def enrich(self, info):
        ids = info["ids"]
        if "imdb" not in ids or all(k in ids for k in ("tmdb", "tvdb", "wikidata")):
            return
        kind = "movie" if info["kind"] == "movie" else "series"
        found = [c for c in self.find_by_imdb(ids["imdb"]) if c.kind == kind]
        if not found:
            return
        from ..model import fill_gaps
        other = self.details(found[0])
        fill_gaps(info, {k: v for k, v in other.items() if k != "title_fa"} | {"ids": {
            k: v for k, v in other["ids"].items() if k in ("tmdb", "tvdb", "wikidata")}})
        if not info.get("title_fa") and other.get("title_fa"):
            info["title_fa"] = other["title_fa"]

    def test(self):
        self._api(action="wbsearchentities", search="test", language="en", type="item", limit=1)
        bad = [n for n in PROPS if n not in self.props()]
        return "OK (no key needed)" + (f"; unverified properties skipped: {', '.join(bad)}" if bad else "")
