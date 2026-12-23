"""Uniform entry shape, TMDB seasons for plain series, single-source genres."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_medialookup as base  # noqa: E402
from medialookup import net  # noqa: E402
from medialookup.resolve import Context, gather_candidates, make_entry  # noqa: E402

SHOW = {"id": 246, "name": "Avatar: The Last Airbender", "original_name": "Avatar: The Last Airbender",
        "first_air_date": "2005-02-21", "origin_country": ["US"], "original_language": "en",
        "genres": [{"id": 10759, "name": "Action & Adventure"}, {"id": 16, "name": "Animation"}],
        "external_ids": {"imdb_id": "tt0417299", "tvdb_id": 74852}, "translations": {"translations": []},
        "seasons": [{"id": 1, "season_number": 0, "name": "Specials", "air_date": None},
                    {"id": 2, "season_number": 1, "name": "Book One: Water", "air_date": "2005-02-21"},
                    {"id": 3, "season_number": 2, "name": "Book Two: Earth", "air_date": "2006-03-17"}]}
orig = base.fake


def fake(url, params=None, **kw):
    if "api.themoviedb.org" in url and url.endswith("/3/tv/246"):
        return SHOW
    if "api.themoviedb.org" in url and "/find/tt0417299" in url:
        return {"movie_results": [], "tv_results": [{"id": 246, "name": "Avatar", "first_air_date": "2005-02-21",
                                                     "genre_ids": [16]}]}
    if "omdbapi" in url:
        return {"Response": "True", "Title": "Avatar", "Year": "2005", "Genre": "Animation, Action, Adventure",
                "Country": "United States", "Type": "series", "imdbID": "tt0417299"}
    return orig(url, params=params, **kw)


class SchemaTests(base.Base):
    def setUp(self):
        super().setUp()
        net.request_json = fake

    def make(self, genres=None):
        ctx = Context(self.cfg, self.reg, self.ui(auto=True), genres=genres)
        cands = gather_candidates(ctx, "tt0417299")
        return make_entry(ctx, cands[0])

    def test_series_has_seasons_and_uniform_keys(self):
        self.cfg.set_key("omdb", "o" * 8)
        entry, missing = self.make()
        self.assertEqual(entry["format"], "series")
        self.assertIsNone(entry["progress"])
        self.assertEqual([(s["number"], s["title_en"], s["year"], s["ids"]) for s in entry["seasons"]],
                         [(1, "Book One: Water", 2005, {"tmdb": 2}), (2, "Book Two: Earth", 2006, {"tmdb": 3})])
        self.assertTrue(all(s["progress"] is None and s["status"] == "completed" for s in entry["seasons"]))

    def test_genres_come_only_from_imdb_by_default(self):
        self.cfg.set_key("omdb", "o" * 8)
        entry, _ = self.make()
        self.assertEqual(entry["genres"], ["Animation", "Action", "Adventure"])  # not TMDB's "Action & Adventure"

    def test_genres_never_mixed_when_source_unavailable(self):
        entry, missing = self.make()  # no OMDb key
        self.assertEqual(entry["genres"], [])
        self.assertIn("genres", missing)

    def test_tmdb_source_and_any(self):
        self.assertEqual(self.make("tmdb")[0]["genres"], ["Action & Adventure", "Animation"])
        self.assertEqual(self.make("any")[0]["genres"], ["Action & Adventure", "Animation"])

    def test_movie_has_format_and_no_seasons(self):
        ctx = Context(self.cfg, self.reg, self.ui(auto=True), genres="tmdb")
        entry, _ = make_entry(ctx, gather_candidates(ctx, "tt0816692")[0])
        self.assertEqual((entry["format"], entry["progress"]), ("movie", None))
        self.assertNotIn("seasons", entry)


if __name__ == "__main__":
    unittest.main()
