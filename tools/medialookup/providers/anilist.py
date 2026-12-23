import time

from .. import net
from ..util import year_of  # noqa: F401
from .base import Candidate, Provider

API = "https://graphql.anilist.co"
FORMAT_MAP = {"TV": "tv", "TV_SHORT": "tv", "MOVIE": "movie", "OVA": "ova", "ONA": "ona", "SPECIAL": "special"}
FIELDS = ("id idMal format episodes startDate{year month day} countryOfOrigin genres "
          "title{romaji english native}")
Q_SEARCH = "query($s:String){Page(perPage:8){media(search:$s,type:ANIME,sort:SEARCH_MATCH){%s}}}" % FIELDS
Q_NODE = ("query($id:Int){Media(id:$id,type:ANIME){%s relations{edges{relationType "
          "node{id type format}}}}}") % FIELDS


def title_of(media, which):
    t = media["title"]
    if which == "original":
        return t.get("native") or t.get("romaji")
    return t.get("english") or t.get("romaji")


def sort_key(media):
    d = media.get("startDate") or {}
    return (d.get("year") or 9999, d.get("month") or 0, d.get("day") or 0, media["id"])


class Anilist(Provider):
    name = "anilist"
    label = "AniList (anime and donghua; MAL/AniList ids, seasons, genres) - no key needed"
    capabilities = frozenset({"search", "details"})
    throttle = 2.1  # seconds between requests; AniList currently allows about 30/min

    def __init__(self, cfg):
        super().__init__(cfg)
        self._last = 0.0

    def _query(self, query, variables):
        wait = self._last + self.throttle - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        res = net.request_json(API, data={"query": query, "variables": variables})
        if res.get("errors"):
            raise net.NetError("AniList: " + str(res["errors"][0].get("message", "error")))
        return res["data"]

    def search(self, query, kind="auto", year=None):
        if kind in ("movie", "series"):
            return []
        media = self._query(Q_SEARCH, {"s": query})["Page"]["media"]
        out = []
        for m in media:
            if m["format"] not in FORMAT_MAP:
                continue
            y = (m.get("startDate") or {}).get("year")
            native = title_of(m, "original")
            extra = f"{FORMAT_MAP[m['format']]}" + (f", {native}" if native != title_of(m, "en") else "")
            out.append(Candidate("anilist", str(m["id"]), "anime", title_of(m, "en"), y, extra, {"media": m}))
        if year:
            out.sort(key=lambda c: c.year != year)
        return out

    def _chain(self, start_id):
        """PREQUEL/SEQUEL are followed; SIDE_STORY entries are listed but not followed."""
        nodes, queue, seen = {}, [start_id], {start_id}
        side = []
        while queue and len(nodes) < 40:
            cur = queue.pop(0)
            m = self._query(Q_NODE, {"id": cur})["Media"]
            nodes[cur] = m
            for e in m["relations"]["edges"]:
                n = e["node"]
                if n["type"] != "ANIME" or n["format"] not in FORMAT_MAP or n["id"] in seen:
                    continue
                if e["relationType"] in ("PREQUEL", "SEQUEL"):
                    seen.add(n["id"])
                    queue.append(n["id"])
                elif e["relationType"] == "SIDE_STORY":
                    seen.add(n["id"])
                    side.append(n["id"])
        for i in side:
            if len(nodes) >= 40:
                break
            nodes[i] = self._query(Q_NODE, {"id": i})["Media"]
        return sorted(nodes.values(), key=sort_key)

    def details(self, cand):
        chain = self._chain(int(cand.id))
        main = [m for m in chain if FORMAT_MAP[m["format"]] in ("tv", "ona", "movie")]
        root = (main or chain)[0]
        return {"kind": "anime", "title_original": title_of(root, "original"),
                "title_en": title_of(root, "en"), "title_fa": None,
                "year": (root.get("startDate") or {}).get("year"),
                "country": [root["countryOfOrigin"]] if root.get("countryOfOrigin") else [],
                "genres": list(root.get("genres") or []), "ids": {}, "_chain": chain}

    def test(self):
        self._query("query{Media(id:1,type:ANIME){id}}", {})
        return "OK (no key needed)"


def season_from_media(media, number):
    ids = {"anilist": media["id"]}
    if media.get("idMal"):
        ids["mal"] = media["idMal"]
    fmt = FORMAT_MAP[media["format"]]
    return {"number": number if fmt in ("tv", "ona") else None, "format": fmt,
            "title_en": title_of(media, "en"), "year": (media.get("startDate") or {}).get("year"),
            "status": "completed", "my_rating": None, "watched_at": None, "note": "", "progress": None, "ids": ids}
