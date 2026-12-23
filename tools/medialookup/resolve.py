"""Orchestration: query -> candidates -> entry. Providers are used through capabilities only."""
from . import providers as prov
from .model import fill_gaps, missing_ids, to_entry
from .providers.anilist import FORMAT_MAP, season_from_media, title_of
from .util import extract_imdb_id


class Context:
    def __init__(self, cfg, registry, ui, seasons=None, genres=None):
        self.cfg, self.reg, self.ui, self.seasons, self.genres = cfg, registry, ui, seasons, genres
        self.last_kind = None

    def ready(self, capability):
        return prov.ordered(self.cfg, self.reg, capability)


def _safely(ctx, provider, action, default=None):
    try:
        return action()
    except Exception as e:  # one failing provider must not stop the lookup
        ctx.ui.warn(f"{provider.name}: {e}")
        return default


def parse_query(text):
    imdb = extract_imdb_id(text)
    return ("imdb", imdb) if imdb else ("title", text.strip())


def gather_candidates(ctx, query, kind="auto", year=None):
    qtype, value = parse_query(query)
    out = []
    capability = "find_imdb" if qtype == "imdb" else "search"
    for p in ctx.ready(capability):
        found = _safely(ctx, p, (lambda p=p: p.find_by_imdb(value)) if qtype == "imdb"
                        else (lambda p=p: p.search(value, kind, year)), [])
        out += found
    if kind in ("movie", "series"):
        out = [c for c in out if c.kind == kind]
    seen, unique = set(), []
    for c in out:
        key = (c.provider, c.id)
        if key not in seen:
            seen.add(key)
            unique.append(c)
    if year:
        unique.sort(key=lambda c: c.year != year)  # stable: keeps provider order otherwise
    return unique[:12]


def enrich(ctx, info):
    for p in ctx.ready("enrich"):
        _safely(ctx, p, lambda p=p: p.enrich(info))


def looks_like_anime(info):
    return bool(info.get("_animation")) and (
        info.get("_language") in ("ja", "zh", "cn") or bool(set(info.get("country") or []) & {"JP", "CN"}))


def _series_ids_from_tmdb(ctx, title, year, is_movie):
    """Find the TMDB entry that carries the series-level ids of an anime."""
    tmdb = ctx.reg["tmdb"]
    if not tmdb.ready():
        ctx.ui.warn("TMDB is not ready: imdb/tvdb/tmdb ids will be empty.")
        return None
    found = _safely(ctx, tmdb, lambda: tmdb.search(title, "movie" if is_movie else "series", year), [])
    found.sort(key=lambda c: (not c.raw.get("animation"), c.year != year))
    found = found[:5]
    if not found:
        ctx.ui.warn(f"'{title}' was not found on TMDB: imdb/tvdb/tmdb ids will be empty.")
        return None
    i = ctx.ui.choose(f"Which TMDB entry holds the series-level ids for '{title}'?",
                      [c.label() for c in found], skip_label="None of these (leave ids empty)")
    return None if i is None else _safely(ctx, tmdb, lambda: tmdb.details(found[i]))


def select_seasons(ctx, chain):
    formats = [FORMAT_MAP[m["format"]] for m in chain]
    main = [i for i, f in enumerate(formats) if f in ("tv", "ona", "movie")]
    spec = ctx.seasons
    if spec is None and not ctx.ui.auto:
        ctx.ui.say("\nParts found for this anime:")
        for i, m in enumerate(chain, 1):
            ctx.ui.say(f"  {i}. [{formats[i - 1]}] {title_of(m, 'en')} "
                       f"({(m.get('startDate') or {}).get('year')}) AniList {m['id']}")
        spec = ctx.ui.ask("Which did you watch? e.g. 1,2,4 | all | main (TV/ONA/movie only)", "main")
    spec = (spec or "main").strip().lower()
    if spec == "all":
        return list(range(len(chain)))
    if spec == "main":
        return main
    return [int(x) - 1 for x in spec.replace(" ", "").split(",") if x.isdigit() and 0 < int(x) <= len(chain)]


def finish_anime(ctx, al_info, base):
    chain = al_info.pop("_chain")
    main = [m for m in chain if FORMAT_MAP[m["format"]] in ("tv", "ona", "movie")]
    only_movie = len(chain) == 1 and len(main) == 1 and FORMAT_MAP[main[0]["format"]] == "movie"
    if base is None:
        base = _series_ids_from_tmdb(ctx, al_info["title_en"], al_info.get("year"), only_movie)
    info = dict(al_info)
    info["ids"] = dict(base["ids"]) if base else {}
    if base and base.get("title_fa"):
        info["title_fa"] = base["title_fa"]
    if only_movie:
        info["format"] = "movie"
        info["ids"].update(season_from_media(main[0], None)["ids"])
        return info
    info["format"] = "series"
    picked = select_seasons(ctx, chain)
    number, seasons = 0, []
    for i, m in enumerate(chain):
        if FORMAT_MAP[m["format"]] in ("tv", "ona"):
            number += 1
        if i in picked:
            seasons.append(season_from_media(m, number))
    if not seasons:
        ctx.ui.warn("No seasons were selected.")
        return None
    info["seasons"] = seasons
    return info


def upgrade_to_anime(ctx, info):
    """A TMDB/TVDB/OMDb result looks like anime: offer to build seasons from AniList."""
    al = ctx.reg["anilist"]
    if not al.ready() or not ctx.ui.confirm(f"'{info['title_en']}' looks like anime. Build seasons from AniList?"):
        return None
    found = _safely(ctx, al, lambda: al.search(info["title_en"], "anime", info.get("year")), [])
    if not found:
        ctx.ui.warn("Not found on AniList; keeping it as a plain series/movie.")
        return None
    i = ctx.ui.choose("Which AniList entry is it?", [c.label() for c in found],
                      skip_label="None of these (keep as plain entry)")
    if i is None:
        return None
    al_info = _safely(ctx, al, lambda: al.details(found[i]))
    return finish_anime(ctx, al_info, info) if al_info else None


GENRE_SOURCES = ("omdb", "tmdb", "any")


def genre_policy(ctx):
    return ctx.genres or ctx.cfg.option("genres", "source") or "omdb"


def apply_genre_policy(ctx, info):
    """One genre source per kind: anime -> AniList, movie/series -> IMDb (OMDb) by default.
    Never mixes sources: if the chosen source cannot answer, genres stay empty and are reported."""
    policy = genre_policy(ctx)
    if info["kind"] == "anime" or policy == "any":
        return
    if policy == "omdb":
        omdb, imdb = ctx.reg["omdb"], info["ids"].get("imdb")
        if not omdb.ready():
            ctx.ui.warn("IMDb genres need an OMDb key (Providers > OMDb). Genres left empty.")
            info["genres"] = []
        elif imdb:
            info["genres"] = _safely(ctx, omdb, lambda: omdb.genres_for(imdb), []) or []
        else:
            info["genres"] = []
    elif policy == "tmdb" and info.get("_genre_source") != "tmdb":
        tmdb = ctx.reg["tmdb"]
        tid = info["ids"].get("tmdb")
        if tmdb.ready() and tid:
            from .providers.base import Candidate
            fresh = _safely(ctx, tmdb, lambda: tmdb.details(Candidate("tmdb", str(tid), info["kind"], "")))
            info["genres"] = (fresh or {}).get("genres", [])
        else:
            info["genres"] = []


def build_info(ctx, cand):
    provider = ctx.reg[cand.provider]
    info = _safely(ctx, provider, lambda: provider.details(cand))
    if not info:
        ctx.ui.warn(f"Could not get details from {cand.provider} for '{cand.title}'.")
        return None
    if cand.provider == "anilist":
        info = finish_anime(ctx, info, None)
    elif looks_like_anime(info):
        info = upgrade_to_anime(ctx, info) or info
    if not info:
        return None
    enrich(ctx, info)
    apply_genre_policy(ctx, info)
    return info


def make_entry(ctx, cand, user=None):
    info = build_info(ctx, cand)
    if not info:
        return None, []
    ctx.last_kind = info["kind"]
    return to_entry(info, user), missing_ids(info)
