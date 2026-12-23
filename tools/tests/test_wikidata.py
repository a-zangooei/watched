"""Offline tests for the Wikidata provider (canned API responses)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from medialookup import net  # noqa: E402
from medialookup.config import Config  # noqa: E402
from medialookup.providers import wikidata as wd  # noqa: E402


def claim(value):
    return {"mainsnak": {"snaktype": "value", "datavalue": {"value": value}}, "rank": "normal"}


def ent(**claims):
    return {"claims": {k: [claim(v) for v in vs] for k, vs in claims.items()}}


LABELS = {"P345": "IMDb ID", "P4947": "TMDB movie ID", "P4983": "TMDB TV series ID", "P4835": "TheTVDB series ID",
          "P12196": "TheTVDB movie ID", "P4086": "MyAnimeList anime ID", "P8729": "AniList anime ID",
          "P1476": "title", "P495": "country of origin", "P577": "publication date", "P136": "genre",
          "P364": "original language", "P297": "ISO 3166-1 alpha-2 code", "P218": "ISO 639-1 code"}
SHOW = {"labels": {"en": {"value": "Interstellar"}, "fa": {"value": "میان‌ستاره‌ای"}},
        "descriptions": {"en": {"value": "2014 film"}},
        **ent(P345=["tt0816692"], P4947=["157336"], P1476=[{"text": "Interstellar", "language": "en"}],
              P495=[{"id": "Q30"}], P136=[{"id": "Q471839"}], P364=[{"id": "Q1860"}],
              P577=[{"time": "+2014-11-05T00:00:00Z"}])}
ENTS = {"Q13417189": SHOW,
        "Q30": {"labels": {"en": {"value": "United States"}}, **ent(P297=["US"])},
        "Q471839": {"labels": {"en": {"value": "science fiction film"}}},
        "Q1860": {"labels": {"en": {"value": "English"}}, **ent(P218=["en"])}}


def fake(url, params=None, **kw):
    assert "wikidata.org" in url
    a = params["action"]
    if a == "wbgetentities":
        ids = params["ids"].split("|")
        if ids[0].startswith("P"):
            return {"entities": {i: {"labels": {"en": {"value": LABELS[i]}}} for i in ids if i in LABELS}}
        return {"entities": {i: ENTS[i] for i in ids}}
    if a == "wbsearchentities":
        return {"search": [{"id": "Q13417189"}]}
    if a == "query":
        assert params["srsearch"] == "haswbstatement:P345=tt0816692"
        return {"query": {"search": [{"title": "Q13417189"}]}}
    raise AssertionError(params)


class WikidataTests(unittest.TestCase):
    def setUp(self):
        self.orig = net.request_json
        net.request_json = fake
        self.p = wd.Wikidata(Config(Path(tempfile.mkdtemp()) / "c.json"))

    def tearDown(self):
        net.request_json = self.orig

    def test_search_and_details(self):
        c = self.p.search("Interstellar")
        self.assertEqual((c[0].kind, c[0].year), ("movie", 2014))
        d = self.p.details(c[0])
        self.assertEqual(d["ids"], {"wikidata": "Q13417189", "imdb": "tt0816692", "tmdb": 157336})
        self.assertEqual((d["country"], d["genres"], d["title_fa"]), (["US"], ["science fiction film"], "میان‌ستاره‌ای"))

    def test_find_by_imdb_and_enrich_never_overwrites(self):
        self.assertEqual(self.p.find_by_imdb("tt0816692")[0].id, "Q13417189")
        info = {"kind": "movie", "ids": {"imdb": "tt0816692", "tmdb": 1}, "title_fa": None}
        self.p.enrich(info)
        self.assertEqual(info["ids"]["tmdb"], 1)
        self.assertEqual(info["ids"]["wikidata"], "Q13417189")
        self.assertEqual(info["title_fa"], "میان‌ستاره‌ای")

    def test_unverified_property_is_skipped(self):
        LABELS["P4947"] = "something else"
        try:
            self.assertNotIn("tmdb_movie", self.p.props())
            self.assertEqual(self.p.search("Interstellar"), [])  # no movie-id property -> not recognised
        finally:
            LABELS["P4947"] = "TMDB movie ID"


if __name__ == "__main__":
    unittest.main()
