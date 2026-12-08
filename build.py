#!/usr/bin/env python3
"""اعتبارسنجی فایل‌های JSON و ساخت README.md. بدون وابستگی."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SECTIONS = {"movies": "فیلم‌ها", "series": "سریال‌ها", "anime": "انیمه"}
STATUS = {"completed": "دیده‌شده", "watching": "در حال تماشا",
          "on_hold": "متوقف", "dropped": "رهاشده"}
FORMATS = {"movie", "tv", "ova", "ona", "special"}


def check(kind, items):
    errors, seen = [], set()
    for i, x in enumerate(items):
        where = f"{kind}.json #{i + 1} ({x.get('title', '?')})"
        ids = x.get("ids") or {}
        if not x.get("title"):
            errors.append(f"{where}: title خالی است")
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
        if "imdb" in ids and not re.fullmatch(r"tt\d{7,}", ids["imdb"]):
            errors.append(f"{where}: شناسه‌ی imdb نادرست است")
        if not ids:
            errors.append(f"{where}: هیچ شناسه‌ای ندارد")
        required = ["imdb", "tvdb"] + (["mal", "anilist"] if kind == "anime" else [])
        missing = [s for s in required if s not in ids]
        if missing:  # some titles are not listed everywhere, so only warn
            print(f"هشدار: {where}: بدون {', '.join(missing)}", file=sys.stderr)
        if kind == "anime":
            if x.get("format") not in FORMATS:
                errors.append(f"{where}: format نامعتبر")
        for source, value in ids.items():
            # anime seasons share imdb/tvdb/tmdb ids; only mal/anilist are unique there
            if kind == "anime" and source not in ("mal", "anilist"):
                continue
            if (source, value) in seen:
                errors.append(f"{where}: مورد تکراری ({source} {value})")
            seen.add((source, value))
    return errors


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def row(kind, x):
    ids = x["ids"]
    links = []
    if "imdb" in ids:
        links.append(f"[IMDb](https://www.imdb.com/title/{ids['imdb']}/)")
    is_movie = kind == "movies" or x.get("format") == "movie"
    if "tvdb" in ids:
        links.append(f"[TVDB](https://thetvdb.com/dereferrer/{'movie' if is_movie else 'series'}/{ids['tvdb']})")
    if "tmdb" in ids:
        links.append(f"[TMDB](https://www.themoviedb.org/{'movie' if is_movie else 'tv'}/{ids['tmdb']})")
    if "mal" in ids:
        links.append(f"[MAL](https://myanimelist.net/anime/{ids['mal']})")
    if "anilist" in ids:
        links.append(f"[AniList](https://anilist.co/anime/{ids['anilist']})")
    status = STATUS[x["status"]]
    p = x.get("progress")
    if p:
        status += " (" + " ".join(
            f"{label}{p[key]}" for key, label in (("season", "S"), ("episode", "E")) if key in p) + ")"
    values = [x["title"], x.get("title_fa") or "", x["year"], x.get("my_rating") or "",
              status, " · ".join(links), x.get("note") or ""]
    return "| " + " | ".join(cell(v) for v in values) + " |"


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
        out += ["| عنوان | فارسی | سال | امتیاز | وضعیت | پیوند | یادداشت |",
                "|---|---|---|---|---|---|---|"]
        out += [row(kind, x) for x in sorted(data[kind], key=lambda x: x["title"].casefold())]
    out += ["", "</div>", ""]
    (ROOT / "README.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
