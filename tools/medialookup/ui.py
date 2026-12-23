"""Small terminal UI helpers. All text is plain English; colors only on a real terminal."""
import getpass
import os
import shutil
import sys
import textwrap

CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "cyan": "36"}


class Quit(Exception):
    """The user typed q: leave the whole program."""


class Selector:
    """Cursor/selection logic of a list picker, independent of the screen (so it can be tested)."""

    def __init__(self, labels, multi=False, checked=(), cursor=0, allow_empty=False):
        self.labels, self.multi, self.allow_empty = list(labels), multi, allow_empty
        self.checked = set(checked)
        self.cursor = max(0, min(cursor, len(self.labels) - 1))
        self.top = 0

    def scroll(self, rows):
        if self.cursor < self.top:
            self.top = self.cursor
        elif self.cursor >= self.top + rows:
            self.top = self.cursor - rows + 1
        return self.top

    def key(self, name, rows=10):
        """Apply a key name. Returns None, or 'done' / 'back' / 'quit'."""
        n = len(self.labels)
        moves = {"up": -1, "down": 1, "pgup": -rows, "pgdn": rows}
        if name in moves:
            self.cursor = max(0, min(n - 1, self.cursor + moves[name]))
        elif name == "home":
            self.cursor = 0
        elif name == "end":
            self.cursor = n - 1
        elif name == "toggle":
            if not self.multi:
                return "done"
            self.checked ^= {self.cursor}
        elif name == "all" and self.multi:
            self.checked = set(range(n))
        elif name == "none" and self.multi:
            self.checked = set()
        elif name == "enter":
            return "done"
        elif name in ("back", "quit"):
            return name
        return None

    def result(self):
        if not self.multi:
            return [self.cursor]
        if not self.checked and not self.allow_empty:
            return [self.cursor]  # Enter on a list with nothing ticked picks the highlighted item
        return sorted(self.checked)


def parse_selection(text, n):
    """'1,3', '2-4', 'all' -> sorted 0-based indices; None when invalid; [] for 'none'."""
    text = (text or "").strip().lower()
    if text == "all":
        return list(range(n))
    if text == "none":
        return []
    out = set()
    for part in text.replace(" ", ",").split(","):
        if not part:
            continue
        a, _, b = part.partition("-")
        if not (a.isdigit() and (not _ or b.isdigit())):
            return None
        lo, hi = int(a), int(b or a)
        if not 1 <= lo <= hi <= n:
            return None
        out.update(range(lo - 1, hi))
    return sorted(out) or None


def _utf8():
    return (getattr(sys.stdout, "encoding", "") or "").lower().replace("-", "") == "utf8"


class UI:
    def __init__(self, input_fn=input, print_fn=print, secret_fn=getpass.getpass, auto=False, pick=None, color=None,
                 plain=False):
        self._input, self._print, self._secret = input_fn, print_fn, secret_fn
        self.auto = auto
        self.pick = [pick] if isinstance(pick, int) else (list(pick) if pick else None)
        self.plain = plain
        if color is None:  # colors only for the real terminal, never in pipes, tests or with NO_COLOR
            color = print_fn is print and sys.stdout.isatty() and not os.environ.get("NO_COLOR")
        self.color = bool(color)
        self.unicode = print_fn is not print or _utf8()

    # ---- output
    @property
    def width(self):
        return max(36, min(shutil.get_terminal_size((60, 24)).columns, 78))

    def style(self, text, *names):
        if not self.color or not names:
            return text
        return f"\033[{';'.join(CODES[n] for n in names)}m{text}\033[0m"

    def say(self, text=""):
        self._print(text)

    def warn(self, text):
        self._print(self.style(f"! {text}", "yellow"))

    def heading(self, title, sub=""):
        rule = ("─" if self.unicode else "-") * self.width
        self._print("")
        self._print(self.style(rule, "dim"))
        self._print(self.style(title, "bold", "cyan") + (self.style(f"  {sub}", "dim") if sub else ""))
        self._print(self.style(rule, "dim"))

    def hint(self, text):
        self._print(self.style(text, "dim"))

    def wrap(self, text, indent=4):
        pad = " " * indent
        for line in textwrap.wrap(text, self.width - indent) or [""]:
            self._print(self.style(pad + line, "dim"))

    def table(self, headers, rows, styles=None):
        """Aligned columns. rows: lists of strings. styles: optional list (per row) of lists of style names."""
        cols = len(headers)
        widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(str(h))
                  for i, h in enumerate(headers)]
        # shrink the widest column so the table fits the screen
        spare = self.width - (sum(widths) + 2 * (cols - 1) + 1)
        if spare < 0:
            j = widths.index(max(widths))
            widths[j] = max(8, widths[j] + spare)

        def fit(text, w):
            text = str(text)
            return text if len(text) <= w else text[:max(1, w - 1)] + ("…" if self.unicode else "~")

        self._print(" " + self.style("  ".join(fit(h, widths[i]).ljust(widths[i]) for i, h in enumerate(headers)), "bold"))
        for n, r in enumerate(rows):
            cells = []
            for i, c in enumerate(r):
                cell = fit(c, widths[i]).ljust(widths[i])
                st = (styles[n][i] if styles and styles[n] and styles[n][i] else None)
                cells.append(self.style(cell, *st) if st else cell)
            self._print(" " + "  ".join(cells))

    # ---- full-screen picker (arrow keys, space); numbered prompts are the fallback
    def interactive(self):
        if self.auto or self.plain or os.environ.get("MEDIALOOKUP_PLAIN"):
            return False
        if self._input is not input or self._print is not print:
            return False
        try:
            import curses  # noqa: F401
            return sys.stdin.isatty() and sys.stdout.isatty() and bool(os.environ.get("TERM"))
        except ImportError:
            return False

    def _pick_screen(self, title, labels, multi=False, checked=(), cursor=0, allow_empty=False, jump=None):
        """Returns ('done', [indices]) or ('back', None). Raises Quit on q."""
        import curses
        os.environ.setdefault("ESCDELAY", "25")
        jump = jump or {}
        names = {curses.KEY_UP: "up", curses.KEY_DOWN: "down", curses.KEY_PPAGE: "pgup", curses.KEY_NPAGE: "pgdn",
                 curses.KEY_HOME: "home", curses.KEY_END: "end", curses.KEY_ENTER: "enter", 10: "enter", 13: "enter",
                 27: "back", ord("k"): "up", ord("j"): "down", ord(" "): "toggle", ord("a"): "all",
                 ord("n"): "none", ord("b"): "back", ord("q"): "quit", ord("g"): "home", ord("G"): "end"}
        sel = Selector(labels, multi, checked, cursor, allow_empty)

        def run(scr):
            try:
                curses.curs_set(0)
            except curses.error:
                pass
            scr.keypad(True)
            try:
                curses.use_default_colors()
                curses.init_pair(1, curses.COLOR_GREEN, -1)
                curses.init_pair(2, curses.COLOR_CYAN, -1)
            except curses.error:
                pass
            help_text = ("up/down move  space tick  a all  n none  enter OK  b back  q quit" if multi
                         else "up/down move  enter choose  b back  q quit")

            def put(y, text, attr=0):
                h, w = scr.getmaxyx()
                try:
                    scr.addnstr(y, 0, text, max(0, w - 1), attr)
                except curses.error:
                    pass

            while True:
                scr.erase()
                h, w = scr.getmaxyx()
                rows = max(3, h - 4)
                top = sel.scroll(rows)
                put(0, title, curses.A_BOLD | curses.color_pair(2))
                put(1, ("-" * (w - 1)), curses.A_DIM)
                for row, i in enumerate(range(top, min(len(labels), top + rows))):
                    mark = ("[x] " if i in sel.checked else "[ ] ") if multi else ""
                    attr = curses.A_REVERSE if i == sel.cursor else (
                        curses.color_pair(1) | curses.A_BOLD if i in sel.checked else 0)
                    put(2 + row, f" {mark}{labels[i]}".ljust(w - 1), attr)
                count = f"{sel.cursor + 1}/{len(labels)}" + (f"  ticked: {len(sel.checked)}" if multi else "")
                put(h - 2, count, curses.A_DIM)
                put(h - 1, help_text, curses.A_DIM)
                scr.refresh()
                ch = scr.getch()
                if ch == curses.KEY_RESIZE:
                    continue
                if 0 <= ch < 256 and chr(ch) in jump and not multi:
                    sel.cursor = jump[chr(ch)]
                    return "done", sel.result()
                name = names.get(ch)
                action = sel.key(name, rows) if name else None
                if action == "done":
                    return "done", sel.result()
                if action == "back":
                    return "back", None
                if action == "quit":
                    raise Quit()

        return curses.wrapper(run)

    def choose_many(self, title, labels, checked=None, skip_label="Cancel", allow_empty=False):
        """Pick several. Returns a list of 0-based indices, or None when cancelled."""
        if not labels:
            return None
        if self.auto:
            picks = self.pick or [1]
            self.pick = None
            out = sorted({max(0, min(p - 1, len(labels) - 1)) for p in picks})
            if len(labels) > 1:
                self._print(f"{title}: auto-selected {', '.join(repr(labels[i]) for i in out)}")
            return out
        if self.interactive():
            how, res = self._pick_screen(title, labels, True, checked or (), 0, allow_empty)
            if how == "back":
                return None
            self.say(self.style(title, "bold") + ": " + ", ".join(labels[i] for i in res))
            return res
        self._print("\n" + self.style(title, "bold"))
        for i, label in enumerate(labels, 1):
            tick = "[x]" if checked and i - 1 in checked else "[ ]"
            self._print(f" {self.style(f'{i:>2}', 'bold', 'green')}  {tick} {label}")
        self._print(f" {self.style(' 0', 'bold', 'yellow')}  {skip_label}")
        self.hint("   e.g.  1,3   2-4   all   (b = back)")
        default = "1" if not checked else ",".join(str(i + 1) for i in sorted(checked))
        while True:
            answer = self._read(f"Numbers [{default}]: ")
            if answer is None:
                return None
            self._nav(answer)
            if answer.lower() in ("0", "b"):
                return None
            picked = parse_selection(answer or default, len(labels))
            if picked is not None and (picked or allow_empty):
                return picked
            self._print(self.style("Invalid selection. Use numbers like 1,3 or 2-4 or all.", "yellow"))

    # ---- input
    def _read(self, prompt):
        try:
            return self._input(prompt).strip()
        except EOFError:
            return None

    def _nav(self, answer):
        """q anywhere leaves the program."""
        if answer and answer.lower() == "q":
            raise Quit()

    def ask(self, prompt, default=""):
        if self.auto:
            return default
        hint = f" [{default}]" if default else ""
        answer = self._read(f"{prompt}{hint}: ")
        self._nav(answer)
        return default if answer in (None, "") else answer

    def secret(self, prompt):
        try:
            return self._secret(f"{prompt}: ").strip()
        except EOFError:
            return ""

    def confirm(self, prompt, default=True):
        if self.auto:
            return default
        hint = "Y/n" if default else "y/N"
        while True:
            answer = self._read(f"{prompt} [{hint}]: ")
            if answer in (None, ""):
                return default
            if answer.lower() in ("y", "yes"):
                return True
            if answer.lower() in ("n", "no"):
                return False

    def menu(self, title, items, crumb=""):
        """items: list of (key, label). Returns the chosen key; EOF and b return '0'; q quits."""
        keys = {k.lower(): k for k, _ in items}
        if self.interactive():
            how, res = self._pick_screen(title + (f"   {crumb}" if crumb else ""),
                                         [f"{k}. {label}" for k, label in items],
                                         jump={k.lower(): i for i, (k, _) in enumerate(items) if len(k) == 1})
            return "0" if how == "back" and "0" in keys else (items[res[0]][0] if how == "done" else "0")
        self.heading(title, crumb)
        for key, label in items:
            shown = self.style(f"{key:>2}", "bold", "green" if key != "0" else "yellow")
            self._print(f" {shown}  {label}")
        self.hint("   number = choose  ·  b = back  ·  q = quit")
        while True:
            answer = self._read("> ")
            if answer is None:
                return "0"
            self._nav(answer)
            if answer.lower() in keys:
                return keys[answer.lower()]
            if answer.lower() == "b" and "0" in keys:
                return "0"
            self._print(self.style("Invalid choice.", "yellow"))

    def choose(self, title, labels, skip_label=None, default=1):
        """Pick one of `labels`. Returns a 0-based index, or None when skipped."""
        if not labels:
            return None
        if self.auto or len(labels) == 1 and skip_label is None:
            index = (self.pick[0] - 1) if self.pick else (default - 1)
            self.pick = None  # --pick only applies to the first choice (the result list)
            index = max(0, min(index, len(labels) - 1))
            if len(labels) > 1:
                self._print(f"{title}: auto-selected '{labels[index]}'")
            return index
        if self.interactive():
            jump = {str(i + 1): i for i in range(len(labels))} if len(labels) < 10 else {}
            how, res = self._pick_screen(title, labels, False, (), default - 1, jump=jump)
            if how == "back":
                return None if skip_label else default - 1
            return res[0]
        self._print("\n" + self.style(title, "bold"))
        for i, label in enumerate(labels, 1):
            self._print(f" {self.style(f'{i:>2}', 'bold', 'green')}  {label}")
        if skip_label:
            self._print(f" {self.style(' 0', 'bold', 'yellow')}  {skip_label}")
        while True:
            answer = self._read(f"Number [{default}]: ")
            if answer is None:
                return default - 1
            self._nav(answer)
            if answer.lower() == "b" and skip_label:
                return None
            answer = answer or str(default)
            if answer == "0" and skip_label:
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(labels):
                return int(answer) - 1
            self._print(self.style("Invalid number.", "yellow"))
