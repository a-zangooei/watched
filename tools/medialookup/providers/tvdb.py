from .. import net
from ..util import ISO3_TO_ISO2, year_of
from .base import Candidate, Provider

API = "https://api4.thetvdb.com/v4"


class Tvdb(Provider):
    name = "tvdb"
    label = "TheTVDB (movies, series; TVDB ids, looks up by IMDb id)"
    needs_key = True
    env_var = "TVDB_KEY"
    options = ("pin",)
    key_url = "https://thetvdb.com/api-information"
    capabilities = frozenset({"search", "details", "enrich"})

    def __init__(self, cfg):
        super().__init__(cfg)
        self._token = None

    def _login(self):
        body = {"apikey": self.key}
        pin = self.cfg.option(self.name, "pin")
        if pin:
            body["pin"] = pin
        self._token = net.request_json(API + "/login", data=body)["data"]["token"]

    def _get(self, path, **params):
        if not self._token:
            self._login()
        return net.request_json(API + path, params=params or None,
                                headers={"Authorization": f"Bearer {self._token}"})

    def search(self, query, kind="auto", year=None):
        if kind == "anime":
            return []
        params = {"query": query}
        if kind in ("movie", "series"):
            params["type"] = kind
        if year:
            params["year"] = year
        out = []
        for r in self._get("/search", **params).get("data", [])[:8]:
            if r.get("type") not in ("movie", "series") or not r.get("tvdb_id"):
                continue
            out.append(Candidate("tvdb", str(r["tvdb_id"]), r["type"], r.get("name") or "",
                                 year_of(r.get("year")), "", {}))
        return out

    def details(self, cand):
        path = f"/movies/{cand.id}/extended" if cand.kind == "movie" else f"/series/{cand.id}/extended"
        d = self._get(path, short="true").get("data") or {}
        ids = {"tvdb": int(cand.id)}
        for r in d.get("remoteIds") or []:
            src = (r.get("sourceName") or "").lower()
            if src == "imdb":
                ids["imdb"] = r.get("id")
            elif src.startswith("themoviedb"):
                if str(r.get("id", "")).isdigit():
                    ids["tmdb"] = int(r["id"])
        country = ISO3_TO_ISO2.get((d.get("originalCountry") or "").lower())
        return {"kind": cand.kind, "title_original": d.get("name"), "title_en": d.get("name"),
                "title_fa": None, "year": year_of(d.get("year") or d.get("first_air_time") or d.get("releaseDate")),
                "country": [country] if country else [],
                "genres": [g["name"] for g in d.get("genres") or []], "ids": ids}

    def enrich(self, info):
        ids = info["ids"]
        if "tvdb" in ids or "imdb" not in ids:
            return
        kind = "movie" if info["kind"] == "movie" else "series"
        for item in self._get(f"/search/remoteid/{ids['imdb']}").get("data") or []:
            if kind in item and item[kind].get("id"):
                ids["tvdb"] = int(item[kind]["id"])
                return

    def test(self):
        self._login()
        return "OK (logged in)"
