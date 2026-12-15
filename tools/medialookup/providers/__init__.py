from .anilist import Anilist
from .omdb import Omdb
from .tmdb import Tmdb
from .tvdb import Tvdb

CLASSES = {"tmdb": Tmdb, "anilist": Anilist, "tvdb": Tvdb, "omdb": Omdb}


def build(cfg):
    return {name: cls(cfg) for name, cls in CLASSES.items()}


def ordered(cfg, registry, capability=None, ready_only=True):
    out = []
    for name in cfg.priority:
        p = registry[name]
        if ready_only and not p.ready():
            continue
        if capability and capability not in p.capabilities:
            continue
        out.append(p)
    return out
