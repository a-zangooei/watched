"""Small terminal UI helpers. All text is plain English; colors only on a real terminal."""
import getpass
import os
import shutil
import sys
import textwrap

CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "cyan": "36"}


class Quit(Exception):
    """The user typed q: leave the whole program."""


def _utf8():
    return (getattr(sys.stdout, "encoding", "") or "").lower().replace("-", "") == "utf8"


class UI:
    def __init__(self, input_fn=input, print_fn=print, secret_fn=getpass.getpass, auto=False, pick=None, color=None):
        self._input, self._print, self._secret = input_fn, print_fn, secret_fn
        self.auto, self.pick = auto, pick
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
            index = (self.pick - 1) if self.pick else (default - 1)
            self.pick = None  # --pick only applies to the first choice (the result list)
            index = max(0, min(index, len(labels) - 1))
            if len(labels) > 1:
                self._print(f"{title}: auto-selected '{labels[index]}'")
            return index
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
