"""Info dicts -> final JSON entries (the same shape the watched-list repo uses)."""

TARGET = {"movie": "movies", "series": "series", "anime": "anime"}


def fill_gaps(info, other):
    """Copy values from `other` into `info` only where info has none."""
    for key in ("title_original", "title_en", "title_fa", "year"):
        if not info.get(key) and other.get(key):
            info[key] = other[key]
    for key in ("country", "genres"):
        if not info.get(key) and other.get(key):
            info[key] = list(other[key])
    for k, v in (other.get("ids") or {}).items():
        info["ids"].setdefault(k, v)
    for key in ("_animation", "_language"):
        if key not in info and key in other:
            info[key] = other[key]


def to_entry(info, user=None):
    ids = {k: v for k, v in (info.get("ids") or {}).items() if v}
    entry = {
        "title_original": info.get("title_original") or info.get("title_en"),
        "title_en": info.get("title_en") or info.get("title_original"),
        "title_fa": info.get("title_fa"),
        "year": info.get("year"),
        "country": list(info.get("country") or []),
        "genres": list(info.get("genres") or []),
    }
    if info["kind"] == "anime":
        entry["format"] = info["format"]
    entry.update({"status": "completed", "my_rating": None, "watched_at": None, "note": ""})
    entry.update({k: v for k, v in (user or {}).items() if v not in (None, "")})
    entry["ids"] = ids
    if info["kind"] == "anime" and info["format"] == "series":
        entry["seasons"] = info["seasons"]
    return entry


def missing_ids(info):
    wanted = ["imdb", "tvdb", "tmdb"]
    if info["kind"] == "anime":
        wanted += ["mal", "anilist"] if info.get("format") == "movie" else []
    return [k for k in wanted if k not in info["ids"]]
