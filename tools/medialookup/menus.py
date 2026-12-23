"""Interactive provider management and the main menu."""
from . import output
from . import providers as prov
from .config import ConfigError
from .resolve import Context, gather_candidates, make_entry
from .util import mask, split_imdb_ids

PROVIDER_MENU = [
    ("1", "Set or replace an API key"),
    ("2", "Remove an API key"),
    ("3", "Enable / disable a provider"),
    ("4", "Change priority order"),
    ("5", "Test connections"),
    ("6", "Where to get API keys"),
    ("0", "Back"),
]


def show_providers(ui, cfg, reg):
    ui.say("")
    rows, styles = [], []
    dot = "●" if ui.unicode else "*"
    for i, name in enumerate(cfg.priority, 1):
        p = reg[name]
        if p.needs_key:
            value, source = cfg.key(name, p.env_var)
            key = f"{mask(value)} ({source})" if value else "not set"
        else:
            key = "not needed"
        status = p.status()
        color = {"ready": "green", "disabled": "dim", "no key": "red"}.get(status, "yellow")
        rows.append([str(i), name, f"{dot} {status}", key])
        styles.append([None, ("bold",), (color,), None])
    ui.table(["#", "Provider", "Status", "API key"], rows, styles)
    ui.say("")
    ui.hint("What each one gives:")
    for name in cfg.priority:
        ui.wrap(f"{name}: {reg[name].label}", 3)


def _pick_provider(ui, cfg, reg, title, only=None):
    names = [n for n in cfg.priority if only is None or only(reg[n])]
    if not names:
        ui.say("Nothing to choose from.")
        return None
    i = ui.choose(title, [f"{n} - {reg[n].status()}" for n in names], skip_label="Cancel")
    return None if i is None else names[i]


def providers_menu(ui, cfg, reg):
    while True:
        show_providers(ui, cfg, reg)
        choice = ui.menu("Providers and API keys", PROVIDER_MENU, "main > providers")
        if choice == "0":
            return
        if choice == "1":
            name = _pick_provider(ui, cfg, reg, "Set key for which provider?", lambda p: p.needs_key)
            if name:
                value = ui.secret(f"Paste the {name} key (input is hidden, empty = cancel)")
                if value:
                    cfg.set_key(name, value)
                    for opt in reg[name].options:
                        cfg.set_option(name, opt, ui.ask(f"Optional {opt} for {name} (Enter to skip)", ""))
                    cfg.save()
                    ui.say(f"Saved key for {name} to {cfg.path}")
        elif choice == "2":
            name = _pick_provider(ui, cfg, reg, "Remove key of which provider?", lambda p: p.needs_key)
            if name:
                cfg.clear_key(name)
                cfg.save()
                ui.say(f"Removed stored key for {name}.")
        elif choice == "3":
            name = _pick_provider(ui, cfg, reg, "Toggle which provider?")
            if name:
                cfg.set_enabled(name, not cfg.is_enabled(name))
                cfg.save()
                ui.say(f"{name} is now {'enabled' if cfg.is_enabled(name) else 'disabled'}.")
        elif choice == "4":
            name = _pick_provider(ui, cfg, reg, "Move which provider?")
            if name:
                order = cfg.priority
                pos = ui.ask(f"New position for {name} (1-{len(order)})", "1")
                if pos.isdigit() and 1 <= int(pos) <= len(order):
                    order.remove(name)
                    order.insert(int(pos) - 1, name)
                    cfg.set_priority(order)
                    cfg.save()
        elif choice == "5":
            test_connections(ui, cfg, reg)
        elif choice == "6":
            for name in cfg.priority:
                p = reg[name]
                ui.say(f"  {name}: {p.key_url or 'no key needed'}")


def test_connections(ui, cfg, reg):
    """Test all ready providers at once (max 8 s each) and report the time and the reason of a failure."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    from . import net

    names = [n for n in cfg.priority if reg[n].ready()]
    for n in cfg.priority:
        if n not in names:
            ui.say(f"  {n}: skipped ({reg[n].status()})")
    if not names:
        return
    ui.say(f"Testing {len(names)} provider(s) at the same time, up to 8 seconds each (Ctrl-C cancels)...")

    def run(name):
        start = time.monotonic()
        try:
            return name, True, reg[name].test(), time.monotonic() - start
        except Exception as e:
            return name, False, str(e), time.monotonic() - start

    net.QUICK["on"] = True
    pool = ThreadPoolExecutor(max_workers=len(names))
    try:
        results = {r[0]: r for r in pool.map(run, names)}
    except KeyboardInterrupt:
        ui.say("Cancelled.")
        pool.shutdown(wait=False, cancel_futures=True)
        return
    finally:
        net.QUICK["on"] = False
    pool.shutdown(wait=False)
    for n in names:
        _, ok, msg, secs = results[n]
        ui.say(f"  {n}: {msg} ({secs:.1f}s)" if ok else f"  {n}: FAILED ({secs:.1f}s) - {msg}")
    bad = [n for n in names if not results[n][1]]
    if bad:
        ui.say(f"{len(bad)} of {len(names)} failed. Providers that fail are skipped during lookups.")


MAIN_MENU = [
    ("1", "Look up by title"),
    ("2", "Look up by IMDb ID (tt1234567 or an IMDb URL)"),
    ("3", "Batch: many IMDb IDs separated by commas"),
    ("4", "Results (view, copy, save, remove)"),
    ("5", "Providers and API keys"),
    ("0", "Quit"),
]
RESULTS_MENU = [
    ("1", "Print JSON"),
    ("2", "Copy JSON to clipboard"),
    ("3", "Save JSON to a file"),
    ("4", "Remove one result"),
    ("5", "Clear all"),
    ("0", "Back"),
]


def ask_user_fields(ui):
    """Optional personal fields. Nothing is guessed: empty means unset."""
    if not ui.confirm("Add rating / status / watched date / note?", default=False):
        return {}
    user = {}
    rating = ui.ask("Rating 1-10 (Enter to skip)", "")
    if rating.replace(".", "", 1).isdigit() and 1 <= float(rating) <= 10:
        user["my_rating"] = int(float(rating)) if float(rating).is_integer() else float(rating)
    status = ui.ask("Status: completed / watching / on_hold / dropped", "completed")
    if status in ("completed", "watching", "on_hold", "dropped"):
        user["status"] = status
    user["watched_at"] = ui.ask("Watched date YYYY, YYYY-MM or YYYY-MM-DD (Enter to skip)", "")
    user["note"] = ui.ask("Note (Enter to skip)", "")
    return user


def lookup(ui, ctx, query, kind="auto", year=None, results=None):
    cands = gather_candidates(ctx, query, kind, year)
    if not cands:
        ui.say("No results. Check the title, enabled providers and API keys.")
        return None
    i = ui.choose(f"Results for '{query}':", [c.label() for c in cands], skip_label="Cancel")
    if i is None:
        return None
    user = {} if ui.auto else ask_user_fields(ui)
    entry, missing = make_entry(ctx, cands[i], user)
    if not entry:
        return None
    kind = ctx.last_kind or cands[i].kind
    ui.say(f"\nFound: {entry['title_en']} ({entry['year']}) -> {kind}"
           + (f"   [missing ids: {', '.join(missing)}]" if missing else ""))
    return kind, entry


def batch_lookup(ui, ctx, text):
    """Look up many IMDb ids without questions (first match, main anime seasons).
    Returns (results, failed_ids)."""
    ids = split_imdb_ids(text)
    results, failed = [], []
    was_auto, was_seasons = ui.auto, ctx.seasons
    ui.auto = True
    ctx.seasons = ctx.seasons or "main"
    try:
        for n, imdb in enumerate(ids, 1):
            ui.say(f"[{n}/{len(ids)}] {imdb}")
            try:
                found = lookup(ui, ctx, imdb)
            except Exception as e:  # one bad id must not stop the batch
                ui.warn(str(e))
                found = None
            if found:
                results.append(found)
            else:
                failed.append(imdb)
    finally:
        ui.auto, ctx.seasons = was_auto, was_seasons
    ui.say(f"\nBatch done: {len(results)} found, {len(failed)} failed" + (f" ({', '.join(failed)})" if failed else ""))
    return results, failed


def show_results(ui, results):
    if not results:
        ui.say("\nNo results yet.")
        return
    ui.say("")
    ui.table(["#", "Type", "Title", "Year"],
             [[str(i), kind, e["title_en"], str(e["year"] or "")] for i, (kind, e) in enumerate(results, 1)])


def results_menu(ui, results):
    while True:
        show_results(ui, results)
        choice = ui.menu(f"Results ({len(results)})", RESULTS_MENU, "main > results")
        if choice == "0":
            return
        if not results and choice in "123":
            continue
        if choice == "1":
            ui.say(output.render(results))
        elif choice == "2":
            if output.copy(output.render(results)):
                ui.say("Copied to clipboard.")
            else:
                ui.say("No clipboard tool found (Termux: pkg install termux-api). Use Print or Save instead.")
        elif choice == "3":
            path = ui.ask("File name", output.default_filename())
            ui.say(f"Saved: {output.save(output.render(results), path)}")
        elif choice == "4" and results:
            i = ui.choose("Remove which?", [f"{e['title_en']} ({e['year']})" for _, e in results], skip_label="Cancel")
            if i is not None:
                results.pop(i)
                output.autosave(results)
        elif choice == "5" and ui.confirm("Clear all results?", default=False):
            results.clear()
            output.autosave(results)


def main_menu(ui, cfg, reg):
    results = []
    last = output.load_last()
    if last and ui.confirm(f"Restore {len(last)} result(s) from the last session?", default=True):
        results = last
    ctx = Context(cfg, reg, ui)
    while True:
        if not any(p.ready() for p in reg.values()):
            ui.warn("No provider is ready. Open 'Providers and API keys' first.")
        status = "  ".join(f"{n} {'●' if ui.unicode else '*'}" if reg[n].ready() else f"{n} -" for n in cfg.priority)
        ui.say("\n" + ui.style("Providers: ", "dim") + status)
        choice = ui.menu(f"medialookup  ·  {len(results)} result(s) this session", MAIN_MENU)
        if choice == "0":
            if results:
                ui.say("Tip: use Results > Copy or Save before leaving; the last session is also restorable.")
            return results
        if choice in ("1", "2"):
            query = ui.ask("Title" if choice == "1" else "IMDb ID or URL", "")
            if not query:
                continue
            kind, year = "auto", None
            if choice == "1":
                k = ui.choose("Type:", ["Any (auto)", "Movie", "Series", "Anime / donghua"], default=1)
                kind = ["auto", "movie", "series", "anime"][k]
                y = ui.ask("Year (optional)", "")
                year = int(y) if y.isdigit() else None
            try:
                found = lookup(ui, ctx, query, kind, year)
            except KeyboardInterrupt:
                ui.warn("Cancelled.")
                found = None
            except Exception as e:
                ui.warn(str(e))
                found = None
            if found:
                results.append(found)
                output.autosave(results)
                ui.say(f"Added. {len(results)} result(s) in this session.")
        elif choice == "3":
            text = ui.ask("IMDb IDs (comma-separated)", "")
            if split_imdb_ids(text):
                added, _ = batch_lookup(ui, ctx, text)
                results.extend(added)
                output.autosave(results)
            elif text:
                ui.warn("No IMDb IDs found in that text.")
        elif choice == "4":
            results_menu(ui, results)
        elif choice == "5":
            providers_menu(ui, cfg, reg)
