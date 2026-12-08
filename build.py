#!/usr/bin/env python3
"""اعتبارسنجی فایل‌های JSON و ساخت README.md. بدون وابستگی."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SECTIONS = {"movies": "فیلم‌ها", "series": "سریال‌ها", "anime": "انیمه و دانگوا"}
STATUS = {"completed": "دیده‌شده", "watching": "در حال تماشا",
          "on_hold": "متوقف", "dropped": "رهاشده"}
SEASON_FORMATS = {"tv", "ova", "ona", "special", "movie"}
MAIN_IDS = ["imdb", "tvdb", "tmdb"]
ANIME_IDS = ["mal", "anilist"]


def check_watch(x, where, errors):
    """Fields shared by entries and anime seasons."""
    if not x.get("title_en"):
        errors.append(f"{where}: title_en خالی است")
    if not isinstance(x.get("year"), int):
        errors.append(f"{where}: year باید عدد باشد")
    if x.get("status") not in STATUS:
        errors.append(f"{where}: status نامعتبر")
    r = x.get("my_rating")
    if r is not None and not (isinstance(r, (int, float)) and 1 <= r <= 10):
        errors.append(f"{where}: my_rating باید ۱ تا ۱۰ باشد")
    d = x.get("watched_at")
    if d is not None and not re.fullmatch(r"\d{4}(-\d\d){0,2}", d):
        errors.append(f"{where}: قالب watched_at نادرست است")
    imdb = (x.get("ids") or {}).get("imdb")
    if imdb is not None and not re.fullmatch(r"tt\d{7,}", imdb):
        errors.append(f"{where}: شناسه‌ی imdb نادرست است")


def check_ids(ids, required, where, seen, scope, errors):
    # some titles are not listed everywhere, so a missing id only warns
    missing = [s for s in required if s not in ids]
    if missing:
        print(f"هشدار: {where}: بدون {', '.join(missing)}", file=sys.stderr)
    for source, value in ids.items():
        # tvdb/tmdb number movies and series separately, hence the scope
        key = (None if source in ANIME_IDS + ["imdb"] else scope, source, value)
        if key in seen:
            errors.append(f"{where}: مورد تکراری ({source} {value})")
        seen.add(key)


def check(kind, items):
    errors, seen = [], set()
    for i, x in enumerate(items):
        where = f"{kind}.json #{i + 1} ({x.get('title_en', '?')})"
        check_watch(x, where, errors)
        if not x.get("title_original"):
            errors.append(f"{where}: title_original خالی است")
        country = x.get("country")
        if not (isinstance(country, list) and country
                and all(re.fullmatch(r"[A-Z]{2}", str(v)) for v in country)):
            errors.append(f"{where}: country باید فهرست کدهای دوحرفی باشد")
        if not (isinstance(x.get("genres"), list) and x["genres"]):
            errors.append(f"{where}: genres خالی است")

        required, scope, seasons = list(MAIN_IDS), kind, x.get("seasons")
        if kind == "anime":
            scope = x.get("format")
            if scope == "movie":
                required += ANIME_IDS
            elif scope != "series":
                errors.append(f"{where}: format باید movie یا series باشد")
            elif not seasons:
                errors.append(f"{where}: seasons خالی است")
        check_ids(x.get("ids") or {}, required, where, seen, scope, errors)

        for j, s in enumerate(seasons or []):
            w = f"{where} فصل {j + 1}"
            check_watch(s, w, errors)
            if s.get("format") not in SEASON_FORMATS:
                errors.append(f"{w}: format نامعتبر")
            season_scope = "movie" if s.get("format") == "movie" else "series"
            check_ids(s.get("ids") or {}, ANIME_IDS, w, seen, season_scope, errors)
    return errors


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def links(ids, is_movie):
    kind = "movie" if is_movie else "series"
    urls = {
        "imdb": ("IMDb", "https://www.imdb.com/title/{}/"),
        "tvdb": ("TVDB", f"https://thetvdb.com/dereferrer/{kind}/{{}}"),
        "tmdb": ("TMDB", f"https://www.themoviedb.org/{'movie' if is_movie else 'tv'}/{{}}"),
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


def main():
    data, errors = {}, []
    for kind in SECTIONS:
        data[kind] = json.loads((ROOT / f"{kind}.json").read_text(encoding="utf-8"))
        errors += check(kind, data[kind])
    if errors:
        sys.exit("\n".join(errors))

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
    out += ["", "</div>", ""]
    (ROOT / "README.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
