#!/usr/bin/env python3
"""افزودن فیلم، سریال و انیمه به فهرست با گرفتن شناسه‌ها از API ها.

بدون وابستگی (فقط کتابخانه‌ی استاندارد پایتون). مناسب Termux.

کلیدها (یکی از دو روش):
  - متغیر محیطی  TMDB_KEY  و (اختیاری)  TVDB_KEY
  - فایل ~/.config/watched.env با خطوط  TMDB_KEY=...  و  TVDB_KEY=...
TMDB_KEY می‌تواند کلید v3 یا «API Read Access Token» باشد.
AniList کلید نمی‌خواهد. TVDB فقط برای پر کردن tvdb فیلم‌ها و مواردی است که
TMDB شناسه‌ی tvdb ندارد.

نمونه:
  python3 add.py "Interstellar" --rating 9
  python3 add.py "Death Note" --type anime --seasons main
  python3 add.py -f list.txt --yes --commit

قالب هر خط در فایل ورودی:
  عنوان | year=2014 | rating=9 | type=anime | seasons=all | fa=نام فارسی | note=...
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
FILES = {"movie": "movies.json", "series": "series.json", "anime": "anime.json"}
TMDB = "https://api.themoviedb.org/3"
TVDB = "https://api4.thetvdb.com/v4"
ANILIST = "https://graphql.anilist.co"
FORMAT_MAP = {"TV": "tv", "TV_SHORT": "tv", "MOVIE": "movie", "OVA": "ova",
              "ONA": "ona", "SPECIAL": "special"}
MAIN_FORMATS = {"tv", "ona", "movie"}
PERSIAN = re.compile(r"[؀-ۿ]")


# ---------------------------------------------------------------- شبکه

def load_config():
    cfg = {k: os.environ[k] for k in ("TMDB_KEY", "TVDB_KEY") if os.environ.get(k)}
    path = Path.home() / ".config" / "watched.env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                cfg.setdefault(k.strip(), v.strip().strip("\"'"))
    return cfg


def http(url, data=None, headers=None):
    """JSON request. Replaced in tests."""
    body = json.dumps(data).encode() if data is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "watched-list/1.0"}
    if body:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, body, hdrs)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(int(e.headers.get("Retry-After", "2")) + 1)
                continue
            raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
            time.sleep(2)


def warn(msg):
    print(f"هشدار: {msg}", file=sys.stderr)


class Tmdb:
    def __init__(self, key):
        self.key = key

    def get(self, path, **params):
        headers = {}
        if len(self.key) > 40:  # read-access token
            headers["Authorization"] = f"Bearer {self.key}"
        else:
            params["api_key"] = self.key
        return http(f"{TMDB}{path}?{urllib.parse.urlencode(params)}", headers=headers)


class Tvdb:
    def __init__(self, key):
        self.key, self.token = key, None

    def lookup(self, imdb_id, kind):
        """tvdb id from an IMDb id; kind is 'movie' or 'series'."""
        if not self.token:
            self.token = http(f"{TVDB}/login", {"apikey": self.key})["data"]["token"]
        res = http(f"{TVDB}/search/remoteid/{imdb_id}",
                   headers={"Authorization": f"Bearer {self.token}"})
        for item in res.get("data") or []:
            if kind in item and item[kind].get("id"):
                return int(item[kind]["id"])
        return None


def anilist(query, variables):
    res = http(ANILIST, {"query": query, "variables": variables})
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message", "AniList error"))
    return res["data"]


MEDIA_FIELDS = ("id idMal format episodes startDate{year month day} countryOfOrigin genres "
                "title{romaji english native}")
Q_SEARCH = "query($s:String){Page(perPage:8){media(search:$s,type:ANIME,sort:SEARCH_MATCH){%s}}}" % MEDIA_FIELDS
Q_NODE = ("query($id:Int){Media(id:$id,type:ANIME){%s relations{edges{relationType "
          "node{id type format}}}}}") % MEDIA_FIELDS


# ---------------------------------------------------------------- کمکی

def choose(prompt, options, assume_yes):
    """options: list of display strings. Returns index."""
    if len(options) == 1 or assume_yes or not sys.stdin.isatty():
        if len(options) > 1:
            warn(f"{prompt}: چند گزینه بود، اولی انتخاب شد → {options[0]}")
        return 0
    print(prompt)
    for i, o in enumerate(options, 1):
        print(f"  {i}. {o}")
    while True:
        ans = input("شماره (Enter = 1): ").strip() or "1"
        if ans.isdigit() and 1 <= int(ans) <= len(options):
            return int(ans) - 1


def year_of(text):
    m = re.match(r"(\d{4})", text or "")
    return int(m.group(1)) if m else None


def pick_result(results, year):
    """Prefer exact year, then keep TMDB's order (popularity/relevance)."""
    if year:
        exact = [r for r in results if r["_year"] == year]
        if exact:
            return exact + [r for r in results if r not in exact]
    return results


def tmdb_find(tmdb, query, kind, year, assume_yes):
    lang = "fa-IR" if PERSIAN.search(query) else "en-US"
    if kind == "movie":
        res = tmdb.get("/search/movie", query=query, language=lang,
                       **({"year": year} if year else {}))["results"]
        for r in res:
            r["media_type"] = "movie"
    elif kind == "series":
        res = tmdb.get("/search/tv", query=query, language=lang,
                       **({"first_air_date_year": year} if year else {}))["results"]
        for r in res:
            r["media_type"] = "tv"
    else:
        res = [r for r in tmdb.get("/search/multi", query=query, language=lang)["results"]
               if r.get("media_type") in ("movie", "tv")]
    for r in res:
        r["_year"] = year_of(r.get("release_date") or r.get("first_air_date"))
    res = pick_result(res[:8], year)
    if not res:
        return None
    labels = [f"{r.get('title') or r.get('name')} ({r['_year']}) [{r['media_type']}] "
              f"TMDB {r['id']}" for r in res]
    return res[choose(f"«{query}»", labels, assume_yes)]


def tmdb_details(tmdb, media_type, tmdb_id):
    d = tmdb.get(f"/{media_type}/{tmdb_id}", language="en-US",
                 append_to_response="external_ids,translations")
    ext = d.get("external_ids") or {}
    fa = None
    for t in (d.get("translations") or {}).get("translations", []):
        if t.get("iso_639_1") == "fa":
            fa = (t.get("data") or {}).get("title") or (t.get("data") or {}).get("name") or None
    if media_type == "movie":
        original, en = d.get("original_title"), d.get("title")
        year = year_of(d.get("release_date"))
        countries = [c["iso_3166_1"] for c in d.get("production_countries") or []]
    else:
        original, en = d.get("original_name"), d.get("name")
        year = year_of(d.get("first_air_date"))
        countries = list(d.get("origin_country") or [])
    ids = {"imdb": d.get("imdb_id") or ext.get("imdb_id") or None,
           "tvdb": ext.get("tvdb_id") or None, "tmdb": d["id"]}
    return {"title_original": original, "title_en": en or original, "title_fa": fa,
            "year": year, "country": countries,
            "genres": [g["name"] for g in d.get("genres") or []],
            "ids": {k: v for k, v in ids.items() if v},
            "media_type": media_type,
            "is_animation": any(g["id"] == 16 for g in d.get("genres") or []),
            "language": d.get("original_language")}


def fill_tvdb(info, kind, tvdb):
    if "tvdb" in info["ids"] or not tvdb or "imdb" not in info["ids"]:
        return
    try:
        found = tvdb.lookup(info["ids"]["imdb"], kind)
    except Exception as e:  # network or key problems should not stop the run
        warn(f"TVDB: {e}")
        return
    if found:
        info["ids"]["tvdb"] = found


# ---------------------------------------------------------------- انیمه

def al_title(m, key):
    t = m["title"]
    return {"original": t.get("native") or t.get("romaji"),
            "en": t.get("english") or t.get("romaji")}[key]


def al_sort_key(m):
    d = m.get("startDate") or {}
    return (d.get("year") or 9999, d.get("month") or 0, d.get("day") or 0, m["id"])


def al_chain(start_id):
    """Entries connected by PREQUEL/SEQUEL (traversed) and SIDE_STORY (listed only)."""
    nodes, queue, seen = {}, [start_id], {start_id}
    while queue and len(nodes) < 40:
        cur = queue.pop(0)
        m = anilist(Q_NODE, {"id": cur})["Media"]
        nodes[cur] = m
        for e in m["relations"]["edges"]:
            n = e["node"]
            if n["type"] != "ANIME" or n["format"] not in FORMAT_MAP or n["id"] in seen:
                continue
            if e["relationType"] in ("PREQUEL", "SEQUEL", "SIDE_STORY"):
                seen.add(n["id"])
                if e["relationType"] != "SIDE_STORY":
                    queue.append(n["id"])
                else:
                    nodes[n["id"]] = None  # listed, fetched below
    for i, m in list(nodes.items()):
        if m is None:
            nodes[i] = anilist(Q_NODE, {"id": i})["Media"]
    return sorted(nodes.values(), key=al_sort_key)


def al_season(m, number):
    ids = {"anilist": m["id"]}
    if m.get("idMal"):
        ids["mal"] = m["idMal"]
    fmt = FORMAT_MAP[m["format"]]
    s = {"number": number if fmt in ("tv", "ona") else None, "format": fmt,
         "title_en": al_title(m, "en"), "year": (m.get("startDate") or {}).get("year"),
         "status": "completed", "my_rating": None, "watched_at": None, "note": "",
         "ids": ids}
    return s


def parse_selection(spec, chain, assume_yes):
    formats = [FORMAT_MAP[m["format"]] for m in chain]
    if spec == "all":
        return list(range(len(chain)))
    if spec == "main" or (assume_yes and not spec):
        return [i for i, f in enumerate(formats) if f in MAIN_FORMATS]
    if spec:
        return [int(x) - 1 for x in spec.split(",") if x.strip().isdigit()
                and 0 < int(x) <= len(chain)]
    if not sys.stdin.isatty():
        return [i for i, f in enumerate(formats) if f in MAIN_FORMATS]
    print("فصل‌ها و بخش‌های پیداشده:")
    for i, m in enumerate(chain, 1):
        print(f"  {i}. [{FORMAT_MAP[m['format']]}] {al_title(m, 'en')} "
              f"({(m.get('startDate') or {}).get('year')}) AniList {m['id']}")
    ans = input("کدام‌ها را دیده‌ای؟ مثل 1,2,4 یا all یا Enter برای فقط اصلی‌ها: ").strip()
    return parse_selection(ans or "main", chain, True)


def build_anime(title, opts, tmdb, tvdb, assume_yes):
    year = opts.get("year")
    query = title
    res = anilist(Q_SEARCH, {"s": query})["Page"]["media"]
    res = [m for m in res if m["format"] in FORMAT_MAP]
    if year:
        res.sort(key=lambda m: (m["startDate"] or {}).get("year") != year)
    if not res:
        return None
    labels = [f"{al_title(m, 'en')} ({(m['startDate'] or {}).get('year')}) "
              f"[{FORMAT_MAP[m['format']]}] AniList {m['id']}" for m in res]
    first = res[choose(f"«{title}» (AniList)", labels, assume_yes)]
    chain = al_chain(first["id"])
    main = [m for m in chain if FORMAT_MAP[m["format"]] in ("tv", "ona", "movie")]
    root = (main or chain)[0]

    only_movie = len(main) == 1 and FORMAT_MAP[main[0]["format"]] == "movie" and len(chain) == 1
    entry = {"title_original": al_title(root, "original"), "title_en": al_title(root, "en"),
             "title_fa": None, "year": (root.get("startDate") or {}).get("year"),
             "country": [root["countryOfOrigin"]], "genres": root.get("genres") or [],
             "status": "completed", "my_rating": None, "watched_at": None, "note": "",
             "ids": {}}
    # series-level ids (imdb/tvdb/tmdb) from TMDB
    media = "movie" if only_movie else "tv"
    try:
        r = tmdb_find(tmdb, al_title(root, "en"), "movie" if only_movie else "series",
                      entry["year"], True)
        if r:
            info = tmdb_details(tmdb, media, r["id"])
            if not info["is_animation"]:
                warn(f"{title}: نتیجه‌ی TMDB انیمیشن نیست؛ شناسه‌های سریالی نادیده گرفته شد")
            else:
                entry["ids"] = info["ids"]
                entry["title_fa"] = info["title_fa"]
                fill_tvdb(info, "movie" if only_movie else "series", tvdb)
                entry["ids"] = info["ids"]
        else:
            warn(f"{title}: در TMDB پیدا نشد")
    except Exception as e:
        warn(f"{title}: TMDB: {e}")
    if only_movie:
        entry["format"] = "movie"
        entry["ids"].update(al_season(main[0], None)["ids"])
        return entry
    entry["format"] = "series"
    picked = parse_selection(opts.get("seasons"), chain, assume_yes)
    number, seasons = 0, []
    for i, m in enumerate(chain):
        if FORMAT_MAP[m["format"]] in ("tv", "ona"):
            number += 1
        if i in picked:
            seasons.append(al_season(m, number))
    if not seasons:
        warn(f"{title}: هیچ فصلی انتخاب نشد")
        return None
    entry["seasons"] = seasons
    return entry


# ---------------------------------------------------------------- فیلم و سریال

def build_plain(title, opts, kind, tmdb, tvdb, assume_yes):
    r = tmdb_find(tmdb, title, kind, opts.get("year"), assume_yes)
    if not r:
        return None
    info = tmdb_details(tmdb, r["media_type"], r["id"])
    fill_tvdb(info, "movie" if r["media_type"] == "movie" else "series", tvdb)
    return {"title_original": info["title_original"], "title_en": info["title_en"],
            "title_fa": info["title_fa"], "year": info["year"], "country": info["country"],
            "genres": info["genres"], "status": "completed", "my_rating": None,
            "watched_at": None, "note": "", "ids": info["ids"]}, info


def classify(entry_info):
    """Animation made in Japan/China is anime."""
    return entry_info["is_animation"] and (
        entry_info["language"] in ("ja", "zh", "cn")
        or set(entry_info["country"]) & {"JP", "CN"})


# ---------------------------------------------------------------- ذخیره

def same_entry(a, b):
    for k in ("tmdb", "imdb"):
        if a["ids"].get(k) and a["ids"].get(k) == b["ids"].get(k):
            return True
    al = {s["ids"].get("anilist") for s in a.get("seasons", [])}
    bl = {s["ids"].get("anilist") for s in b.get("seasons", [])}
    return bool(al & bl) or (a["ids"].get("anilist") and a["ids"].get("anilist") == b["ids"].get("anilist"))


def apply_user_fields(entry, opts):
    if opts.get("rating") is not None:
        entry["my_rating"] = opts["rating"]
    for src, dst in (("status", "status"), ("watched", "watched_at"), ("note", "note")):
        if opts.get(src):
            entry[dst] = opts[src]
    if opts.get("fa"):
        entry["title_fa"] = opts["fa"]


def save_entry(entry, kind, opts):
    path = ROOT / FILES[kind]
    items = json.loads(path.read_text(encoding="utf-8"))
    apply_user_fields(entry, opts)
    for old in items:
        if same_entry(old, entry):
            apply_user_fields(old, opts)
            have = {s["ids"].get("anilist") for s in old.get("seasons", [])}
            new = [s for s in entry.get("seasons", []) if s["ids"].get("anilist") not in have]
            if new:
                old.setdefault("seasons", []).extend(new)
            for k, v in entry["ids"].items():
                old["ids"].setdefault(k, v)
            return "به‌روز شد", old, items, path
    items.append(entry)
    return "اضافه شد", entry, items, path


def write(items, path):
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- اجرا

def process(title, opts, cfg, services, assume_yes, dry_run):
    tmdb, tvdb = services
    forced = opts.get("type", "auto")
    if PERSIAN.search(title) and not opts.get("fa"):
        opts["fa"] = title
    if forced == "anime":
        entry, kind = build_anime(title, opts, tmdb, tvdb, assume_yes), "anime"
    else:
        built = build_plain(title, opts, {"movie": "movie", "series": "series"}.get(forced), tmdb, tvdb, assume_yes)
        if not built:
            warn(f"«{title}»: پیدا نشد")
            return False
        entry, info = built
        if forced == "auto" and classify(info):
            entry, kind = build_anime(info["title_en"], {**opts, "year": info["year"]},
                                      tmdb, tvdb, True), "anime"
        else:
            kind = "movie" if info["media_type"] == "movie" else "series"
    if not entry:
        warn(f"«{title}»: پیدا نشد")
        return False
    verb, shown, items, path = save_entry(entry, kind, opts)
    missing = [s for s in ("imdb", "tvdb", "tmdb") if s not in shown["ids"]]
    if kind == "anime" and shown.get("format") == "movie":
        missing += [s for s in ("mal", "anilist") if s not in shown["ids"]]
    print(f"{verb}: {shown['title_en']} ({shown['year']}) → {FILES[kind]}"
          + (f"  [بدون: {', '.join(missing)}]" if missing else ""))
    if not dry_run:
        write(items, path)
    return True


def parse_line(line):
    parts = [p.strip() for p in line.split("|")]
    opts = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            opts[k.strip()] = v.strip()
    for k in ("year",):
        if k in opts:
            opts[k] = int(opts[k])
    if "rating" in opts:
        opts["rating"] = float(opts["rating"]) if "." in opts["rating"] else int(opts["rating"])
    return parts[0], opts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("titles", nargs="*")
    ap.add_argument("-f", "--file", help="فایل متنی: هر خط یک عنوان")
    ap.add_argument("--type", choices=["auto", "movie", "series", "anime"], default="auto")
    ap.add_argument("--year", type=int)
    ap.add_argument("--rating", type=float)
    ap.add_argument("--status", choices=["completed", "watching", "on_hold", "dropped"])
    ap.add_argument("--watched", help="YYYY یا YYYY-MM یا YYYY-MM-DD")
    ap.add_argument("--note")
    ap.add_argument("--fa", help="نام فارسی")
    ap.add_argument("--seasons", help="main | all | شماره‌ها مثل 1,2,4 (فقط انیمه)")
    ap.add_argument("-y", "--yes", action="store_true", help="بدون پرسش، گزینه‌ی اول")
    ap.add_argument("--dry-run", action="store_true", help="چیزی ننویس")
    ap.add_argument("--commit", action="store_true", help="بعد از ساخت README کامیت و push کن")
    args = ap.parse_args(argv)

    lines = list(args.titles)
    if args.file:
        lines += [l.strip() for l in Path(args.file).read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        ap.error("عنوانی داده نشد")
    cfg = load_config()
    if "TMDB_KEY" not in cfg:
        sys.exit("TMDB_KEY تنظیم نشده (متغیر محیطی یا ~/.config/watched.env)")
    services = (Tmdb(cfg["TMDB_KEY"]), Tvdb(cfg["TVDB_KEY"]) if cfg.get("TVDB_KEY") else None)

    base = {k: v for k, v in vars(args).items()
            if k in ("type", "year", "status", "watched", "note", "fa", "seasons") and v is not None}
    if args.rating is not None:
        base["rating"] = int(args.rating) if args.rating == int(args.rating) else args.rating
    done = failed = 0
    for line in lines:
        title, opts = parse_line(line)
        try:
            ok = process(title, {**base, **opts}, cfg, services, args.yes, args.dry_run)
        except Exception as e:
            warn(f"«{title}»: {e}")
            ok = False
        done, failed = done + ok, failed + (not ok)

    if done and not args.dry_run:
        subprocess.run([sys.executable, str(ROOT / "build.py")], check=True)
        if args.commit:
            msg = f"افزودن {done} مورد ({date.today().isoformat()})"
            subprocess.run(["git", "-C", str(ROOT), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(ROOT), "commit", "-qm", msg], check=True)
            subprocess.run(["git", "-C", str(ROOT), "push", "-q"], check=True)
    print(f"تمام شد: {done} موفق، {failed} ناموفق")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
