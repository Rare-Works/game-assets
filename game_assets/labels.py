"""Labels the user's agent gave to art after looking at it, for every project on this computer, and the shared labels
everyone's agents gave and the repo's reviewers merged (game_assets/labels/<source>.json, read from the repo once a day).
A label on a pack counts for everything in it that can have one; a label on one asset wins over its pack's; the user's own win over shared ones."""
import json
import re
import time
from dataclasses import replace
from pathlib import Path

from . import LABELS, AssetError, choices, net

PICTURES = ("sprite", "tileset", "background", "ui", "texture", "font")  # a font can be a picture of letters
FONT_EXT = ("ttf", "otf")
# A narrower kind: one of the kinds that its words single out. An effect is still a sprite or a texture, a voice still a sound,
# an animation still a model (a file of clips for characters with its skeleton).
NARROW = {"effect": ("sprite", "texture"), "voice": ("audio",), "animation": ("model",)}
LABEL_KINDS = (*PICTURES, "effect")  # what asset_label can call a picture
MODEL_LABEL_KINDS = ("model", "animation")  # and a model
FIELDS = ("look", "view", "kind", "tile_px")

SHARED = Path(__file__).parent / "labels"  # the copy that comes with the package, used when the repo can't be reached
SHARED_URL = "https://raw.githubusercontent.com/Rare-Works/game-assets/main/game_assets/labels/"
SHARED_LIST = "https://api.github.com/repos/Rare-Works/game-assets/contents/game_assets/labels?ref=main"
DAY = 24 * 3600
_memo = [0.0, {}]


def source_of(some_id):
    return re.split(r"[:/]", some_id, maxsplit=1)[0]


def problems(entry):
    """What is wrong with one id's labels, if anything: the fields asset_label can save, with the values it allows."""
    if not isinstance(entry, dict) or not entry:
        return ["not a set of labels"]
    allowed = {"look": choices.LOOKS, "view": choices.VIEWS, "kind": (*LABEL_KINDS, *MODEL_LABEL_KINDS)}
    out = [f"unknown field {k}" for k in entry if k not in FIELDS]
    out += [f"{k} {entry[k]!r} is not one of {', '.join(v)}" for k, v in allowed.items() if k in entry and entry[k] not in v]
    if "tile_px" in entry and not (type(entry["tile_px"]) is int and 1 <= entry["tile_px"] <= 512):
        out.append("tile_px must be a whole number from 1 to 512")
    return out


def _read_shared(name, data):
    entries = json.loads(data)
    return {i: e for i, e in entries.items() if source_of(i) == name.removesuffix(".json") and not problems(e)}


def shared():
    """{id: labels} merged by the repo's reviewers, as main has them today; the package's copy when offline. Only labels that make sense are used."""
    if time.time() - _memo[0] < 3600:
        return _memo[1]
    try:  # main's list: a file deleted there is gone, even if the package still has it
        names = {f["name"] for f in net.get_json(SHARED_LIST, DAY) if f["name"].endswith(".json")}
    except (AssetError, OSError, ValueError, KeyError, TypeError):
        names = {p.name for p in SHARED.glob("*.json")}
    out = {}
    for name in sorted(names):
        try:
            out |= _read_shared(name, net.get(SHARED_URL + name, DAY))
        except (AssetError, OSError, ValueError, AttributeError):
            if (SHARED / name).exists():
                out |= _read_shared(name, (SHARED / name).read_bytes())
    _memo[:] = [time.time(), out]
    return out


def mine():
    """The labels saved on this computer."""
    return json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else {}


class Known(dict):
    """Every label by id, shared and own together, for looking one up; apply() uses the two apart, so that the user's own
    labels win over shared ones at every level: their label on a pack beats a shared label on one picture in it."""
    def __init__(self, common, own):
        super().__init__({i: dict(e) for i, e in common.items()})
        for i, e in own.items():
            self[i] = self.get(i, {}) | e
        self.shared, self.mine = common, own


def load():
    """Shared labels, with this computer's own on top."""
    return Known(shared(), mine())


def to_share(ids):
    """{file name: {id: labels}}: this computer's labels on ids everyone can find, where they add to or differ from the shared ones."""
    from . import sources  # sources imports this module
    own, common, out = mine(), shared(), {}
    for i in ids:
        source = sources.SOURCES.get(source_of(i))
        if not own.get(i) or not source or source.name == "library" or own[i].items() <= common.get(i, {}).items():
            continue
        if source.name == "github" and not any(i == p["id"] or i.startswith(f"{p['id']}:") for p in source._bundled):
            continue  # a repo this user added: nobody else has it
        out.setdefault(f"{source.name}.json", {})[i] = common.get(i, {}) | own[i]
    return out


def save(ids, changes):
    """An empty change removes the labels."""
    with net.locked(LABELS):
        known = mine()
        for i in ids:
            known[i] = known.get(i, {}) | changes if changes else {}
        net.write_atomic(LABELS, (json.dumps({i: known[i] for i in sorted(known) if known[i]}, indent=2, ensure_ascii=False) + "\n").encode())


def is_picture(asset):
    """Its file does not say which kind it is, unlike that of a model, a sound or a real font."""
    return asset.kind in PICTURES and not set(FONT_EXT) & set(asset.formats)


def apply(asset, known):
    """The asset with its labels, which are no guess any more."""
    if isinstance(known, Known):
        return _apply(asset, _layered(asset, known))
    return _apply(asset, known)


def _fits(asset, field, value, on_pack):
    """Whether a label counts for this asset, by the rules _apply keeps: a pack's labels count only for what they can describe."""
    picture = is_picture(asset)
    if field == "kind":
        return value in LABEL_KINDS if picture else asset.kind == "model" and value in MODEL_LABEL_KINDS
    if on_pack and not picture:
        return field == "look" and asset.kind in ("model", "hdri")
    return True


def _layered(asset, known):
    """The labels on the asset and its packs, in one pass so a kind and its pack's tile size meet: a field the user labeled
    at any level, with a label that counts for this asset, drops the shared label on that field at every level, so the user's own always win."""
    parts = asset.id.split(":")
    levels = [":".join(parts[:n]) for n in range(1, len(parts) + 1)]
    theirs = {f for level in levels for f, v in known.mine.get(level, {}).items() if _fits(asset, f, v, level != asset.id)}
    return {level: {f: v for f, v in known.shared.get(level, {}).items() if f not in theirs} | known.mine.get(level, {})
            for level in levels}


def _apply(asset, known):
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
    if "kind" in own and own["kind"] not in (LABEL_KINDS if is_picture(asset) else MODEL_LABEL_KINDS if asset.kind == "model" else ()):
        own = {k: v for k, v in own.items() if k != "kind"}  # a kind that can't fit this art, as asset_label refuses it; shared files are not checked against the art
    got = replace(asset, **pack | own, guessed=guessed - own.keys())
    if (pack | own).get("kind"):  # a kind the agent saw is no guess: an effect, or a picture that is not one
        bases = NARROW.get(got.kind)
        got = replace(got, kind=asset.kind if asset.kind in bases else bases[0], narrow=got.kind) if bases else replace(got, narrow="", also="")
    if got.kind == "tileset" and "tile_px" not in own and (pack_tile or not got.tile_px):
        got = replace(got, tile_px=pack_tile or got.pack_tile_px, guessed=got.guessed - ({"tile_px"} if pack_tile else set()))
    return got
