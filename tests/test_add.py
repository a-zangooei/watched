"""آزمون add.py با پاسخ‌های ساختگی (بدون شبکه)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import add  # noqa: E402

MOVIE = {"id": 157336, "imdb_id": "tt0816692", "title": "Interstellar", "original_title": "Interstellar",
         "release_date": "2014-11-05", "production_countries": [{"iso_3166_1": "US"}, {"iso_3166_1": "GB"}],
         "genres": [{"id": 12, "name": "Adventure"}, {"id": 18, "name": "Drama"}],
         "original_language": "en", "external_ids": {"imdb_id": "tt0816692", "tvdb_id": None},
         "translations": {"translations": [{"iso_639_1": "fa", "data": {"title": "میان‌ستاره‌ای"}}]}}
DN = {"id": 13916, "name": "Death Note", "original_name": "デスノート", "first_air_date": "2006-10-04",
      "origin_country": ["JP"], "genres": [{"id": 16, "name": "Animation"}], "original_language": "ja",
      "external_ids": {"imdb_id": "tt0877057", "tvdb_id": 79481}, "translations": {"translations": []}}


def media(i, mal, fmt, year, native, en):
    return {"id": i, "idMal": mal, "format": fmt, "episodes": 12, "startDate": {"year": year, "month": 1, "day": 1},
            "countryOfOrigin": "JP", "genres": ["Action", "Drama"],
            "title": {"romaji": en, "english": en, "native": native}}


AL = {1: media(1, 1, "TV", 2013, "進撃", "Titan"), 2: media(2, 2, "OVA", 2013, "進撃OVA", "Titan OVA"),
      3: media(3, 3, "TV", 2017, "進撃2", "Titan 2"), 4: media(4, 4, "MOVIE", 2020, "進撃劇", "Titan Movie")}
EDGES = {1: [("SEQUEL", 3), ("SIDE_STORY", 2)], 2: [("PARENT", 1)], 3: [("PREQUEL", 1), ("SEQUEL", 4)], 4: [("PREQUEL", 3)]}


def fake_http(url, data=None, headers=None):
    u = urlparse(url)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    if "anilist" in u.netloc:
        v = data["variables"]
        if "s" in v:
            return {"data": {"Page": {"media": [AL[1]]}}}
        m = dict(AL[v["id"]])
        m["relations"] = {"edges": [{"relationType": t, "node": {"id": n, "type": "ANIME", "format": AL[n]["format"]}}
                                    for t, n in EDGES[v["id"]]]}
        return {"data": {"Media": m}}
    if "thetvdb" in u.netloc:
        if u.path.endswith("/login"):
            return {"data": {"token": "T"}}
        return {"data": [{"movie": {"id": 4242}}]}
    p = u.path
    if p == "/3/search/multi":
        if q["query"].startswith("Death"):
            return {"results": [{"media_type": "tv", "id": 13916, "name": "Death Note", "first_air_date": "2006-10-04"}]}
        return {"results": [{"media_type": "movie", "id": 157336, "title": "Interstellar", "release_date": "2014-11-05"}]}
    if p == "/3/search/movie":
        return {"results": [{"id": 157336, "title": "Interstellar", "release_date": "2014-11-05"}]}
    if p == "/3/search/tv":
        return {"results": [{"id": 99, "name": "Titan", "first_air_date": "2013-04-07"}]}
    if p == "/3/movie/157336":
        return MOVIE
    if p == "/3/tv/13916":
        return DN
    if p == "/3/tv/99":
        return {"id": 99, "name": "Titan", "original_name": "進撃", "first_air_date": "2013-04-07",
                "origin_country": ["JP"], "genres": [{"id": 16, "name": "Animation"}], "original_language": "ja",
                "external_ids": {"imdb_id": "tt2560140", "tvdb_id": 267440}, "translations": {"translations": []}}
    raise AssertionError(url)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for f in ("build.py", "movies.json", "series.json", "anime.json"):
            shutil.copy(REPO / f, self.tmp / f)
            if f.endswith(".json"):
                (self.tmp / f).write_text("[]\n")
        add.ROOT = self.tmp
        add.http = fake_http
        self.svc = (add.Tmdb("k"), add.Tvdb("v"))

    def load(self, f):
        return json.loads((self.tmp / f).read_text(encoding="utf-8"))

    def run_one(self, title, **opts):
        return add.process(title, opts, {}, self.svc, True, False)

    def test_movie_gets_tvdb_from_lookup(self):
        self.assertTrue(self.run_one("Interstellar", type="auto", rating=9))
        m = self.load("movies.json")[0]
        self.assertEqual(m["ids"], {"imdb": "tt0816692", "tvdb": 4242, "tmdb": 157336})
        self.assertEqual((m["country"], m["title_fa"], m["my_rating"]), (["US", "GB"], "میان‌ستاره‌ای", 9))

    def test_auto_detects_anime_and_picks_main_seasons(self):
        self.run_one("Death Note", type="auto")
        self.assertTrue(self.load("anime.json"))
        self.assertFalse(self.load("series.json"))

    def test_anime_chain_and_selection(self):
        self.run_one("Titan", type="anime", seasons="all")
        a = self.load("anime.json")[0]
        self.assertEqual([s["format"] for s in a["seasons"]], ["tv", "ova", "tv", "movie"])
        self.assertEqual([s["number"] for s in a["seasons"]], [1, None, 2, None])
        self.assertEqual(a["ids"], {"imdb": "tt2560140", "tvdb": 267440, "tmdb": 99})
        self.run_one("Titan", type="anime", seasons="main", rating=8)  # update, no duplicates
        a = self.load("anime.json")
        self.assertEqual((len(a), len(a[0]["seasons"]), a[0]["my_rating"]), (1, 4, 8))

    def test_main_selection_skips_ova(self):
        self.run_one("Titan", type="anime", seasons="main")
        self.assertEqual([s["format"] for s in self.load("anime.json")[0]["seasons"]], ["tv", "tv", "movie"])

    def test_output_passes_build_validation(self):
        self.run_one("Interstellar", type="movie")
        self.run_one("Titan", type="anime", seasons="all")
        r = subprocess.run([sys.executable, str(self.tmp / "build.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_parse_line(self):
        self.assertEqual(add.parse_line("Foo | year=2014 | rating=9 | seasons=1,2"),
                         ("Foo", {"year": 2014, "rating": 9, "seasons": "1,2"}))


if __name__ == "__main__":
    unittest.main()
