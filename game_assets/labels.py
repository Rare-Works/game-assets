"""Labels the user's agent gave to art after looking at it, for every project on this computer.
A label on a pack counts for everything in it that can have one; a label on one asset wins over its pack's."""
import json
from dataclasses import replace

from . import LABELS, net

PICTURES = ("sprite", "tileset", "background", "ui", "texture", "font")  # the kinds a file name can get wrong; a font can be a picture of letters


def load():
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}


def save(ids, changes):
    """An empty change removes the labels."""
    with net.locked(LABELS):
        known = load()
        for i in ids:
            known[i] = known.get(i, {}) | changes if changes else {}
        net.write_atomic(LABELS, (json.dumps({i: known[i] for i in sorted(known) if known[i]}, indent=2, ensure_ascii=False) + "\n").encode())


def apply(asset, known):
    """The asset with its labels, which are no guess any more."""
    parts = asset.id.split(":")
    pack = {}
    for n in range(1, len(parts)):
        pack |= known.get(":".join(parts[:n]), {})
    if asset.kind in PICTURES and asset.kind != "font":
        guessed = asset.guessed - pack.keys()
    else:  # the agent may have looked at the pack's pictures only, so for a model its look is a guess
        pack = {k: v for k, v in pack.items() if k == "look" and asset.kind in ("model", "hdri")}
        guessed = asset.guessed | pack.keys()
    own = known.get(asset.id, {})
    return replace(asset, **pack | own, guessed=guessed - own.keys())
