import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from .model import TARGET


def group(results):
    out = {}
    for kind, entry in results:
        out.setdefault(TARGET[kind], []).append(entry)
    return out


def render(results, compact=False):
    data = group(results)
    if compact:
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(data, ensure_ascii=False, indent=2)


def clipboard_tool():
    for cmd in (["termux-clipboard-set"], ["wl-copy"], ["xclip", "-selection", "clipboard"],
                ["xsel", "--clipboard", "--input"], ["pbcopy"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def copy(text):
    cmd = clipboard_tool()
    if not cmd:
        return False
    try:
        subprocess.run(cmd, input=text.encode("utf-8"), check=True, timeout=15)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def default_filename():
    return f"medialookup_{datetime.now():%Y%m%d_%H%M%S}.json"


def save(text, path=None):
    path = Path(path or default_filename()).expanduser()
    path.write_text(text + "\n", encoding="utf-8")
    return path.resolve()


def session_path():
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "medialookup" / "last_session.json"


def autosave(results):
    try:
        p = session_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def load_last():
    try:
        return [tuple(x) for x in json.loads(session_path().read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        return []
