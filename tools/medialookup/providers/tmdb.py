from .. import net
from ..util import year_of
from .base import Candidate, Provider

API = "https://api.themoviedb.org/3"


class Tmdb(Provider):
    name = "tmdb"
    label = "TMDB (movies, series; IMDb/TVDB ids, genres, countries, Persian titles)"
    needs_key = True
    env_var = "TMDB_KEY"
    key_url = "https://www.themoviedb.org/settings/api"
    capabilities = frozenset({"search", "find_imdb", "details", "enrich"})

    def _get(self, path, **params):
        headers = {}
        key = self.key
        if len(key) > 40 or key.startswith("eyJ"):  # v4 read-access token
            headers["Authorization"] = f"Bearer {key}"
        else:
            params["api_key"] = key
        return net.request_json(API + path, params=params, headers=headers)

    @staticmethod
    def _candidate(r, kind):
        is_movie = kind == "movie"
        title = r.get("title" if is_movie else "name") or ""
        original = r.get("original_title" if is_movie else "original_name") or ""
        year = year_of(r.get("release_date" if is_movie else "first_air_date"))
        extra = original if original and original != title else ""
        return Candidate("tmdb", str(r["id"]), kind, title, year, extra,
                         {"animation": 16 in (r.get("genre_ids") or []),
                          "language": r.get("original_language")})

    def search(self, query, kind="auto", year=None):
        if kind == "anime":
            return []
        lang = "fa-IR" if any("؀" <= c <= "ۿ" for c in query) else "en-US"
        out = []
        if kind in ("auto", "movie"):
            params = {"query": query, "language": lang}
            if year:
                params["year"] = year
            out += [self._candidate(r, "movie") for r in self._get("/search/movie", **params).get("results", [])[:6]]
        if kind in ("auto", "series"):
            params = {"query": query, "language": lang}
            if year:
                params["first_air_date_year"] = year
            out += [self._candidate(r, "series") for r in self._get("/search/tv", **params).get("results", [])[:6]]
        return out

    def find_by_imdb(self, imdb_id):
        res = self._get(f"/find/{imdb_id}", external_source="imdb_id", language="en-US")
        out = [self._candidate(r, "movie") for r in res.get("movie_results", [])]
        out += [self._candidate(r, "series") for r in res.get("tv_results", [])]
        return out

    def details(self, cand):
        media = "movie" if cand.kind == "movie" else "tv"
        d = self._get(f"/{media}/{cand.id}", language="en-US", append_to_response="external_ids,translations")
        ext = d.get("external_ids") or {}
        fa = None
        for t in (d.get("translations") or {}).get("translations", []):
            if t.get("iso_639_1") == "fa":
                data = t.get("data") or {}
                fa = data.get("title") or data.get("name") or None
        if media == "movie":
            original, en = d.get("original_title"), d.get("title")
            year = year_of(d.get("release_date"))
            countries = [c["iso_3166_1"] for c in d.get("production_countries") or []]
        else:
            original, en = d.get("original_name"), d.get("name")
            year = year_of(d.get("first_air_date"))
            countries = list(d.get("origin_country") or [])
        seasons = []
        if media == "tv":
            for s in d.get("seasons") or []:
                if (s.get("season_number") or 0) >= 1:  # season 0 = specials
                    seasons.append({"number": s["season_number"], "format": "tv",
                                    "title_en": s.get("name") or f"Season {s['season_number']}",
                                    "year": year_of(s.get("air_date")), "status": "completed",
                                    "my_rating": None, "watched_at": None, "note": "", "progress": None,
                                    "ids": {"tmdb": s["id"]} if s.get("id") else {}})
        ids = {"imdb": d.get("imdb_id") or ext.get("imdb_id"), "tvdb": ext.get("tvdb_id"), "tmdb": d.get("id")}
        genres = d.get("genres") or []
        return {"kind": cand.kind, "title_original": original, "title_en": en or original,
                "title_fa": fa, "year": year, "country": countries,
                "genres": [g["name"] for g in genres],
                "ids": {k: v for k, v in ids.items() if v},
                "_seasons": seasons, "_genre_source": "tmdb",
                "_animation": any(g.get("id") == 16 for g in genres),
                "_language": d.get("original_language")}

    def enrich(self, info):
        ids = info["ids"]
        if "tmdb" in ids or "imdb" not in ids:
            return
        found = [c for c in self.find_by_imdb(ids["imdb"]) if c.kind == ("movie" if info["kind"] == "movie" else "series")]
        if not found:
            return
        from ..model import fill_gaps
        fill_gaps(info, self.details(found[0]))

    def test(self):
        self._get("/configuration")
        return "OK (API key accepted)"
