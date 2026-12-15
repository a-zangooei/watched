"""Settings and API-key storage.

File: ~/.config/medialookup/config.json (override with MEDIALOOKUP_CONFIG), mode 600.
Environment variables (TMDB_KEY, TVDB_KEY, OMDB_KEY) override keys stored in the file.
"""
import json
import os
from pathlib import Path

DEFAULT_ORDER = ["tmdb", "anilist", "tvdb", "omdb", "wikidata"]


class ConfigError(Exception):
    pass


def default_path():
    if os.environ.get("MEDIALOOKUP_CONFIG"):
        return Path(os.environ["MEDIALOOKUP_CONFIG"])
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "medialookup" / "config.json"


class Config:
    def __init__(self, path=None, env=None):
        self.path = Path(path) if path else default_path()
        self.env = os.environ if env is None else env
        self.data = self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigError(f"Cannot read {self.path}: {e}. Fix or delete the file.") from None
        return data if isinstance(data, dict) else {}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
            f.write("\n")
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _section(self, name, create=False):
        providers = self.data.setdefault("providers", {}) if create else self.data.get("providers", {})
        return providers.setdefault(name, {}) if create else providers.get(name, {})

    # --- enabled / priority
    def is_enabled(self, name):
        return bool(self._section(name).get("enabled", True))

    def set_enabled(self, name, value):
        self._section(name, True)["enabled"] = bool(value)

    @property
    def priority(self):
        saved = [n for n in self.data.get("priority", []) if n in DEFAULT_ORDER]
        return saved + [n for n in DEFAULT_ORDER if n not in saved]

    def set_priority(self, order):
        self.data["priority"] = list(order)

    # --- keys and options
    def key(self, name, env_var=None):
        """Returns (value, source) where source is 'env', 'file' or None."""
        if env_var and self.env.get(env_var):
            return self.env[env_var].strip(), "env"
        value = self._section(name).get("key")
        return (value, "file") if value else (None, None)

    def set_key(self, name, value):
        self._section(name, True)["key"] = value.strip()

    def clear_key(self, name):
        self._section(name, True).pop("key", None)

    def option(self, name, opt):
        return self._section(name).get(opt)

    def set_option(self, name, opt, value):
        sec = self._section(name, True)
        if value:
            sec[opt] = value
        else:
            sec.pop(opt, None)
