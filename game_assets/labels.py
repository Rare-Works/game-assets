"""Labels the user's agent gave to art after looking at it, for every project on this computer.
A label on a pack counts for its pictures, and its look for the models too; a label on one asset wins over its pack's."""
import json
from dataclasses import replace

from . import LABELS, net

FIELDS = ("kind", "look", "view", "tile_px")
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
    from_pack = () if asset.kind in ("audio", "font") else ("look",) if asset.kind in ("model", "hdri") else FIELDS
    parts = asset.id.split(":")
    found = {}
    for n in range(1, len(parts)):
        found |= {k: v for k, v in known.get(":".join(parts[:n]), {}).items() if k in from_pack}
    found |= known.get(asset.id, {})
    if asset.kind not in PICTURES:
        found.pop("kind", None)
    return replace(asset, **found, guessed=asset.guessed - found.keys()) if found else asset
