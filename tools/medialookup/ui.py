"""Small terminal UI helpers. All text is plain English."""
import getpass


class UI:
    def __init__(self, input_fn=input, print_fn=print, secret_fn=getpass.getpass, auto=False, pick=None):
        self._input, self._print, self._secret = input_fn, print_fn, secret_fn
        self.auto, self.pick = auto, pick

    def say(self, text=""):
        self._print(text)

    def warn(self, text):
        self._print(f"! {text}")

    def _read(self, prompt):
        try:
            return self._input(prompt).strip()
        except EOFError:
            return None

    def ask(self, prompt, default=""):
        if self.auto:
            return default
        hint = f" [{default}]" if default else ""
        answer = self._read(f"{prompt}{hint}: ")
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

    def menu(self, title, items):
        """items: list of (key, label). Returns the chosen key; EOF returns '0'."""
        keys = {k.lower(): k for k, _ in items}
        self._print(f"\n== {title} ==")
        for key, label in items:
            self._print(f"  {key}. {label}")
        while True:
            answer = self._read("> ")
            if answer is None:
                return "0"
            if answer.lower() in keys:
                return keys[answer.lower()]
            self._print("Invalid choice.")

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
        self._print(f"\n{title}")
        for i, label in enumerate(labels, 1):
            self._print(f"  {i}. {label}")
        if skip_label:
            self._print(f"  0. {skip_label}")
        while True:
            answer = self._read(f"Number [{default}]: ")
            if answer is None:
                return default - 1
            answer = answer or str(default)
            if answer == "0" and skip_label:
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(labels):
                return int(answer) - 1
            self._print("Invalid number.")
