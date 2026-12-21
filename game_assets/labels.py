"""Labels the user's agent gave to art after looking at it, for every project on this computer.
A label on a pack counts for everything in it that can have one; a label on one asset wins over its pack's."""
import json
from dataclasses import replace

from . import LABELS, net

PICTURES = ("sprite", "tileset", "background", "ui", "texture", "font")  # a font can be a picture of letters
FONT_EXT = ("ttf", "otf")
# A narrower kind: one of the kinds that its words single out. An effect is still a sprite or a texture, a voice still a sound,
# an animation still a model (a file of clips for characters with its skeleton).
NARROW = {"effect": ("sprite", "texture"), "voice": ("audio",), "animation": ("model",)}
LABEL_KINDS = (*PICTURES, "effect")  # what asset_label can call a picture
MODEL_LABEL_KINDS = ("model", "animation")  # and a model


def load():
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}


def save(ids, changes):
    """An empty change removes the labels."""
    with net.locked(LABELS):
        known = load()
        for i in ids:
            known[i] = known.get(i, {}) | changes if changes else {}
        net.write_atomic(LABELS, (json.dumps({i: known[i] for i in sorted(known) if known[i]}, indent=2, ensure_ascii=False) + "\n").encode())


def is_picture(asset):
    """Its file does not say which kind it is, unlike that of a model, a sound or a real font."""
    return asset.kind in PICTURES and not set(FONT_EXT) & set(asset.formats)


def apply(asset, known):
    """The asset with its labels, which are no guess any more."""
    parts = asset.id.split(":")
    pack = {}
    for n in range(1, len(parts)):
        pack |= known.get(":".join(parts[:n]), {})
    pack_tile = pack.pop("tile_px", 0)  # like the size a pack states, it is only for its tilesets
    if is_picture(asset):
        pack = {k: v for k, v in pack.items() if not (k == "kind" and v in MODEL_LABEL_KINDS)}
        guessed = asset.guessed - pack.keys()
    else:  # the agent may have looked at the pack's pictures only, so for a model its look is a guess; "these are animations" is not
        kind = {"kind": pack["kind"]} if asset.kind == "model" and pack.get("kind") in MODEL_LABEL_KINDS else {}
        pack = {k: v for k, v in pack.items() if k == "look" and asset.kind in ("model", "hdri")}
        guessed = (asset.guessed | pack.keys()) - kind.keys()
        pack |= kind
    own = known.get(asset.id, {})
    got = replace(asset, **pack | own, guessed=guessed - own.keys())
    if (pack | own).get("kind"):  # a kind the agent saw is no guess: an effect, or a picture that is not one
        bases = NARROW.get(got.kind)
        got = replace(got, kind=asset.kind if asset.kind in bases else bases[0], narrow=got.kind) if bases else replace(got, narrow="")
    if got.kind == "tileset" and "tile_px" not in own and (pack_tile or not got.tile_px):
        got = replace(got, tile_px=pack_tile or got.pack_tile_px, guessed=got.guessed - ({"tile_px"} if pack_tile else set()))
    return got
