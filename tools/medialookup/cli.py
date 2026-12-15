import argparse
import sys

from . import __version__, output
from . import providers as prov
from .config import Config, ConfigError
from .menus import lookup, main_menu, providers_menu
from .resolve import Context
from .ui import UI


def build_parser():
    ap = argparse.ArgumentParser(
        prog="medialookup",
        description="Look up movie/series/anime IDs and metadata by title or IMDb ID. "
                    "Run without arguments for the interactive menu.")
    ap.add_argument("query", nargs="?", help="title, IMDb ID (tt0816692) or IMDb URL")
    ap.add_argument("--type", choices=["auto", "movie", "series", "anime"], default="auto")
    ap.add_argument("--year", type=int, help="release year, helps to pick the right title")
    ap.add_argument("--pick", type=int, metavar="N", help="non-interactive: choose result number N")
    ap.add_argument("--seasons", help="anime: main | all | 1,2,4 (default: ask, or main when non-interactive)")
    ap.add_argument("--copy", action="store_true", help="copy the JSON to the clipboard")
    ap.add_argument("--out", metavar="FILE", help="save the JSON to FILE")
    ap.add_argument("--compact", action="store_true", help="single-line JSON")
    ap.add_argument("--providers", action="store_true", help="open provider and API key settings")
    ap.add_argument("--version", action="version", version=f"medialookup {__version__}")
    return ap


def main(argv=None, ui=None):
    args = build_parser().parse_args(argv)
    try:
        cfg = Config()
    except ConfigError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    reg = prov.build(cfg)
    one_shot = bool(args.query)
    ui = ui or UI(auto=one_shot and (args.pick is not None or not sys.stdin.isatty()), pick=args.pick)

    if args.providers:
        providers_menu(ui, cfg, reg)
        return 0
    if not one_shot:
        main_menu(ui, cfg, reg)
        return 0

    ctx = Context(cfg, reg, ui, seasons=args.seasons)
    found = lookup(ui, ctx, args.query, args.type, args.year)
    if not found:
        return 1
    text = output.render([found], args.compact)
    if args.copy:
        ui.say("Copied to clipboard." if output.copy(text) else "No clipboard tool found.")
    if args.out:
        ui.say(f"Saved: {output.save(text, args.out)}")
    if not (args.copy or args.out):
        ui.say(text)
    return 0
