#!/usr/bin/env python3
"""اعتبارسنجی فایل‌های JSON و ساخت README.md. بدون وابستگی."""
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SECTIONS = {"movies": "فیلم‌ها", "series": "سریال‌ها", "anime": "انیمه و دانگوا"}
STATUS = {"completed": "دیده‌شده", "watching": "در حال تماشا",
          "on_hold": "متوقف", "dropped": "رهاشده"}
SEASON_FORMATS = {"tv", "ova", "ona", "special", "movie"}
MAIN_IDS = ["imdb", "tvdb", "tmdb", "wikidata"]
ANIME_IDS = ["mal", "anilist"]
PREFIX = {"movies": "m", "series": "s", "anime": "a"}  # internal id: prefix + 4 digits, e.g. m0001
KNOWN_IDS = set(MAIN_IDS + ANIME_IDS)
# one genre vocabulary per kind: movies/series = IMDb, anime = AniList
IMDB_GENRES = {"Action", "Adventure", "Animation", "Biography", "Comedy", "Crime", "Documentary", "Drama", "Family",
               "Fantasy", "Film-Noir", "Game-Show", "History", "Horror", "Music", "Musical", "Mystery", "News",
               "Reality-TV", "Romance", "Sci-Fi", "Short", "Sport", "Talk-Show", "Thriller", "War", "Western"}
ANILIST_GENRES = {"Action", "Adventure", "Comedy", "Drama", "Ecchi", "Fantasy", "Hentai", "Horror", "Mahou Shoujo",
                  "Mecha", "Music", "Mystery", "Psychological", "Romance", "Sci-Fi", "Slice of Life", "Sports",
                  "Supernatural", "Thriller"}


def valid_date(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}(-\d\d){0,2}", text):
        return False
    parts = [int(v) for v in text.split("-")]
    try:
        datetime.date(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
    except ValueError:
        return False
    return True


def check_watch(x, where, errors, season=False):
    """Fields shared by entries and anime seasons."""
    if not x.get("title_en"):
        errors.append(f"{where}: title_en خالی است")
    if not isinstance(x.get("year"), int) and not (season and x.get("year") is None):
        errors.append(f"{where}: year باید عدد باشد")
    if x.get("status") not in STATUS:
        errors.append(f"{where}: status نامعتبر")
    r = x.get("my_rating")
    if r is not None and not (isinstance(r, (int, float)) and 1 <= r <= 10):
        errors.append(f"{where}: my_rating باید ۱ تا ۱۰ باشد")
    d = x.get("watched_at")
    if d is not None and not valid_date(d):
        errors.append(f"{where}: watched_at باید YYYY یا YYYY-MM یا YYYY-MM-DD و معتبر باشد")
    p = x.get("progress")
    if p is not None:
        allowed = {"season", "episode"}
        if not (isinstance(p, dict) and p and set(p) <= allowed
                and all(isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in p.values())):
            errors.append(f"{where}: progress باید شامل season و/یا episode (عدد صحیح ≥۱) باشد")
    imdb = (x.get("ids") or {}).get("imdb")
    if imdb is not None and not re.fullmatch(r"tt\d{7,}", imdb):
        errors.append(f"{where}: شناسه‌ی imdb نادرست است")


def check_ids(ids, required, where, seen, scope, errors):
    # some titles are not listed everywhere, so a missing id only warns
    missing = [s for s in required if s not in ids]
    if missing:
        print(f"هشدار: {where}: بدون {', '.join(missing)}", file=sys.stderr)
    for source, value in ids.items():
        if source not in KNOWN_IDS:
            errors.append(f"{where}: کلید ناشناخته در ids ({source})")
            continue
        if source == "wikidata":
            if not (isinstance(value, str) and re.fullmatch(r"Q\d+", value)):
                errors.append(f"{where}: شناسه‌ی wikidata باید مثل Q123 باشد")
        elif source != "imdb" and not (isinstance(value, int) and not isinstance(value, bool) and value > 0):
            errors.append(f"{where}: شناسه‌ی {source} باید عدد صحیح مثبت باشد")
        # tvdb/tmdb number movies and series separately, hence the scope
        key = (None if source in ANIME_IDS + ["imdb", "wikidata"] else scope, source, value)
        if key in seen:
            errors.append(f"{where}: مورد تکراری ({source} {value})")
        seen.add(key)


def check(kind, items):
    errors, seen, seen_uids = [], set(), set()
    for i, x in enumerate(items):
        where = f"{kind}.json #{i + 1} ({x.get('title_en', '?')})"
        check_watch(x, where, errors)
        uid = x.get("id")
        if not (isinstance(uid, str) and re.fullmatch(PREFIX[kind] + r"\d{4,}", uid)):
            errors.append(f"{where}: id داخلی باید مثل {PREFIX[kind]}0001 باشد")
        elif uid in seen_uids:
            errors.append(f"{where}: id داخلی تکراری ({uid})")
        seen_uids.add(uid)
        if not x.get("title_original"):
            errors.append(f"{where}: title_original خالی است")
        country = x.get("country")
        if not (isinstance(country, list) and country
                and all(re.fullmatch(r"[A-Z]{2}", str(v)) for v in country)):
            errors.append(f"{where}: country باید فهرست کدهای دوحرفی باشد")
        if not (isinstance(x.get("genres"), list) and x["genres"]):
            errors.append(f"{where}: genres خالی است")

        required, scope, seasons = list(MAIN_IDS), kind, x.get("seasons")
        fmt = x.get("format")
        allowed = {"movies": {"movie"}, "series": {"series"}, "anime": {"movie", "series"}}[kind]
        if fmt not in allowed:
            errors.append(f"{where}: format باید یکی از {', '.join(sorted(allowed))} باشد")
        if "progress" not in x:
            errors.append(f"{where}: کلید progress لازم است (null یا مقدار)")
        vocab = ANILIST_GENRES if kind == "anime" else IMDB_GENRES
        bad = [g for g in x.get("genres") or [] if g not in vocab]
        if bad:
            print(f"هشدار: {where}: ژانر خارج از فهرست {'AniList' if kind == 'anime' else 'IMDb'}: {', '.join(bad)}",
                  file=sys.stderr)
        if fmt == "movie" and "seasons" in x:
            errors.append(f"{where}: فیلم نباید seasons داشته باشد")
        if fmt == "series" and not isinstance(seasons, list):
            errors.append(f"{where}: seasons باید فهرست باشد")
        elif fmt == "series" and not seasons:
            if kind == "anime":
                errors.append(f"{where}: seasons خالی است")
            else:
                print(f"هشدار: {where}: بدون فصل", file=sys.stderr)
        if kind == "anime" and fmt == "movie":
            required += ANIME_IDS
        check_ids(x.get("ids") or {}, required, where, seen, scope, errors)

        if x.get("status") == "completed" and any(
                s.get("status") in ("watching", "on_hold") for s in seasons or []):
            errors.append(f"{where}: وضعیت کل completed است ولی فصلی در حال تماشا/متوقف است")
        for j, s in enumerate(seasons or []):
            w = f"{where} فصل {j + 1}"
            check_watch(s, w, errors, season=True)
            if s.get("format") not in SEASON_FORMATS:
                errors.append(f"{w}: format نامعتبر")
            n = s.get("number")
            if n is not None and not (isinstance(n, int) and not isinstance(n, bool) and n >= 1):
                errors.append(f"{w}: number باید عدد صحیح ≥۱ یا null باشد")
            if "progress" not in s:
                errors.append(f"{w}: کلید progress لازم است")
            if kind == "anime":
                season_scope = "movie" if s.get("format") == "movie" else "series"
                check_ids(s.get("ids") or {}, ANIME_IDS, w, seen, season_scope, errors)
            else:
                check_ids(s.get("ids") or {}, [], w, seen, "tv-season", errors)
    return errors


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def links(ids, is_movie):
    kind = "movie" if is_movie else "series"
    urls = {
        "imdb": ("IMDb", "https://www.imdb.com/title/{}/"),
        "tvdb": ("TVDB", f"https://thetvdb.com/dereferrer/{kind}/{{}}"),
        "tmdb": ("TMDB", f"https://www.themoviedb.org/{'movie' if is_movie else 'tv'}/{{}}"),
        "wikidata": ("Wikidata", "https://www.wikidata.org/wiki/{}"),
        "mal": ("MAL", "https://myanimelist.net/anime/{}"),
        "anilist": ("AniList", "https://anilist.co/anime/{}"),
    }
    return " · ".join(f"[{name}]({url.format(ids[k])})" for k, (name, url) in urls.items() if k in ids)


def status(x):
    p = x.get("progress")
    text = STATUS[x["status"]]
    if p:
        text += " (" + " ".join(f"{label}{p[key]}" for key, label in
                                (("season", "S"), ("episode", "E")) if key in p) + ")"
    return text


def line(values):
    return "| " + " | ".join(cell(v) for v in values) + " |"


def rows(kind, x):
    is_movie = kind == "movies" or x.get("format") == "movie"
    name = x["title_en"]
    if x["title_original"] != name:
        name += f" ({x['title_original']})"
    out = [line([name, x.get("title_fa") or "", x["year"], ", ".join(x["country"]),
                 ", ".join(x["genres"]), x.get("my_rating") or "", status(x),
                 links(x.get("ids") or {}, is_movie), x.get("note") or ""])]
    for s in x.get("seasons") or []:
        label = f"فصل {s['number']}" if s.get("number") else s["format"].upper()
        out.append(line([f"↳ {label}: {s['title_en']}", "", s["year"], "", "",
                         s.get("my_rating") or "", status(s),
                         links(s.get("ids") or {}, s["format"] == "movie"), s.get("note") or ""]))
    return out


def assign_ids(kind, items):
    """Give every entry without an internal id the next free one (ids are never reused or changed)."""
    used = [int(x["id"][1:]) for x in items if re.fullmatch(PREFIX[kind] + r"\d+", str(x.get("id")))]
    n, changed = max(used, default=0), False
    for i, x in enumerate(items):
        if not x.get("id"):
            n += 1
            items[i] = {"id": f"{PREFIX[kind]}{n:04d}", **x}
            changed = True
        elif list(x)[0] != "id":
            items[i] = {"id": x["id"], **{k: v for k, v in x.items() if k != "id"}}
            changed = True
    return changed


def main():
    if "--ids" in sys.argv:  # IMDb ids of everything, for tools/lookup.py --ids-file
        for kind in SECTIONS:
            for x in json.loads((ROOT / f"{kind}.json").read_text(encoding="utf-8")):
                if (x.get("ids") or {}).get("imdb"):
                    print(x["ids"]["imdb"])
        return
    data, errors = {}, []
    for kind in SECTIONS:
        data[kind] = json.loads((ROOT / f"{kind}.json").read_text(encoding="utf-8"))
        if "--check" not in sys.argv and assign_ids(kind, data[kind]):
            (ROOT / f"{kind}.json").write_text(
                json.dumps(data[kind], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"id داخلی به {kind}.json اضافه شد", file=sys.stderr)
        errors += check(kind, data[kind])
    imdb_seen = {}
    for kind in SECTIONS:
        for x in data[kind]:
            imdb = (x.get("ids") or {}).get("imdb")
            if imdb and imdb_seen.setdefault(imdb, kind) != kind:
                errors.append(f"{kind}.json ({x.get('title_en')}): شناسه‌ی imdb {imdb} در {imdb_seen[imdb]}.json هم هست")
    if errors:
        sys.exit("\n".join(errors))
    if "--check" in sys.argv:
        expected = render(data)
        current = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
        if current != expected:
            sys.exit("README.md با داده‌ها هماهنگ نیست؛ python3 build.py را اجرا کن.")
        print("OK")
        return

    (ROOT / "README.md").write_text(render(data), encoding="utf-8")


def render(data):
    out = ['<div dir="rtl">', "", "# فهرست دیده‌شده‌ها", "",
           " · ".join(f"{name}: {len(data[k])}" for k, name in SECTIONS.items())]
    for kind, name in SECTIONS.items():
        out += ["", f"## {name}", ""]
        if not data[kind]:
            out.append("هنوز چیزی ثبت نشده.")
            continue
        out += ["| عنوان | فارسی | سال | کشور | ژانر | امتیاز | وضعیت | پیوند | یادداشت |",
                "|---|---|---|---|---|---|---|---|---|"]
        for x in sorted(data[kind], key=lambda x: x["title_en"].casefold()):
            out += rows(kind, x)
    out += ["", "منابع داده و محدودیت‌ها: [ATTRIBUTION.md](ATTRIBUTION.md)", "", "</div>", ""]
    return "\n".join(out)


if __name__ == "__main__":
    main()
