import argparse
import sys
from pathlib import Path

from . import __version__, output
from . import providers as prov
from .config import Config, ConfigError
from .menus import batch_lookup, lookup, main_menu, providers_menu
from .resolve import Context
from .ui import UI, Quit
from .util import split_imdb_ids


def build_parser():
    ap = argparse.ArgumentParser(
        prog="medialookup",
        description="Look up movie/series/anime IDs and metadata by title or IMDb ID. "
                    "Run without arguments for the interactive menu.")
    ap.add_argument("query", nargs="?", help="title, IMDb ID (tt0816692), IMDb URL, or several IMDb IDs separated by commas")
    ap.add_argument("--ids-file", metavar="FILE", help="batch: file with IMDb IDs (commas or one per line), or - for stdin")
    ap.add_argument("--type", choices=["auto", "movie", "series", "anime"], default="auto")
    ap.add_argument("--year", type=int, help="release year, helps to pick the right title")
    ap.add_argument("--pick", metavar="N[,N...]", help="non-interactive: choose result number N (several: 1,3)")
    ap.add_argument("--plain", action="store_true", help="no full-screen pickers: numbered prompts only")
    ap.add_argument("--seasons", help="anime: main | all | 1,2,4 (default: ask, or main when non-interactive)")
    ap.add_argument("--copy", action="store_true", help="copy the JSON to the clipboard")
    ap.add_argument("--out", metavar="FILE", help="save the JSON to FILE")
    ap.add_argument("--genres", choices=["omdb", "tmdb", "any"],
                    help="genre source for movies/series (anime always uses AniList). Default: omdb (IMDb genres)")
    ap.add_argument("--split", type=int, metavar="N", help="with --out: write N entries per file (FILE-1.json, FILE-2.json...)")
    ap.add_argument("--compact", action="store_true", help="single-line JSON")
    ap.add_argument("--providers", action="store_true", help="open provider and API key settings")
    ap.add_argument("--version", action="version", version=f"medialookup {__version__}")
    return ap


def main(argv=None, ui=None):
    try:
        return _main(argv, ui)
    except Quit:
        print("Bye.")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


def _main(argv=None, ui=None):
    args = build_parser().parse_args(argv)
    try:
        cfg = Config()
    except ConfigError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    reg = prov.build(cfg)
    batch_text = args.query or ""
    if args.ids_file:
        try:
            batch_text += "\n" + (sys.stdin.read() if args.ids_file == "-" else open(args.ids_file, encoding="utf-8").read())
        except OSError as e:
            print(f"Error: cannot read {args.ids_file}: {e.strerror}", file=sys.stderr)
            return 2
    is_batch = len(split_imdb_ids(batch_text)) > 1 or bool(args.ids_file)
    one_shot = bool(args.query) or is_batch
    pick = [int(x) for x in args.pick.replace(" ", ",").split(",") if x.isdigit()] if args.pick else None
    ui = ui or UI(auto=one_shot and (bool(pick) or not sys.stdin.isatty()), pick=pick, plain=args.plain)

    if args.providers:
        providers_menu(ui, cfg, reg)
        return 0
    if not one_shot:
        main_menu(ui, cfg, reg)
        return 0

    ctx = Context(cfg, reg, ui, seasons=args.seasons, genres=args.genres)
    if is_batch:
        results, failed = batch_lookup(ui, ctx, batch_text)
        if not results:
            return 1
    else:
        results, failed = lookup(ui, ctx, args.query, args.type, args.year), []
        if not results:
            return 1
    text = output.render(results, args.compact)
    if args.copy:
        ui.say("Copied to clipboard." if output.copy(text) else "No clipboard tool found.")
    if args.out and args.split and args.split > 0 and len(results) > args.split:
        base = Path(args.out)
        for n, i in enumerate(range(0, len(results), args.split), 1):
            part = output.render(results[i:i + args.split], args.compact)
            name = base.stem + "-" + str(n) + (base.suffix or ".json")
            ui.say("Saved: " + str(output.save(part, str(base.with_name(name)))))
    elif args.out:
        ui.say(f"Saved: {output.save(text, args.out)}")
    if not (args.copy or args.out):
        ui.say(text)
    return 3 if failed else 0
