from .. import net
from ..util import NAME_TO_ISO2, year_of
from .base import Candidate, Provider

API = "https://www.omdbapi.com/"


class Omdb(Provider):
    name = "omdb"
    label = "OMDb (IMDb data by IMDb id; fallback for genres/countries)"
    needs_key = True
    env_var = "OMDB_KEY"
    key_url = "https://www.omdbapi.com/apikey.aspx"
    capabilities = frozenset({"search", "find_imdb", "details", "enrich"})

    def _get(self, **params):
        res = net.request_json(API, params={"apikey": self.key, **params})
        if str(res.get("Response")).lower() == "false":
            raise net.NetError("OMDb: " + str(res.get("Error", "no result")))
        return res

    @staticmethod
    def _kind(t):
        return "movie" if t == "movie" else "series" if t == "series" else None

    def search(self, query, kind="auto", year=None):
        if kind == "anime":
            return []
        params = {"s": query}
        if kind in ("movie", "series"):
            params["type"] = kind
        if year:
            params["y"] = year
        try:
            res = self._get(**params)
        except net.NetError as e:
            if "not found" in str(e).lower():
                return []
            raise
        return [Candidate("omdb", r["imdbID"], self._kind(r.get("Type")), r.get("Title", ""),
                          year_of(r.get("Year")), "", {})
                for r in res.get("Search", []) if self._kind(r.get("Type"))]

    def find_by_imdb(self, imdb_id):
        d = self._get(i=imdb_id)
        kind = self._kind(d.get("Type"))
        if not kind:
            return []
        return [Candidate("omdb", imdb_id, kind, d.get("Title", ""), year_of(d.get("Year")), "", {})]

    @staticmethod
    def _split(text):
        return [] if not text or text == "N/A" else [p.strip() for p in text.split(",") if p.strip()]

    def details(self, cand):
        d = self._get(i=cand.id)
        countries = [NAME_TO_ISO2[c.lower()] for c in self._split(d.get("Country")) if c.lower() in NAME_TO_ISO2]
        title = d.get("Title")
        return {"kind": cand.kind, "title_original": title, "title_en": title, "title_fa": None,
                "year": year_of(d.get("Year")), "country": countries, "genres": self._split(d.get("Genre")),
                "ids": {"imdb": d.get("imdbID") or cand.id}, "_genre_source": "omdb"}

    def genres_for(self, imdb_id):
        """IMDb genres of one title (the single source for movie/series genres)."""
        return self._split(self._get(i=imdb_id).get("Genre"))

    def enrich(self, info):
        imdb = info["ids"].get("imdb")
        if not imdb or (info.get("genres") and info.get("country") and info.get("year")):
            return
        from ..model import fill_gaps
        cand = Candidate("omdb", imdb, info["kind"] if info["kind"] != "anime" else "series", "")
        fill_gaps(info, self.details(cand))

    def test(self):
        self._get(i="tt0111161")
        return "OK (API key accepted)"
