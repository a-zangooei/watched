"""build.py: internal ids, QID and shape checks."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import build  # noqa: E402


def entry(**kw):
    x = {"title_original": "A", "title_en": "A", "title_fa": None, "year": 2000, "country": ["US"],
         "genres": ["Drama"], "format": "movie", "status": "completed", "my_rating": None, "watched_at": None,
         "note": "", "progress": None, "ids": {"imdb": "tt0000001", "tmdb": 1, "tvdb": 2, "wikidata": "Q1"}}
    x.update(kw)
    return x


class BuildTests(unittest.TestCase):
    def test_assign_ids_is_stable_and_never_reuses(self):
        items = [entry(id="m0005"), entry(ids={"imdb": "tt0000002"}), entry(ids={"imdb": "tt0000003"})]
        self.assertTrue(build.assign_ids("movies", items))
        self.assertEqual([x["id"] for x in items], ["m0005", "m0006", "m0007"])
        self.assertEqual(list(items[1])[0], "id")
        self.assertFalse(build.assign_ids("movies", items))

    def test_check_rules(self):
        ok = [entry(id="m0001")]
        self.assertEqual(build.check("movies", ok), [])
        self.assertTrue(build.check("movies", [entry(id="s0001")]))  # wrong prefix
        self.assertTrue(build.check("movies", [entry(id="m0001"), entry(id="m0001", ids={"imdb": "tt0000009"})]))
        self.assertTrue(build.check("movies", [entry(id="m0001", ids={"imdb": "tt0000001", "wikidata": "123"})]))
        self.assertTrue(build.check("movies", [entry(id="m0001", seasons=[])]))  # movies have no seasons


if __name__ == "__main__":
    unittest.main()
