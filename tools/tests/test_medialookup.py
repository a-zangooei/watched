"""Offline tests: network calls are replaced by canned responses."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from medialookup import cli, net, output, providers as prov  # noqa: E402
from medialookup.config import Config  # noqa: E402
from medialookup.menus import providers_menu  # noqa: E402
from medialookup.resolve import Context, gather_candidates, make_entry, parse_query  # noqa: E402
from medialookup.ui import UI  # noqa: E402
from medialookup.providers.anilist import Anilist  # noqa: E402

Anilist.throttle = 0  # no pacing in offline tests

MOVIE = {"id": 157336, "imdb_id": "tt0816692", "title": "Interstellar", "original_title": "Interstellar",
         "release_date": "2014-11-05", "production_countries": [{"iso_3166_1": "US"}, {"iso_3166_1": "GB"}],
         "genres": [{"id": 12, "name": "Adventure"}, {"id": 18, "name": "Drama"}], "original_language": "en",
         "external_ids": {"imdb_id": "tt0816692", "tvdb_id": None},
         "translations": {"translations": [{"iso_639_1": "fa", "data": {"title": "میان‌ستاره‌ای"}}]}}
TITAN_TV = {"id": 1429, "name": "Attack on Titan", "original_name": "進撃の巨人", "first_air_date": "2013-04-07",
            "origin_country": ["JP"], "genres": [{"id": 16, "name": "Animation"}], "original_language": "ja",
            "external_ids": {"imdb_id": "tt2560140", "tvdb_id": 267440}, "translations": {"translations": []}}


def media(i, mal, fmt, year, native, en):
    return {"id": i, "idMal": mal, "format": fmt, "episodes": 12, "startDate": {"year": year, "month": 1, "day": 1},
            "countryOfOrigin": "JP", "genres": ["Action", "Drama"],
            "title": {"romaji": en, "english": en, "native": native}}


AL = {1: media(1, 11, "TV", 2013, "進撃の巨人", "Attack on Titan"), 2: media(2, 12, "OVA", 2013, "OVA", "Titan OVA"),
      3: media(3, 13, "TV", 2017, "進撃の巨人2", "Attack on Titan 2"), 4: media(4, 14, "MOVIE", 2020, "劇場版", "Titan Movie")}
EDGES = {1: [("SEQUEL", 3), ("SIDE_STORY", 2)], 2: [("PARENT", 1)], 3: [("PREQUEL", 1), ("SEQUEL", 4)], 4: [("PREQUEL", 3)]}
CALLS = []


def fake(url, params=None, data=None, headers=None, **kw):
    u = urlparse(url)
    q = dict(params or {})
    q.update({k: v[0] for k, v in parse_qs(u.query).items()})
    CALLS.append((u.netloc, u.path, q))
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
        if "/search/remoteid/" in u.path:
            return {"data": [{"movie": {"id": 4242}}]}
        raise AssertionError(url)
    if "omdbapi" in u.netloc:
        return {"Response": "True", "Title": "Interstellar", "Year": "2014", "Genre": "Adventure, Drama, Sci-Fi",
                "Country": "United States, United Kingdom", "Type": "movie", "imdbID": "tt0816692"}
    p = u.path
    if p == "/3/search/movie":
        return {"results": [{"id": 157336, "title": "Interstellar", "original_title": "Interstellar",
                             "release_date": "2014-11-05", "genre_ids": [12]}]}
    if p == "/3/search/tv":
        return {"results": [{"id": 1429, "name": "Attack on Titan", "original_name": "進撃の巨人",
                             "first_air_date": "2013-04-07", "genre_ids": [16]}]}
    if p.startswith("/3/find/"):
        return {"movie_results": [{"id": 157336, "title": "Interstellar", "release_date": "2014-11-05"}],
                "tv_results": [], "tv_episode_results": []}
    if p == "/3/movie/157336":
        return MOVIE
    if p == "/3/tv/1429":
        return TITAN_TV
    if p == "/3/configuration":
        return {}
    raise AssertionError(url)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = Config(self.tmp / "cfg" / "config.json", env={})
        self.cfg.set_key("tmdb", "k" * 32)
        self.cfg.set_enabled("wikidata", False)  # covered by test_wikidata.py
        self.reg = prov.build(self.cfg)
        self._orig = net.request_json
        net.request_json = fake
        CALLS.clear()

    def tearDown(self):
        net.request_json = self._orig

    def ui(self, answers=(), **kw):
        answers = list(answers)
        out = []
        ui = UI(input_fn=lambda prompt="": answers.pop(0), print_fn=out.append, secret_fn=lambda p: answers.pop(0), **kw)
        ui.out = out
        return ui


class ConfigTests(Base):
    def test_key_file_is_private_and_env_overrides(self):
        self.cfg.save()
        mode = stat.S_IMODE(os.stat(self.cfg.path).st_mode)
        self.assertEqual(mode, 0o600)
        env_cfg = Config(self.cfg.path, env={"TMDB_KEY": "fromenv"})
        self.assertEqual(env_cfg.key("tmdb", "TMDB_KEY"), ("fromenv", "env"))
        self.assertEqual(self.cfg.key("tmdb", "TMDB_KEY"), ("k" * 32, "file"))

    def test_priority_and_enable(self):
        order = self.cfg.priority
        order.remove("omdb")
        order.insert(0, "omdb")
        self.cfg.set_priority(order)
        self.cfg.set_enabled("anilist", False)
        self.cfg.save()
        again = Config(self.cfg.path, env={})
        self.assertEqual(again.priority[0], "omdb")
        self.assertFalse(again.is_enabled("anilist"))
        self.assertFalse(prov.build(again)["anilist"].ready())

    def test_provider_menu_sets_key_hidden_and_masks(self):
        # 1 = set key, then provider #2 among key-based ones (tvdb), key, empty pin; then 0 = back
        ui = self.ui(["1", "2", "SECRETKEY12345", "", "0"], auto=False)
        providers_menu(ui, self.cfg, self.reg)
        self.assertEqual(self.cfg.key("tvdb", "TVDB_KEY")[0], "SECRETKEY12345")
        self.assertNotIn("SECRETKEY12345", "\n".join(ui.out))
        self.assertIn("SE******45", "\n".join(ui.out))

    def test_menu_test_connection(self):
        ui = self.ui(["5", "0"])
        providers_menu(ui, self.cfg, self.reg)
        text = "\n".join(ui.out)
        self.assertIn("tmdb: OK", text)
        self.assertIn("tvdb: skipped (no key)", text)


class LookupTests(Base):
    def test_parse_query(self):
        self.assertEqual(parse_query("https://www.imdb.com/title/tt0816692/?ref_=x"), ("imdb", "tt0816692"))
        self.assertEqual(parse_query("Interstellar"), ("title", "Interstellar"))

    def test_movie_by_title_with_optional_providers(self):
        self.cfg.set_key("tvdb", "v" * 10)
        self.cfg.set_key("omdb", "o" * 8)
        ctx = Context(self.cfg, self.reg, self.ui(auto=True))
        cands = gather_candidates(ctx, "Interstellar", "movie", 2014)
        entry, missing = make_entry(ctx, cands[0], {"my_rating": 9})
        self.assertEqual(entry["ids"], {"imdb": "tt0816692", "tvdb": 4242, "tmdb": 157336})
        self.assertEqual((entry["country"], entry["title_fa"], entry["my_rating"]), (["US", "GB"], "میان‌ستاره‌ای", 9))
        self.assertEqual(missing, ["wikidata"])  # Wikidata is disabled in these tests
        self.assertNotIn("omdbapi.com", [c[0] for c in CALLS])  # nothing to fill, so OMDb is not called

    def test_imdb_lookup_uses_find(self):
        ctx = Context(self.cfg, self.reg, self.ui(auto=True))
        cands = gather_candidates(ctx, "tt0816692")
        self.assertEqual([(c.provider, c.id, c.kind) for c in cands], [("tmdb", "157336", "movie")])

    def test_batch_by_imdb_ids(self):
        from medialookup.menus import batch_lookup
        ctx = Context(self.cfg, self.reg, self.ui())
        results, failed = batch_lookup(ctx.ui, ctx, "tt0816692, tt0816692\ntt9999999")
        self.assertEqual(len(results) + len(failed), 2)  # duplicate id collapsed
        self.assertEqual(results[0][1]["ids"]["tmdb"], 157336)
        self.assertFalse(ctx.ui.auto)  # restored

    def test_multi_select_adds_several_without_personal_questions(self):
        from medialookup.menus import lookup
        ctx = Context(self.cfg, self.reg, self.ui(["1,2", "n"]))
        found = lookup(ctx.ui, ctx, "Interstellar")
        self.assertEqual([(k, e["title_en"]) for k, e in found],
                         [("movie", "Interstellar"), ("series", "Attack on Titan")])

    def test_cli_pick_several(self):
        os.environ["MEDIALOOKUP_CONFIG"] = str(self.cfg.path)
        self.cfg.save()
        out_file = self.tmp / "multi.json"
        try:
            cli.main(["Interstellar", "--out", str(out_file), "--pick", "1,2"], ui=self.ui(auto=True, pick=[1, 2]))
        finally:
            del os.environ["MEDIALOOKUP_CONFIG"]
        saved = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual((len(saved.get("movies", [])), len(saved.get("series", [])) + len(saved.get("anime", []))), (1, 1))

    def test_disabled_provider_is_not_called(self):
        self.cfg.set_enabled("tmdb", False)
        ctx = Context(self.cfg, self.reg, self.ui(auto=True))
        self.assertEqual(gather_candidates(ctx, "tt0816692"), [])
        self.assertFalse(CALLS)

    def test_omdb_fallback_when_tmdb_off(self):
        self.cfg.set_enabled("tmdb", False)
        self.cfg.set_key("omdb", "o" * 8)
        reg = prov.build(self.cfg)
        ctx = Context(self.cfg, reg, self.ui(auto=True))
        cands = gather_candidates(ctx, "tt0816692")
        entry, missing = make_entry(ctx, cands[0])
        self.assertEqual(entry["country"], ["US", "GB"])
        self.assertEqual(entry["genres"], ["Adventure", "Drama", "Sci-Fi"])
        self.assertEqual(missing, ["tvdb", "tmdb", "wikidata"])

    def test_anime_from_tmdb_builds_seasons(self):
        ctx = Context(self.cfg, self.reg, self.ui(auto=True), seasons="all")
        cand = [c for c in gather_candidates(ctx, "Attack on Titan", "series") if c.provider == "tmdb"][0]
        entry, _ = make_entry(ctx, cand)
        self.assertEqual(entry["format"], "series")
        self.assertEqual(entry["ids"], {"imdb": "tt2560140", "tvdb": 267440, "tmdb": 1429})
        self.assertEqual([(s["format"], s["number"]) for s in entry["seasons"]],
                         [("tv", 1), ("ova", None), ("tv", 2), ("movie", None)])
        self.assertEqual(entry["seasons"][0]["ids"], {"anilist": 1, "mal": 11})

    def test_anime_from_anilist_gets_series_ids_from_tmdb(self):
        ctx = Context(self.cfg, self.reg, self.ui(auto=True), seasons="main")
        cand = gather_candidates(ctx, "Attack on Titan", "anime")[0]
        self.assertEqual(cand.provider, "anilist")
        entry, _ = make_entry(ctx, cand)
        self.assertEqual(entry["title_original"], "進撃の巨人")
        self.assertEqual(entry["ids"]["tmdb"], 1429)
        self.assertEqual([s["format"] for s in entry["seasons"]], ["tv", "tv", "movie"])

    def test_season_selection_by_numbers_in_menu(self):
        ctx = Context(self.cfg, self.reg, self.ui(["1,3"], pick=None))
        ctx.ui.auto = False
        cand = gather_candidates(ctx, "Attack on Titan", "anime")[0]
        # TMDB chooser for series ids is skipped by answering "1"; season question answered "1,3"
        ctx.ui._input = lambda prompt="": "1" if "Number" in prompt else "1,3"
        entry, _ = make_entry(ctx, cand)
        self.assertEqual([s["ids"]["anilist"] for s in entry["seasons"]], [1, 3])

    def test_failing_provider_does_not_stop_lookup(self):
        def broken(url, **kw):
            if "anilist" in url:
                raise net.NetError("boom")
            return fake(url, **kw)
        net.request_json = broken
        ctx = Context(self.cfg, self.reg, self.ui(auto=True))
        cands = gather_candidates(ctx, "Interstellar")
        self.assertTrue(any(c.provider == "tmdb" for c in cands))
        self.assertTrue(any("anilist: boom" in line for line in ctx.ui.out))


class OutputAndCliTests(Base):
    def test_output_groups_by_target_file(self):
        data = json.loads(output.render([("movie", {"title_en": "A"}), ("anime", {"title_en": "B"}),
                                         ("movie", {"title_en": "C"})]))
        self.assertEqual({k: [e["title_en"] for e in v] for k, v in data.items()}, {"movies": ["A", "C"], "anime": ["B"]})

    def test_cli_one_shot_prints_json_and_saves(self):
        os.environ["MEDIALOOKUP_CONFIG"] = str(self.cfg.path)
        self.cfg.save()
        out_file = self.tmp / "out.json"
        ui = self.ui(auto=True, pick=1)
        try:
            code = cli.main(["tt0816692", "--out", str(out_file), "--pick", "1"], ui=ui)
        finally:
            del os.environ["MEDIALOOKUP_CONFIG"]
        self.assertEqual(code, 0)
        saved = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["movies"][0]["ids"]["tmdb"], 157336)

    def test_no_secret_in_network_errors(self):
        class FakeResp(Exception):
            pass
        import urllib.error
        import urllib.request
        def boom(*a, **k):
            raise urllib.error.HTTPError("https://x/?api_key=SECRET", 401, "no", {}, None)
        net.request_json = self._orig
        orig = urllib.request.urlopen
        urllib.request.urlopen = boom
        try:
            with self.assertRaises(net.NetError) as cm:
                net.request_json("https://api.themoviedb.org/3/x", params={"api_key": "SECRET"})
        finally:
            urllib.request.urlopen = orig
        self.assertNotIn("SECRET", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
