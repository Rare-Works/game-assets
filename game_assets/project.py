"""A game project's side: its style, the assets placed in it, and where each one came from.

game-assets.json in the project root holds it all. Every asset has a slot: a fixed name and path the game code uses.
A placeholder and the final art that replaces it share the slot, so the code never changes.

While the look is still open, a project can hold options: named looks with the same slots in each, kept apart as option/slot and under
<asset_dir>/options/<option>/. pick() moves the chosen one to the normal paths and clears the others out."""
import contextlib
import dataclasses
import datetime
import fnmatch
import hashlib
import itertools
import json
import math
import re
import struct
from collections import Counter, deque
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from types import SimpleNamespace

from . import AssetError, atlas, cube, fbx, feet, fonts, glb, labels, licenses, lod, materials, motion, net, play, shape, sheets, smaller, sources, swap, undo, unity

MANIFEST = "game-assets.json"
CREDITS = "ASSET_CREDITS.md"
PATHS = "asset-paths.json"  # web games only: {slot: its files}, one list in the asset folder and one in each option's
WRITTEN = {"material.tres", unity.MATERIAL, unity.PACKED}  # added to a surface by this tool, never part of the art itself
UNDECIDED = "undecided"
LOOKS = ("pixel", "lowpoly", "realistic", "painted")
VIEWS = ("3d", "topdown", "side", "isometric", "front")
SCENE_BUDGETS = ("draw_budget", "triangle_budget")
FILTERS = ("only_matching", "no_ai", "max_triangles", "credit", "no_tastes")
ENGINES = {"web": "public/assets", "unity": "Assets/GameAssets", "godot": "assets", "unreal": "Content/GameAssets", "roblox": "assets", "other": "assets"}
FOLDERS = {"model": "models", "texture": "textures", "hdri": "hdris", "tileset": "tilesets", "sprite": "sprites", "background": "backgrounds",
           "ui": "ui", "audio": "audio", "font": "fonts", "effect": "effects", "voice": "voice", "animation": "animations"}
TRACKED = {"glb", "gltf", "fbx", "obj", "png", "jpg", "jpeg", "webp", "hdr", "exr", "ogg", "wav", "mp3", "m4a", "flac", "gif", "svg", "ttf", "otf"}
ONE_ID = "Unity's scenes find art by the id in its .meta file, and after picking a look one of the two would be missing in them."
_SLOT = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")


def root_of(project):
    path = Path(project)
    if not path.is_absolute():
        raise AssetError(f"project must be the full path of the game's folder: {project}")
    if not path.is_dir():
        raise AssetError(f"There is no folder {project}. For a new game, make the folder first, then call this again.")
    path = path.resolve()
    if path == Path(path.anchor) or path == Path.home():
        raise AssetError(f"{path} is not a game project.")
    return path


def load(root):
    path = root / MANIFEST
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"version": 1, "style": {}, "assets": {}}
    # Final art put in up to 0.72 has no credit line, whatever its license asks for. Nor has a file made from it.
    for a in (*(a for a in data["assets"].values() if a.get("status") == "final"), *(m for m in data.get("made_from", {}).values() if isinstance(m, dict))):
        said = [a.get(k) for k in ("title", "author", "license", "source")]
        if not a.get("credit") and all(said):
            a |= _owed(*said)
    for rel, slot in data.get("made_from", {}).items():
        # Written by hand as the name of a slot. What fills that slot can be swapped later, and this file still holds the first one: keep whose work it is.
        if isinstance(slot, str) and (a := data["assets"].get(slot)):
            theirs = {k: a[k] for k in ("title", "author", "license", "source", "credit", "credited", "changed", "made") if a.get(k)}
            data["made_from"][rel] = {"slot": slot} | theirs | ({"moves": a["moves"]} if a.get("moves") else {})
        elif isinstance(slot, dict) and not slot.get("made") and (a := data["assets"].get(slot.get("slot"), {})).get("made") and a.get("source") == slot.get("source"):
            slot["made"] = a["made"]  # kept by a version up to 0.93, which left this out
    return data


def _owed(title, author, license, source):
    """The credit line of final art, from what the user said about it, when its license asks for one."""
    by = licenses.classify(license)["credit"]
    return {"credit": licenses.credit_line(title, author, source, by)} if by else {}


def _save_manifest(root, data):
    data["assets"] = dict(sorted(data["assets"].items()))
    net.write_atomic(root / MANIFEST, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def _save_paths(root, data):
    lists = {rel: (json.dumps(slots, indent=1, ensure_ascii=False) + "\n").encode() for rel, slots in _paths(data).items() if slots or rel in data.get("path_lists", {})}
    old = [rel for rel in data.get("path_lists", {}) if rel not in lists]  # of a look that is gone, or from when this was a web game
    _own_lists(root, data, lists, old)  # before anything is written
    if lists:
        data["path_lists"] = {rel: _text_hash(content) for rel, content in lists.items()}
    else:
        data.pop("path_lists", None)
    for rel, content in lists.items():
        net.write_atomic(inside(root, rel), content)
    for rel in old:
        inside(root, rel).unlink(missing_ok=True)


def save(root, data):
    _save_paths(root, data)
    _save_manifest(root, data)
    _save_credits(root, data)


def _save_credits(root, data):
    lines = ["# Asset credits", "", f"Written by the game-assets tool from `{MANIFEST}`. Change it there, not here.", "",
             "| Asset | Status | What | Author | License | Source |", "|---|---|---|---|---|---|"]
    for slot, a in data["assets"].items():
        what = a["title"] + (f" ({a['pack']})" if a.get("pack") else "")
        rows = [(slot, a["status"], what, a["author"], a["license"], a["source"])]
        if m := a.get("moves"):
            rows.append((slot, a["status"], f"its animations {', '.join(m['clips'])}, from {m['title']}", m["author"], m["license"], m["source"]))
        lines += ["| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in cells) + " |" for cells in rows]
    if owed := credits(data):
        lines += ["", "## Credits the game must show", "", "Their licenses ask for these lines in the game, for example on its credits screen.", "",
                  *(f"- {line}" for line in owed)]
    net.write_atomic(root / CREDITS, ("\n".join(lines) + "\n").encode())


def _own_lists(root, data, lists, old):
    """Stops when a list of paths that would be written or deleted is one the user made or changed: it is not ours."""
    ours = data.get("path_lists", {})
    for rel in (*lists, *old):
        path = inside(root, rel)
        if path.exists() and (now := _text_hash(path.read_bytes())) != ours.get(rel) and now != _text_hash(lists.get(rel, b"")):
            raise AssetError(f"{rel} is not as this tool wrote it, and it keeps the paths of all art there. Move it or give it another name first; nothing was changed.")


def _paths(data):
    """{asset-paths.json: {slot: [its files, from the folder this list is in, in the order they were asked for]}} for a web game.
    The looks being compared can hold a slot in other files, a picture here and a model there: this way only the base path differs."""
    base = data["style"].get("asset_dir")
    if data["style"].get("engine") != "web" or not base:
        return {}
    out = {f"{base}/{PATHS}": {}} | {f"{base}/options/{o}/{PATHS}": {} for o in data.get("options", {})}
    for key, a in data["assets"].items():
        option, _, slot = key.rpartition("/")
        folder = f"{base}/options/{option}/" if option else f"{base}/"
        paths = out.setdefault(folder + PATHS, {})
        paths[slot] = [rel.removeprefix(folder) for rel in original_files(a)]
        for i, level in enumerate(_lods(a), 1):
            # Dots cannot occur in a slot. Keep the original file list unchanged for existing loaders.
            paths[f"{slot}.lod{i}"] = [level["path"].removeprefix(folder)]
    return out


def credits(data):
    """The lines the game must show: one for each work, however many slots it is in, with all that was changed."""
    works = {}
    for a in (*data["assets"].values(), *(m for m in data.get("made_from", {}).values() if isinstance(m, dict))):
        for e in (a, a.get("moves", {})):
            if e.get("credit"):
                changed = e.get("changed", "")
                changes = works.setdefault(e["credit"].removesuffix(f" ({changed})"), {})
                changes |= {re.sub(r"^(cut into \d+ pieces|one piece cut out of the sheet)$", "cut into pieces", c): 0 for c in changed.split(", ") if c}
    return sorted(line + (f" ({', '.join(changes)})" if changes else "") for line, changes in works.items())


def made_with_ai(data):
    """{how: [what of the game was made that way]}, as the makers say: slots, animations fitted to a character, and files made from placed art."""
    out = {}
    for name, a in (*data["assets"].items(), *((rel, m) for rel, m in data.get("made_from", {}).items() if isinstance(m, dict))):
        still = name not in data["assets"] and name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".tga", ".bmp", ".ico", ".obj", ".stl", ".ply"))  # pictures and these models hold no animations
        for e, what in ((a, name), ({} if still else a.get("moves", {}), f"{name} (its animations)")):
            if e.get("made"):
                out.setdefault(e["made"], []).append(what)
    return out


def exclusive(fn):
    @wraps(fn)
    def run(root, *args, **kwargs):
        with net.locked(root):
            return fn(root, *args, **kwargs)
    return run


@contextmanager
def all_or_nothing(root, files):
    """Puts the files and the record back as they were when a step fails, for example because the game engine has one of them open."""
    paths = [inside(root, rel) for rel in {*files, MANIFEST, CREDITS, *_paths(load(root))}]
    before = {p: p.read_bytes() if p.exists() else None for p in paths}
    try:
        yield
    except BaseException as e:
        for p, data in before.items():
            if data is None:
                p.unlink(missing_ok=True)
            elif not p.exists() or p.read_bytes() != data:
                net.write_atomic(p, data)
        if isinstance(e, OSError):
            raise AssetError(f"Could not change {e.filename}: {e.strerror}. Is it open in another program? Nothing was changed.") from e
        raise


def _check_look(style):
    if style["look"] not in (*LOOKS, UNDECIDED):
        raise AssetError(f"look must be one of: {', '.join(LOOKS)}, or {UNDECIDED}")
    if style["view"] not in (*VIEWS, UNDECIDED):
        raise AssetError(f"view must be one of: {', '.join(VIEWS)}, or {UNDECIDED}")


@exclusive
def set_option(root, option, changes):
    """Adds or changes one of the looks being compared."""
    data = load(root)
    if not data["style"]:
        raise AssetError("Call project_style first with the engine; look and view can stay undecided.")
    if not _SLOT.fullmatch(option):
        raise AssetError("option must be a short name like 'medieval' or 'neon-city' (a-z, 0-9, - and _).")
    options = data.setdefault("options", {})
    old = options.get(option) or {"look": data["style"]["look"], "view": data["style"]["view"]}
    style = old | {k: v for k, v in changes.items() if v not in ("", 0, None)}
    _check_look(style)
    options[option] = style
    with all_or_nothing(root, _paths(data)):
        save(root, data)
    return options


def _drop(root, paths):
    """Deletes files, and Unity's .meta beside each."""
    for rel in paths:
        inside(root, rel).unlink(missing_ok=True)
        inside(root, rel + ".meta").unlink(missing_ok=True)


def _without_option(root, data, option, moves, dropped):
    """Moves or deletes the files of a look, saves, and tidies up behind it."""
    with all_or_nothing(root, [rel + end for rel in (*moves, *moves.values(), *dropped) for end in ("", ".meta")] + list(_paths(data))):
        for old, new in moves.items():
            _move(inside(root, old), inside(root, new))
        _drop(root, dropped)
        save(root, data)
    folder = inside(root, f"{data['style']['asset_dir']}/options/{option}")
    for d in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True) + [folder, folder.parent]:
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()


def _moved(entry, moves):
    moved = entry | {"files": {moves[rel]: digest for rel, digest in entry["files"].items()}}
    if material := entry.get("material"):
        moved["material"] = moves[material]
    for kind in ("lod", "atlas"):
        if derived := entry.get(kind):
            moved[kind] = derived | {"path": moves[derived["path"]]}
    if extra := entry.get("additional_lods"):
        moved["additional_lods"] = [level | {"path": moves[level["path"]]} for level in extra]
    return moved


@exclusive
def rename_option(root, option, new):
    """Another name for a look: its files move along. -> the folder it had and the one it has"""
    data = load(root)
    style_for(data, option)
    if not _SLOT.fullmatch(new):
        raise AssetError("rename must be a short name like 'medieval' or 'neon-city' (a-z, 0-9, - and _).")
    if new in data["options"]:
        raise AssetError(f"There is an option called {new} already.")
    old_folder, new_folder = (f"{data['style']['asset_dir']}/options/{name}/" for name in (option, new))
    mine = {k: a for k, a in data["assets"].items() if k.startswith(f"{option}/")}
    moves = {rel: new_folder + rel.removeprefix(old_folder) for a in mine.values() for rel in a["files"]}
    for entry in mine.values():
        for rel in original_files(entry):
            if not inside(root, rel).exists():
                raise AssetError(f"{rel} is missing. asset_restore fetches it again; nothing was changed.")
    if inside(root, new_folder).exists():
        raise AssetError(f"The folder {new_folder} is there already. Nothing was changed.")
    data["options"] = {new if name == option else name: s for name, s in data["options"].items()}
    data["assets"] = {k: a for k, a in data["assets"].items() if k not in mine} | {
        f"{new}/{k.partition('/')[2]}": _moved(a, moves) for k, a in mine.items()}
    _without_option(root, data, option, moves, [])
    undo.moved(root, {k: f"{new}/{k.partition('/')[2]}" for k in mine})
    return old_folder, new_folder


@exclusive
def remove_option(root, option):
    """Takes one look out of the comparison with its placeholders; what they were made of stays in the manifest. -> [files that are gone]"""
    data = load(root)
    style = style_for(data, option) and data["options"].pop(option)
    mine = {k: a for k, a in data["assets"].items() if k.startswith(f"{option}/")}
    if final := [k for k, a in mine.items() if a["status"] == "final"]:
        raise AssetError(f"These hold final art, which is never deleted here. Move it somewhere safe first: {', '.join(final)}")
    for key, a in mine.items():
        _unchanged(root, a, key)
    data.setdefault("passed_over", {})[option] = style | {"assets": {k.partition("/")[2]: a["asset_id"] for k, a in mine.items()}}
    data["assets"] = {k: a for k, a in data["assets"].items() if k not in mine}
    if not data["options"]:
        del data["options"]
    dropped = [rel for a in mine.values() for rel in a["files"]]
    _without_option(root, data, option, {}, dropped)
    return dropped


def style_for(data, option=""):
    if not option:
        return data["style"]
    options = data.get("options", {})
    if option not in options:
        raise AssetError(f"No option called {option}. Options: {', '.join(options) or 'none'}. Add it with style_option.")
    return data["style"] | options[option]


def _move(old, new):
    """Unity keeps a file's identity in a .meta file beside it, so that goes along."""
    new.parent.mkdir(parents=True, exist_ok=True)
    for a, b in ((old, new), (old.with_name(old.name + ".meta"), new.with_name(new.name + ".meta"))):
        if a.exists():
            a.replace(b)


@exclusive
def pick(root, option, why=""):
    """The chosen look becomes the project's style and its files move to the normal paths. The other looks' placeholders are removed;
    what they were made of stays in the manifest, so any of them can be built again."""
    data = load(root)
    if not option:
        raise AssetError("Say which option was picked.")
    style = {k: v for k, v in style_for(data, option).items() if k not in ("why", "without")} | ({"why": _reason(why)} if _reason(why) else {})
    base = data["style"]["asset_dir"]
    mine, others = {}, {}
    for key, a in data["assets"].items():
        name, _, slot = key.rpartition("/")
        if name == option:
            mine[slot] = a
        elif name:
            others[key] = a
    if not mine:
        raise AssetError(f"Option {option} has no assets yet.")
    final = [k for k, a in others.items() if a["status"] == "final"]
    if final:
        raise AssetError(f"These hold final art, which is never deleted here. Move it somewhere safe first: {', '.join(final)}")
    for slot, a in mine.items():
        _unchanged(root, a, f"{option}/{slot}", stays=True)
        for rel in original_files(a):
            if not inside(root, rel).exists():
                raise AssetError(f"{rel} is missing. Place it again first; nothing was changed.")
    for key, a in others.items():
        _unchanged(root, a, key)
    shared = {slot: data["assets"][slot] for slot in mine if slot in data["assets"]}  # the look has its own in place of what all looks shared
    if final := [slot for slot, a in shared.items() if a["status"] == "final"]:
        raise AssetError(f"All looks share final art in {', '.join(final)}, and {option} has its own there. Final art is never deleted here: remove the slot from {option}, or move the final art somewhere safe first.")
    if shared and style.get("engine") == "unity":  # placed before the project was set to Unity
        raise AssetError(f"{', '.join(shared)}: used both inside and outside the options. {ONE_ID} Remove the slot in one of the two places first; nothing was changed.")
    for slot, a in shared.items():
        _unchanged(root, a, slot)
    replaced = {rel for a in shared.values() for rel in a["files"]}
    prefix = f"{base}/options/{option}/"
    moves = {rel: f"{base}/{rel.removeprefix(prefix)}" for a in mine.values() for rel in a["files"]}
    for new in moves.values():
        if new not in replaced and (inside(root, new).exists() or inside(root, new + ".meta").exists()):
            raise AssetError(f"{new} or its .meta file already exists. Nothing was changed.")

    passed = data.setdefault("passed_over", {})
    for name, s in data.pop("options").items():
        if name != option:
            passed[name] = s | {"assets": {k.split("/")[1]: a["asset_id"] for k, a in others.items() if k.split("/")[0] == name}}
    data["style"] = style
    data["assets"] = {k: a for k, a in data["assets"].items() if "/" not in k} | {
        slot: _moved(a, moves) for slot, a in mine.items()}
    dropped = [rel for a in others.values() for rel in a["files"]] + sorted(replaced)
    with all_or_nothing(root, [rel + end for rel in dict.fromkeys((*moves, *moves.values(), *dropped)) for end in ("", ".meta")]):
        _drop(root, dropped)  # first: the look's own file can go where the shared one was
        for old, new in moves.items():
            _move(inside(root, old), inside(root, new))
        save(root, data)
    undo.moved(root, {f"{option}/{slot}": slot for slot in mine})
    folder = inside(root, f"{base}/options")
    for d in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True) + [folder]:
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    return style, [rel for rel in moves.values() if inside(root, rel).exists()], list(passed)


def _reason(why):
    return " ".join(why.split())[:300]


@exclusive
def set_style(root, changes):
    lod.check_setting(changes.get("lod"))
    data = load(root)
    changes = changes | {"why": _reason(changes.get("why", ""))}
    style = {"look": UNDECIDED, "view": UNDECIDED} | data["style"] | {k: v for k, v in changes.items() if v not in ("", 0, None)}
    for k in SCENE_BUDGETS:
        value = changes.get(k)
        if value is not None and (type(value) is not int or value < 0):
            raise AssetError(f"{k} needs a positive whole number or 0 to reset it.")
    for k in FILTERS + SCENE_BUDGETS:
        if changes.get(k) in (0, False):  # reset a limit or filter only when explicitly requested
            style.pop(k, None)
    if not changes["why"] and any(style.get(k) != data["style"].get(k) for k in ("look", "view", "tile_px")):
        style.pop("why", None)  # it was the reason for another style
    _check_look(style)
    if style.get("engine") not in ENGINES:
        raise AssetError(f"engine must be one of: {', '.join(ENGINES)}")
    old = data["style"].get("asset_dir")
    if not changes.get("asset_dir") and old in (None, ENGINES.get(data["style"].get("engine"))):
        style["asset_dir"] = ENGINES[style["engine"]]  # a folder that was only the old engine's default follows the engine
    style["asset_dir"] = inside(root, style["asset_dir"].replace("\\", "/")).relative_to(root).as_posix()
    if data["assets"] and style["asset_dir"] != old:
        raise AssetError(f"Assets are already placed in {old}, so the folder can't change to {style['asset_dir']}. Pass asset_dir='{old}' to keep it.")
    for ref in style.get("references", []):
        if not inside(root, ref).is_file():
            raise AssetError(f"No such reference image: {ref}. Give paths inside the project.")
    data["style"] = style
    with all_or_nothing(root, _paths(data)):
        save(root, data)
    return style


def inside(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise AssetError(f"{relative} is not inside {root}.")
    return path


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _unlike(asset, want):
    """-> (what the asset states that the user did not want, what it does not state)"""
    wrong, unsaid = [], []

    def check(name, has, fits):
        if not has or not fits and name in asset.guessed:
            unsaid.append(name)
        elif not fits:
            wrong.append(name)
    if want.get("kind"):
        check("kind", asset.narrow or asset.kind, sources.is_kind(asset, want["kind"]))
        if want["kind"] in sources.NARROW and "kind" in asset.guessed and sources.is_kind(asset, want["kind"]):
            unsaid.append("kind")  # read from its name, so it can be wrong; asset_label settles it
    if want.get("look") and asset.kind not in ("audio", "font"):
        check("look", asset.look, asset.look == want["look"])
    if want.get("view") and asset.kind in ("model", "tileset", "sprite", "background"):
        check("view", asset.view, asset.view == want["view"])
    if want.get("tile_px") and "tileset" in (asset.kind, want.get("kind")):
        check("tile_px", asset.tile_px, asset.tile_px == want["tile_px"])
    if want.get("max_triangles") and asset.kind == "model":
        check("triangles", asset.triangles, asset.triangles <= want["max_triangles"])
    if (want.get("max_size_m") or want.get("min_size_m")) and asset.kind == "model":
        longest = max(asset.metres, default=0)
        check("size", longest, (want.get("min_size_m") or 0) <= longest <= (want.get("max_size_m") or math.inf))
    if asset.kind == "audio" or "animation" in (asset.narrow, asset.also):
        if want.get("max_seconds") or want.get("min_seconds"):
            long = sources.seconds_of(asset)
            check("length", long, any((want.get("min_seconds") or 0) <= s <= (want.get("max_seconds") or math.inf) for s in long))
        if want.get("loop"):
            check("loop", sources.loops(asset) is not None, sources.loops(asset))
    if want.get("no_ai") and asset.made:  # made by an AI model, or by code an AI wrote
        wrong.append("AI-made")
    if asset.credit and not want.get("credit"):
        wrong.append("asks for credit")
    return wrong, unsaid


def _smooth(a):
    """Of a kind that is hardly ever pixel art when it doesn't say so: a 3D model, a photo of a surface, an icon made of lines."""
    return a.kind in ("model", "texture", "hdri") or a.formats == ["svg"]


def sift(assets, want, style, spread=True):
    """-> (assets to show, in the order of rank, {id: what it does not state}, {why: how many were left out}); one asset can be left out for several reasons.
    Only art that states something else is left out. While there are both, at least every fourth one is unlabeled and never two in a row,
    so neither sort ends up behind hundreds of the other."""
    fits, unlabeled, solid, unsaid, left_out = deque(), deque(), [], {}, Counter()
    kept = []
    for a in assets:
        wrong, missing = _unlike(a, want)
        if wrong:
            left_out.update(wrong)
            continue
        kept.append(a)
        if missing:
            unsaid[a.id] = missing
    for place, a in enumerate(rank(kept, style, spread)):
        if want.get("look") in ("pixel", "painted") and "look" in unsaid.get(a.id, ()) and (a.kind == "model" or a.look not in ("", want["look"]) or want["look"] == "pixel" and _smooth(a)):
            solid.append((place, a))  # drawn art is asked for: what doesn't say it is like that hardly ever is
        else:
            (unlabeled if a.id in unsaid else fits).append((place, a))
    shown, in_a_row = [], 0
    while fits and unlabeled:
        fit_next = shown and not in_a_row or in_a_row < 3 and fits[0][0] < unlabeled[0][0]
        in_a_row = in_a_row + 1 if fit_next else 0
        shown.append((fits if in_a_row else unlabeled).popleft()[1])
    return shown + [a for _, a in (*fits, *unlabeled, *solid)], unsaid, left_out


def filters_of(style):
    """The filters a project keeps for every search."""
    kept = {k: style[k] for k in ("no_ai", "max_triangles", "credit") if style.get(k)}
    if style.get("only_matching"):
        kept |= {k: style[k] for k in ("look", "view", "tile_px") if style.get(k, UNDECIDED) != UNDECIDED}
    return kept


def rank(assets, style, spread=True):
    """Fit to the project's style moves an asset up or down; it never hides one. spread: at most ten of one source before the others get a turn."""
    def total(a):
        score = a.score
        if style.get("look", UNDECIDED) != UNDECIDED and a.look:
            score += 1 if a.look == style["look"] else -0.8
        elif style.get("look") == "pixel" and _smooth(a):
            score -= 0.8
        if style.get("view", UNDECIDED) != UNDECIDED and a.view:
            score += 0.6 if a.view == style["view"] else -0.8
        if style.get("tile_px") and a.tile_px:
            score += 0.4 if a.tile_px == style["tile_px"] else -0.3
        return score
    first, rest, seen, by_source = [], [], {}, {}
    for a in sorted(assets, key=total, reverse=True):
        # House_1 to House_9 would fill the list; show two and send the others behind everything else.
        family = (a.source, a.pack, a.kind, re.sub(r"[\d_ .-]+", "", a.title.lower())) if a.pack else a.id
        seen[family] = seen.get(family, 0) + 1
        by_source[a.source] = by_source.get(a.source, 0) + 1
        # One big catalog must not push the others off the list either.
        (first if seen[family] <= 2 and (by_source[a.source] <= 10 or not spread) else rest).append(a)
    return first + rest


def _unchanged(root, entry, slot, stays=False):
    """stays: a material the user changed is no problem, because it is kept."""
    for rel, digest in entry["files"].items():
        path = inside(root, rel)
        if rel == entry.get("material"):
            changed = not stays and path.exists() and unity.edited(path, digest)
        else:
            changed = path.exists() and sha(path) != digest
        if changed:
            raise AssetError(f"{rel} (slot {slot}) was changed by hand since it was placed. Look at it first; nothing was replaced.")


def _lods(entry):
    """The first level stays in the original single-copy record."""
    return [entry["lod"], *entry.get("additional_lods", [])] if "lod" in entry else []


def original_files(entry):
    """The slot's own files, excluding optional copies that can be made again."""
    copies = {level["path"] for level in _lods(entry)}
    if "atlas" in entry:
        copies.add(entry["atlas"]["path"])
    return [rel for rel in entry["files"] if rel not in copies]


def _folder(data, option, kind):
    return f"{data['style']['asset_dir']}/" + (f"options/{option}/" if option else "") + FOLDERS[kind]


def godot_material(files):
    """A .tres that joins the maps of one surface. Its paths are relative, so it still works when the folder moves."""
    use = {"color": 'albedo_texture = {}', "normal": 'normal_enabled = true\nnormal_texture = {}', "roughness": 'roughness_texture = {}',
           "metalness": 'metallic = 1.0\nmetallic_texture = {}', "ao": 'ao_enabled = true\nao_texture = {}', "emission": 'emission_enabled = true\nemission_texture = {}'}
    maps = [(f, use[f.partition(".")[0]]) for f in sorted(files) if f.partition(".")[0] in use]
    return "\n\n".join([f'[gd_resource type="StandardMaterial3D" load_steps={len(maps) + 1} format=3]',
                        "\n".join(f'[ext_resource type="Texture2D" path="{f}" id="{n}"]' for n, (f, _) in enumerate(maps, 1)),
                        "\n".join(["[resource]", *(line.format(f'ExtResource("{n}")') for n, (_, line) in enumerate(maps, 1))])]).encode() + b"\n"


def _tidy(root, gone):
    """Takes away the folders that deleting these files left empty."""
    for folder in sorted({inside(root, rel).parent for rel in gone}, key=lambda p: -len(p.parts)):  # a model's own folder, once empty
        try:
            if folder != root and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        except OSError:  # only tidying: the placeholder and its record are already gone
            pass


def _where(folder, name, files):
    """{path in the game: bytes} of a slot's files: one goes by the slot's name, several into a folder of that name."""
    if len(files) == 1:
        file, content = next(iter(files.items()))
        return {f"{folder}/{name}.{file.rsplit('.', 1)[-1]}": content}
    return {f"{folder}/{name}/{file}": content for file, content in files.items()}


def _text_hash(content):
    """The same with the line ends of Windows, which git can give a file."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def _place(root, data, slot, kind, files, entry, lod_setting=None, lod_notes=None):
    """Writes the files and the manifest. Never overwrites a file this tool did not place."""
    if not data["style"]:
        raise AssetError("This project has no style yet. Call project_style first with the engine; look and view can stay undecided.")
    option, _, name = slot.rpartition("/")
    if not _SLOT.fullmatch(name) or option and not _SLOT.fullmatch(option):
        raise AssetError("slot must be a short name like 'tree-oak' or 'ground_grass' (a-z, 0-9, - and _).")
    style_for(data, option)
    if data["style"]["engine"] == "unity" and slot not in data["assets"] and any(k.rpartition("/")[2] == name and bool(k.rpartition("/")[0]) != bool(option) for k in data["assets"]):
        raise AssetError(f"Slot {name} is used both inside and outside the options. {ONE_ID} Use another name, or fill the slot in every option.")
    folder, old, metas = _folder(data, option, kind), data["assets"].get(slot), {}
    old_files = old["files"] if old else {}
    surface = kind == "texture" and len(files) > 1 and any(f.startswith("color.") for f in files)
    if surface and data["style"]["engine"] == "godot" and "material.tres" not in files:
        files = files | {"material.tres": godot_material(files)}
    mine = f"{folder}/{name}/{unity.MATERIAL}"
    changed = old and old.get("material") == mine and inside(root, mine).exists() and unity.edited(inside(root, mine), old_files[mine])
    if surface and data["style"]["engine"] == "unity":
        more, metas = unity.dress(root, inside(root, f"{folder}/{name}"), files, [rel.rpartition("/")[2] for rel in old_files], inside(root, mine).read_bytes() if changed else None)
        files, metas = files | more, {f"{folder}/{name}/{file}": content for file, content in metas.items()}
        if more:
            dressed = {f: guid for f in files if (guid := unity.guid_in(metas.get(f"{folder}/{name}/{f}.meta") or (p.read_bytes() if (p := inside(root, f"{folder}/{name}/{f}.meta")).exists() else b"")))}
            entry = entry | {"material": mine, "unity_ids": dressed}
    if entry.get("play"):  # here and not at the download: the engine is only certain now
        there = {f"{f}.meta": p.read_bytes() for f in [rel.rpartition("/")[2] for rel in old_files] if (p := inside(root, f"{folder}/{name}/{f}.meta")).exists()}
        was = (old or {}).get("unity_ids", {}) | {f.removesuffix(".meta"): guid for f, c in there.items() if (guid := unity.guid_in(c))}
        files, more, ids = play.made_for(style_for(data, option), files, entry["cut"]["cut"], entry["play"], was)
        if ids:
            entry = entry | {"unity_ids": ids, "unity_sheet": _text_hash(more[f"{play.SHEET}.meta"])}
            made, now = (old or {}).get("unity_sheet"), there.get(f"{play.SHEET}.meta")
            if made and now and _text_hash(now) != made and entry["unity_sheet"] != made:
                raise AssetError(f"The import settings of {folder}/{name}/{play.SHEET} (slot {slot}) were changed in Unity, and the new sheet needs other ones. "
                                 f"Note your changes, delete {folder}/{name}/{play.SHEET}.meta and try again; nothing was replaced.")
            # What the user set in Unity stays. The sheet's own settings are only written again when the tool has other ones for it.
            more = {f: c for f, c in more.items() if not unity.guid_in(there.get(f, b"")) or f == f"{play.SHEET}.meta" and entry["unity_sheet"] != made}
        metas = {f"{folder}/{name}/{f}": c for f, c in more.items()}
    if changed and entry.get("material") != mine:
        raise AssetError(f"{mine} (slot {slot}) was changed by hand, and the new files would take its place. Move it somewhere safe first; nothing was replaced.")
    if kind == "model" and lod_setting is not None:
        entry["lod_setting"] = lod_setting
    placed = _where(folder, name, files)
    for rel in placed:
        if inside(root, rel).exists() and rel not in old_files:
            raise AssetError(f"{rel} already exists and this tool did not put it there. Pick another slot name.")
    gone = [rel for rel in old_files if rel not in placed]
    data["assets"][slot] = entry | {"kind": kind, "added": datetime.date.today().isoformat(),
                                    "files": {rel: hashlib.sha256(c).hexdigest() for rel, c in placed.items()}}
    if changed:  # the hash of what the tool made, not of the user's version: that is how it is known as theirs next time too
        data["assets"][slot]["files"][mine] = old_files[mine]
    setting = entry.get("lod_setting", data["style"].get("lod"))
    rebuild = kind == "model" and setting not in (None, "off")
    # Leave existing LODs in place while simplifying. Unity can notice even a
    # temporary deletion and discard the GUID and import settings in the .meta.
    pending = {}
    if rebuild and old and original_files(old) == list(placed):
        pending = {level["path"]: old_files[level["path"]] for level in _lods(old) if level["path"] in gone}
    with _kept(root, slot, old, data["assets"][slot]), all_or_nothing(root, [*placed, *metas, *gone, *(f"{rel}.meta" for rel in gone)]):
        for rel, content in (metas | placed).items():  # the .meta first, so Unity never makes up its own
            net.write_atomic(inside(root, rel), content)
        for rel in gone:
            if rel not in pending:
                inside(root, rel).unlink(missing_ok=True)
                inside(root, f"{rel}.meta").unlink(missing_ok=True)
        save(root, data)
        if rebuild:
            kept, note = _placed_lods(root, slot, setting, pending)
            gone = [rel for rel in gone if rel not in kept]
            if lod_notes is not None:
                lod_notes.append(note)
        elif kind != "model" and lod_setting not in (None, "off") and lod_notes is not None:
            lod_notes.append(f"Skipped LODs for {slot}. Only GLB models can have lower-detail copies.")
    _tidy(root, gone)
    return list(placed), gone


def _contents(root, entry):
    """{path in the game: bytes} of what is there of a slot, with Unity's .meta files"""
    return {rel: path.read_bytes() for file in entry["files"] for rel in (file, f"{file}.meta") if (path := inside(root, rel)).exists()}


def _kept(root, slot, old, new, taken=None):
    """Around a swap: keeps the old art for put_back. Not when the art stays the same or isn't all there."""
    own = original_files(old) if old else []
    there = _contents(root, old) if old else {}
    if not own or not set(own) <= set(there) or not taken and sorted(old["files"][rel] for rel in own) == sorted(new["files"][rel] for rel in original_files(new)):
        return contextlib.nullcontext()
    return undo.keeping(root, slot, old, own, there, _folder(load(root), slot.rpartition("/")[0], old["kind"]), taken)


def swapped(root, slot):
    """What a slot holds now and held before, for the preview. -> ([(source, asset)], [the records])"""
    entry = load(root)["assets"].get(slot)
    if not entry:
        raise AssetError(f"No slot called {slot}. Slots: {', '.join(load(root)['assets']) or 'none'}.")
    shelf, records = undo.Shelf(), [entry]
    items = [shelf.add(entry, original_files(entry), _contents(root, entry), "in the game now")]
    for n, path in enumerate(undo.earlier(root, slot), 1):
        record, files = undo.read(path)
        items.append(shelf.add(record, record["own"], files, f"earlier={n}"))
        records.append(record)
    return items, records


_HEARD = ("audio", "voice", "font")  # what a picture says little about
_FRAME = re.compile(r"\d+(?=\.\w+$)")  # the number of a frame that is a file of its own: walk_001.png


def in_game(root, names):
    """What slots hold now, for cards. names: slots, or patterns like 'car-*'. The numbered slots of one piece of art, like the frames of a walk, are one.
    -> [(their slots, the record, (source, asset) drawn from the game's own files)], what is heard or read last"""
    data, order = load(root)["assets"], []
    for name in names:
        some = [name] if name in data else fnmatch.filter(data, name)
        if not some:
            raise AssetError(f"No slot called {name}. Slots: {', '.join(data) or 'none'}.")
        order += some
    alike, shelf = {}, undo.Shelf()
    for slot in sorted(dict.fromkeys(order), key=lambda s: data[s]["kind"] in _HEARD):
        entry = data[slot]
        art, name = entry.get("asset_id") or f"{slot}.png", re.sub(r"[-_]?\d+$", "", slot)
        row, frame = alike.setdefault((_FRAME.sub("", art) if entry["kind"] in ("sprite", "effect", "ui", "background") else art, entry["status"], name), []), _FRAME.search(art)
        row.append((int(slot[len(name):].strip("-_") or 0), int(frame[0]) if frame else 0, art, slot))
    out = []
    for row in alike.values():
        row.sort()
        if len({art for *_, art, _ in row}) == 1 or all(a[1] < b[1] for a, b in itertools.pairwise(row)):  # one sheet, or files numbered like their slots
            out.append([slot for *_, slot in row])
        else:
            out += [[slot] for *_, slot in row]
    return [(slots, data[slots[0]], lambda e=data[slots[0]]: shelf.add(e, original_files(e), _contents(root, e), "in the game now")) for slots in out]


@exclusive
def put_back(root, slot, which):
    """Swaps in what the slot held before, with its record. What it holds now is kept in its place. which: 1 for the newest. -> (its record, [files that are gone])"""
    data = load(root)
    now, kept = data["assets"].get(slot), undo.earlier(root, slot)
    if not now:
        raise AssetError(f"No slot called {slot}. Slots: {', '.join(data['assets']) or 'none'}.")
    if not 1 <= which <= len(kept):
        raise AssetError(f"Slot {slot} has {len(kept) or 'no'} earlier art on this computer. Nothing was changed.")
    _unchanged(root, now, slot, stays=True)
    entry, files = undo.read(kept[which - 1])
    folder = _folder(data, slot.rpartition("/")[0], entry["kind"])  # another one than then, when its look was picked since
    moves = {rel: folder + rel.removeprefix(entry["folder"]) for rel in (*entry["files"], *files)}
    entry, files = _moved({k: v for k, v in entry.items() if k not in ("own", "folder", "game")}, moves), {moves[rel]: c for rel, c in files.items()}
    if entry["status"] != "final":  # the user can have changed what this game takes since
        for e in filter(None, (entry, entry.get("moves"))):
            free = e["license"] == "CC0-1.0"
            _check_allowed(data, SimpleNamespace(title=e["title"], made=e.get("made", "")), {"license": e["license"] if free else None, "credit": None if free else e["license"], "reason": f"it is under {e['license']}",
                                                                                           "checked": e.get("license_check", {}).get("checked", e["source"])})
    if taken := [rel for rel in entry["files"] if rel in files and rel not in now["files"] and inside(root, rel).exists()]:
        raise AssetError(f"{taken[0]} already exists and this tool did not put it there. Nothing was changed.")
    # The import settings go back too, but never another id than the file has now: Unity's scenes know it by that.
    metas = {rel: c for rel, c in files.items() if rel.endswith(".meta") and (not (path := inside(root, rel)).exists() or unity.guid_in(path.read_bytes()) == unity.guid_in(c))}
    art = {rel: c for rel, c in files.items() if not rel.endswith(".meta")}
    gone = [rel for rel in now["files"] if rel not in entry["files"]]
    data["assets"][slot] = entry
    with _kept(root, slot, now, entry, kept[which - 1]), all_or_nothing(root, [*files, *gone, *(f"{rel}.meta" for rel in gone)]):
        for rel, content in (metas | art).items():  # the .meta first, so Unity never makes up its own
            net.write_atomic(inside(root, rel), content)
        for rel in gone:
            inside(root, rel).unlink(missing_ok=True)
            inside(root, f"{rel}.meta").unlink(missing_ok=True)
        save(root, data)
    _tidy(root, gone)
    return entry, gone


def _placed_lods(root, slot, setting, pending):
    """The full-detail placement is the rollback point for this optional export."""
    try:
        lod.check_setting(setting)
        levels, skipped, credit = _make_lods(root, slot, setting, pending=pending)
    except Exception as error:
        note = f"Skipped LODs for {slot}. Kept the full-detail model. {error}"
        kept = set()
        for rel, digest in pending.items():
            # Discard stale copies, but never delete an edit made during the export.
            path = inside(root, rel)
            linked = (root / rel).is_symlink() or (root / f"{rel}.meta").is_symlink()
            if linked or (path.exists() and sha(path) != digest):
                kept.add(rel)
                note += f" Kept {rel} and its metadata for manual review."
                continue
            path.unlink(missing_ok=True)
            inside(root, f"{rel}.meta").unlink(missing_ok=True)
        return kept, note
    note = lod.report(levels, skipped)
    if credit:
        note += " Keep the credit and note the mesh simplification when distributing these copies."
    return {level["path"] for level in levels}, note


def _check_free(root, data, slot, replace):
    option, _, name = slot.rpartition("/")
    if _SLOT.fullmatch(option) and _SLOT.fullmatch(name) and option not in data.get("options", {}):
        raise AssetError(f"No option called {option}. What stands before a slash is a look made with style_option. Write {option}-{name} for a plain slot name.")
    if slot in data["assets"]:
        if not replace:
            raise AssetError(f"Slot {slot} is taken by {data['assets'][slot]['title']}. Pass replace=true to swap it.")
        if data["assets"][slot]["status"] == "final":
            raise AssetError(f"Slot {slot} holds final art. A placeholder can't replace it.")
        _unchanged(root, data["assets"][slot], slot, stays=True)


def _check_allowed(data, asset, proof):
    """Checked before the download and again before writing, in case the project's style changed in between."""
    if data["style"].get("no_ai") and asset.made:
        raise AssetError(f"{asset.title} is made by {asset.made}, and this project's style says no AI-made art. Nothing was added.")
    if proof and proof["license"] != "CC0-1.0" and not (proof["credit"] and data["style"].get("credit")):
        ask = " It asks only for credit: project_style(credit=true) allows that, if the user agrees to show the credit in the game." if proof["credit"] else ""
        raise AssetError(f"Blocked, nothing was added. {asset.title}: {proof['reason']}. Checked: {proof['checked']}.{ask}")


def rows(files):
    """The paths, with the numbered files of one name, like the frames of a walk, on one line."""
    out, some = [], []

    def flush():
        out.extend([f"{some[0][0]} to {some[-1][0].rpartition('/')[2]}, {len(some)} files"] if len(some) > 4 else [f for f, *_ in some])
        some.clear()
    for f in files:
        m = re.fullmatch(r"(.*?)(\d+)(\.\w+)", f)
        key = (m[1], len(m[2]), m[3]) if m else None
        if some and (not key or key != some[-1][1] or int(m[2]) != some[-1][2] + 1):
            flush()
        some.append((f, key, int(m[2]) if m else 0))
    flush()
    return out


def _found(data, asset_id, cut=""):
    """-> (source, asset, proof), or an error when it isn't allowed in this game"""
    source, asset = (sources.one_sheet if cut else sources.only_one)(*sources.find(asset_id, now=True))
    _check_allowed(data, asset, None)
    proof = source.check_license(asset)
    _check_allowed(data, asset, proof)
    if proof["credit"] and (asset.author.strip().lower() in ("", "unknown") or not asset.page):
        raise AssetError(f"Blocked, nothing was added. {asset.title} asks for credit, but its author or page is unknown, so the credit can't be written.")
    return source, asset, proof


def _record(source, asset, proof, changed=""):
    out = {"title": asset.title, "made": asset.made, "pack": asset.pack, "author": asset.author, "license": proof["license"] or proof["credit"],
           "source": asset.page or proof["checked"], "asset_id": asset.id, "origin": source.origin(asset),
           "license_check": {"checked": proof["checked"], "quote": proof["quote"], "stated_by": proof["stated_by"], "date": datetime.date.today().isoformat()}}
    if changed:
        out["changed"] = changed
    if proof["credit"]:  # these licenses also ask to say what was changed
        out["credit"] = licenses.credit_line(asset.pack or asset.title, asset.author, asset.page, proof["credit"]) + (f" ({changed})" if changed else "")
    return out


# What a character in a game mostly does: (what to call it, the words in the name of such a clip)
_BASICS = (("standing", r"idle|stand"), ("walking", r"walk"), ("running", r"run|jog|sprint"), ("attacking", r"attack|slash|punch|shoot|stab|chop"), ("getting hit", r"hit|hurt|damage|react"), ("dying", r"death|die|dying|dead"))


def _basics(names):
    """{what a character mostly does: the clip with the plainest name for it}"""
    out = {}
    for what, words in _BASICS:
        fit = [n for n in names if re.search(rf"(?<![a-z])(?:{words})", re.sub(r"([a-z])([A-Z])", r"\1_\2", n.rpartition("|")[2]).lower())]
        if fit := [n for n in fit if n not in out.values()]:
            out[what] = min(fit, key=len)
    return out


def _with_moves(files, from_source, moves, clips):
    """Puts clips of another asset on the character in files. Without clips: one for each thing it mostly does. Names in clips that only the character itself has are the ones it keeps of its own.
    -> (files, the names the clips got, their names at the source, the file they came from, the own clips it keeps when not all, what neither has a clip for)"""
    model = next((f for f in files if f.endswith(".glb")), None)
    if not model or moves.kind != "model":
        raise AssetError("moves needs a character and an animation that both come as 3D models.")
    data = next((c for f, c in from_source.fetch(moves, "glb", "1k").items() if f.endswith(".glb")), b"")
    have = motion.clips(data) if data else []
    if not have:
        raise AssetError(f"{moves.title} has no animations in it.")
    names = {n.rpartition("|")[2].lower(): n for n in have} | {n.lower(): n for n in have}
    own = {n.lower(): n for n in motion.clips(files[model])}
    asked = [c.strip() for c in clips.split(",") if c.strip()] or (have if len(have) == 1 else list(_basics(have).values()))
    kept = [own[c.lower()] for c in asked if c.lower() not in names and c.lower() in own]
    asked = [c for c in asked if c.lower() in names or c.lower() not in own]
    if not asked or (unknown := [c for c in asked if c.lower() not in names]):
        raise AssetError((f"{moves.title} has no clip called {', '.join(unknown)}. " if asked else "Say in clips which ones you want. ") + f"It has: {', '.join(have)}.")
    took = list(dict.fromkeys(names[c.lower()] for c in asked))
    lacks = [what for what, _ in _BASICS if what not in _basics([*have, *own.values()])] if len(have) > 3 else []  # a single walk is asked for as that
    if kept:
        files, kept = _own_clips(files, "The character", ", ".join(kept))
    made, added = motion.put_on(files[model], data, took)
    return files | {model: made}, added, took, data, kept, lacks


def _own_clips(files, title, clips):
    """The model with only these of its own clips. -> (files, their names)"""
    model = next((f for f in files if f.endswith(".glb")), None)
    if not model:
        raise AssetError("clips needs a model as glb.")
    have = motion.clips(files[model])
    if not have:
        raise AssetError(f"{title} has no clips of its own. To put clips of another asset on it, give moves too.")
    names = {n.rpartition("|")[2].lower(): i for i, n in reversed(list(enumerate(have)))} | {n.lower(): i for i, n in enumerate(have)}
    asked = [c.strip() for c in clips.split(",") if c.strip()]
    if unknown := [c for c in asked if c.lower() not in names]:
        raise AssetError(f"{title} has no clip called {', '.join(unknown)}. It has: {', '.join(have)}.")
    took = sorted({names[c.lower()] for c in asked})
    return files | {model: glb.with_clips(files[model], took)}, [have[i] for i in took]


def _fetch(source, asset, other, fmt, resolution, clips, cut, pieces, plays="", max_px=0, form="", tiles=True, sound="", png=False):
    """The files of an asset the way the game gets them. tiles: whether cut=frames may go by the tiles of its pack. -> (files, names of the clips put on it, their names at the source, the cut with its frame size, the fingerprint of what was downloaded when the tool made something else of it, {"heard": what was done to a sound, "kept": the own clips it keeps when not all, "lacks": what neither the character nor the library has a clip for, "bones": whether it got a skeleton here})"""
    files, added, took, more = source.fetch(asset, cube.CUBE if form.startswith(cube.CUBE) else fmt, resolution), [], [], {"heard": [], "kept": [], "lacks": [], "bones": False}
    came, came_as = [c for _, c in sorted(files.items())], files
    whole = {f: glb.healed(c) if f.lower().endswith(".glb") else c for f, c in files.items()}
    files = {f: materials.fixed(asset, c) if f.lower().endswith(".glb") else c for f, c in whole.items()}
    more["healed"], more["mended"] = whole != came_as, files != whole
    files = play.from_gif(files)
    if " ".join(cut.lower().split()) == "frames" and (own := sheets.by_list(files, sheets.picture_in(files).size)) and own[0]:
        if plays and len({f[2:4] for f in sheets.listed(files)}) > 1:
            raise AssetError("The frames of this sheet have different sizes, so play can't go by them. Place it without cut: the list of its frames comes along, and most engines read it.")
        cut = own[0]
    if " ".join(cut.lower().split()) == "frames":  # the size and not "frames" is kept: final art in its place, and the same sheet fetched again, are cut the same way
        own = sheets.stated(files)
        cut = play.size_of(files, cut, own[0] if own else sheets.hint(asset) if tiles else asset.ref.get("frame"))
    if plays:
        play.sheet_of(files, cut, plays)  # says what is wrong before anything is written
    elif cut:
        if resolution != "1k" and any(f.lower().endswith((".jpg", ".jpeg")) for f in files):
            raise AssetError("A cut goes by the 1k size of a picture, the one asset_preview shows: leave resolution out.")
        files = sheets.pieces_of(files, cut, pieces)
    if other:
        more["bones"] = any(f.endswith(".glb") and motion.boneless(c) for f, c in files.items())
        files, added, took, theirs, more["kept"], more["lacks"] = _with_moves(files, other[0], other[1], clips)
        came.append(theirs)
    elif clips:
        files, more["kept"] = _own_clips(files, asset.title, clips)
    if png:
        now = {f: smaller.without_webp(c) if f.lower().endswith(".glb") else c for f, c in files.items()}
        files, more["png"] = now, now != files
    flac = "flac" in asset.formats
    if sound or flac:
        files, more["heard"] = smaller.sound(files, asset.title, sound, form)
    if form == smaller.CLEAR:
        clear = smaller.cleared(files, asset.title)
        if clear == files:
            form = ""
        files = clear
    elif form == smaller.MP3 and not more["heard"] and not flac:
        made = smaller.as_mp3(files, asset.title)
        if made == files:
            form = ""
        files = made
    elif form.startswith(cube.CUBE):
        files = cube.made(files, form, max_px)
    elif max_px or form in smaller.FORMATS:
        files = smaller.made(files, max_px, form)
    elif mended := {f: new for f, c in files.items() if f.lower().endswith(labels.FONT_EXT) and (new := fonts.mended(c)) != c}:
        files = files | mended
    # The same pieces can be packed into other bytes on another computer, so those are known by what they were made from.
    return files, added, took, cut, hashlib.sha256("".join(hashlib.sha256(c).hexdigest() for c in came).encode()).hexdigest() if cut or other or clips or max_px or form or files != came_as else "", more


def place(root, asset_id, slot, fmt="", resolution="1k", replace=False, why="", moves="", clips="", cut="", pieces="", plays="", max_px=0, sound="", *, lod_setting=None, lod_notes=None):
    lod.check_setting(lod_setting)
    data = load(root)
    why = _reason(why)
    _check_free(root, data, slot, replace)
    source, asset, proof = _found(data, asset_id, cut)
    other = _found(data, moves) if moves else None
    if clips and not moves and asset.kind != "model":
        raise AssetError(f"clips names animations of a 3D model, and this is a {asset.kind}.")
    form = fmt if fmt in (*smaller.FORMATS, smaller.CLEAR, smaller.MP3, cube.CUBE) else ""
    if sound:
        if unknown := {w for w in re.split(r"[,\s]+", sound.lower()) if w} - {smaller.EVEN, smaller.TRIM}:
            raise AssetError(f"sound takes even, trim or both, not {', '.join(sorted(unknown))}.")
        if asset.kind != "audio":
            raise AssetError(f"sound is for sounds, and this is a {asset.kind}.")
        # Unreal reads no mp3. This word is kept with the slot, so asset_restore makes the same file.
        sound = ", ".join([w for w in (smaller.EVEN, smaller.TRIM) if w in sound.lower()] + ([smaller.WAV] if data["style"].get("engine") == "unreal" else []))
    if form == cube.CUBE:
        if asset.kind != "hdri":
            raise AssetError(f"format=cube makes six pictures of a sky, and this is a {asset.kind}.")
        form, resolution = cube.form_for(data["style"].get("engine")), "4k" if resolution.lower() == "1k" else resolution  # a side is a quarter as wide as the sky
    elif form == smaller.CLEAR:
        if "svg" not in asset.formats or cut or max_px:
            raise AssetError("format=clear takes the solid square out from behind an svg icon, by itself: not with cut or max_px.")
    elif form == smaller.MP3:
        if asset.kind != "audio":
            raise AssetError(f"Only a sound can become mp3, and this is a {asset.kind}.")
        if data["style"].get("engine") not in (None, "web", "godot", "roblox", "other"):
            raise AssetError(f"mp3 makes a download smaller. {data['style']['engine'].capitalize()} packs its sounds itself when the game is built, so keep the file as it comes.")
    elif form == "webp" and asset.kind == "model":
        raise AssetError("The pictures inside a model can become jpg, not webp: not every engine reads that in a model.")
    elif form and (asset.kind not in (*labels.PICTURES, "model") or any(f in ("svg", *labels.FONT_EXT) for f in asset.formats)):
        raise AssetError(f"Only a picture can become {form}, and this is a {asset.kind}.")
    if form in smaller.FORMATS and data["style"].get("engine") not in (None, "web", "godot", "other"):
        raise AssetError(f"jpg and webp make a download smaller. {data['style']['engine'].capitalize()} packs its pictures itself when the game is built, so keep the file as it comes; max_px still helps.")
    if (max_px or form) and plays:
        raise AssetError("A sheet with animations keeps its size and format: play goes by its pixels.")
    if max_px and asset.kind not in (*labels.PICTURES, "model") and not form.startswith(cube.CUBE):
        raise AssetError(f"max_px is for pictures and models, and this is a {asset.kind}.")
    if form:
        fmt = ""
    if pieces and not cut:
        raise AssetError("pieces names the parts to keep of a sheet that is cut, so give cut too.")
    if plays and (not cut or pieces):
        raise AssetError("play needs cut, so its numbers mean something, and names the frames itself, so leave pieces out. " + play.HOW)
    if cut and asset.kind not in ("sprite", "tileset", "ui", "background"):
        raise AssetError(f"Only a picture can be cut, and this is a {asset.kind}.")
    if moves and fmt not in ("", "glb"):
        raise AssetError("Animations can only be put on a character as glb.")
    if moves:
        fmt = "glb"
    if asset.kind == "model" and not fmt:
        fmt = "fbx" if data["style"].get("engine") == "unity" and "fbx" in asset.formats and not clips and not max_px and not form else "glb"
    if (clips or max_px) and asset.kind == "model" and fmt != "glb":
        raise AssetError("clips and max_px work on a model as glb.")
    files, added, took, cut, made_from, more = _fetch(source, asset, other, fmt, resolution, clips, cut, pieces, plays, max_px, form, sound=sound, png=data["style"].get("engine") in NO_WEBP)
    if form in (smaller.MP3, smaller.CLEAR) and not made_from:  # it was small enough, or see-through as it comes
        form = ""
    changed = [f"turned from {'fbx' if 'fbx' in asset.formats else 'obj'} into glb with Blender"] if asset.kind == "model" and fmt == "glb" and asset.formats and "glb" not in asset.formats else []
    if "gif" in asset.formats:
        changed.append("GIF turned into a sprite sheet with its frame times" if "sheet.json" in files else "GIF turned into PNG")
    if "flac" in asset.formats and form != smaller.MP3:
        changed.append("FLAC turned into WAV")
    if plays:
        changed.append("animations made of its frames")
    elif cut:
        count = len(files) - (sheets.PARTS in files)
        changed.append(f"cut into {count} pieces" if count > 1 else "one piece cut out of the sheet")
    if other:
        changed.append(f"animations added from {other[1].title}")
    if more["kept"]:
        changed.append("some of its animations left out")
    if max_px or form:
        changed.append("six square pictures made of the wide sky, without its real light" if form.startswith(cube.CUBE) else "pictures made smaller" if max_px else "the square behind it taken out" if form == smaller.CLEAR else f"turned into {form}")
    if more.get("png"):
        changed.append("its WebP pictures turned into png, which this engine reads in a model")
    if more["healed"]:
        changed.append("some broken points put right, so games draw it")
    if more["mended"]:
        changed.append("its colors and materials put right, so games show them as they were made" if asset.ref.get("screen_colors") else "its materials of an old kind turned into today's")
    changed += more["heard"]
    if more["bones"]:
        changed.append("a skeleton made for it")
    if made_from and any(f.lower().endswith(labels.FONT_EXT) for f in files):
        changed.append("one wrong entry in its character table put right, so browsers open it")
    entry = {"status": "placeholder"} | _record(source, asset, proof, ", ".join(changed))
    if other:
        entry["moves"] = _record(*other, f"fitted to {asset.title}") | {"clips": added, "asked": took} | ({"lacks": more["lacks"]} if more["lacks"] else {})
    if cut:
        entry["cut"] = {"cut": cut} | ({"pieces": pieces} if pieces else {})
    if more.get("png"):
        entry["png_pictures"] = True
    if plays:
        entry["play"] = plays
    if more["kept"]:
        entry["kept_clips"] = more["kept"]
    entry |= {k: v for k, v in {"max_px": max_px, "picture_format": form, "sound": sound}.items() if v}
    if made_from:
        entry["made_from"] = made_from
    if why:
        entry["why"] = why
    model = next((c for f, c in files.items() if f.endswith(".glb")), None)
    if model and (own := _clips(model)):
        entry["clips"] = own  # the names the game code plays them by
    if asset.kind in ("texture", "hdri", "model") and asset.source in ("polyhaven", "ambientcg") or resolution != "1k":
        entry["resolution"] = resolution
    with net.locked(root):
        data = load(root)  # it can have changed during the download
        _check_free(root, data, slot, replace)
        for _, a, p in filter(None, ((source, asset, proof), other)):
            _check_allowed(data, a, p)
        labeled = labels.apply(sources.narrowed(asset), labels.load())
        kind = labeled.narrow or labeled.kind
        # The kind decides the folder. A picture swapped for another, or the same slot in another option, must stay where the game loads it.
        name = slot.rpartition("/")[2]
        used = data["assets"].get(slot) or next((e for k, e in data["assets"].items() if k.rpartition("/")[2] == name), None)
        if used and used["kind"] in labels.LABEL_KINDS and labels.is_picture(asset) and not any(f.endswith(labels.FONT_EXT) for f in used["files"]):
            kind = used["kind"]
        elif used and used["kind"] in ("audio", "voice") and asset.kind == "audio":  # a sound swapped for another stays where the game plays it
            kind = used["kind"]
        elif used and used["kind"] in ("model", "animation") and asset.kind == "model":  # so does a model, like clips placed before 0.15 as models
            kind = used["kind"]
        elif kind == "voice" and re.match(r"(sfx|sound|fx)([-_]|$)", name):  # "creature hurt" as sfx-hit: with the other sounds
            kind = "audio"
        elif kind == "sprite" and re.match(r"(icon|ui|button|btn)([-_]|$)", name):  # icons from two makers, one of them listed as a sprite
            kind = "ui"
        if kind == "model" and labeled.narrow == "animation":  # clips kept in models/: still clips for the fit check
            entry["animation"] = True
        return *_place(root, data, slot, kind, files, entry, lod_setting, lod_notes), asset, proof


def _model_copies(root, slot, kind, build, *, pending=None):
    """Build from the original. The caller holds the project lock."""
    data = load(root)
    entry = data["assets"].get(slot)
    if kind == "lod" and entry and entry["status"] == "final":
        # Final art carries the attribution supplied to asset_finalize instead of a source check.
        if not all(entry.get(key, "").strip() for key in ("author", "license", "source")):
            raise AssetError(f"Slot {slot} needs an author, license and source for its final art.")
    elif not entry or entry["status"] != "placeholder" or not entry.get("license_check"):
        raise AssetError(f"Slot {slot} does not hold a license-checked placeholder.")
    originals = original_files(entry)
    if entry["kind"] != "model" or entry.get("animation") or len(originals) != 1 or not originals[0].endswith(".glb"):
        if kind == "lod":
            if any(path.lower().endswith(".fbx") for path in originals):
                raise AssetError("LOD generation cannot convert FBX in place. Place a GLB in a separate slot "
                                 'with format="glb" and check its textures and animations first.')
            raise AssetError(f"Slot {slot} needs a single GLB model with a mesh.")
        raise AssetError(f"Slot {slot} needs a single static GLB model.")
    original = originals[0]
    source = inside(root, original)
    if not source.is_file():
        raise AssetError(f"{original} is missing. Restore it before making a copy.")
    if pending:
        # Only the in-memory copy gets the old hashes, for the same edit and
        # ownership checks as a manual regeneration.
        entry["files"].update(pending)
    _unchanged(root, entry, slot)

    def path(i):
        suffix = f".lod{i}.glb" if kind == "lod" else ".atlas.glb"
        return original.removesuffix(".glb") + suffix

    if kind == "lod":
        previous = pending or [level["path"] for level in _lods(entry)]
    else:
        previous = [entry["atlas"]["path"]] if "atlas" in entry else []
    managed = set()
    for i, rel in enumerate(previous, 1):
        if rel != path(i) or rel not in entry["files"]:
            raise AssetError(f"Slot {slot} has inconsistent {kind} paths. Nothing was changed.")
        managed.add(rel)

    def check_target(rel):
        if (root / rel).is_symlink() or (inside(root, rel).exists() and rel not in managed):
            raise AssetError(f"{rel} already exists and is not a managed copy. Nothing was changed.")

    check_target(path(1))
    copies, report = build(source.read_bytes())
    if not copies:
        return [], report, entry.get("credit", "")
    if not source.is_file():
        raise AssetError(f"{original} disappeared. No copy was saved.")
    _unchanged(root, entry, slot)
    files, records = {}, []
    for i, (result, details) in enumerate(copies, 1):
        rel = path(i)
        files[rel] = result
        records.append({"path": rel} | details)
    for rel in managed | files.keys():
        check_target(rel)
    gone = managed - files.keys()
    obsolete = [rel + end for rel in gone for end in ("", ".meta")]
    if any((root / rel).is_symlink() for rel in obsolete):
        raise AssetError(f"Slot {slot} has a linked file. Nothing was changed.")
    for rel in gone:
        del entry["files"][rel]
    entry[kind] = records[0]
    if kind == "lod":
        if len(records) > 1:
            entry["additional_lods"] = records[1:]
        else:
            entry.pop("additional_lods", None)
    with all_or_nothing(root, [*files, *obsolete]):
        for rel, result in files.items():
            net.write_atomic(inside(root, rel), result)
            entry["files"][rel] = hashlib.sha256(result).hexdigest()
        for rel in obsolete:
            inside(root, rel).unlink(missing_ok=True)
        if kind == "lod" and data["style"]["engine"] == "web":
            _save_paths(root, data)
        _save_manifest(root, data)
        _save_credits(root, data)
    return records, report, entry.get("credit", "")


@exclusive
def make_lods(root, slot, ratios, *, models=None, review=None):
    """Build every level from the same source and replace the old set in one step."""
    lod.check_ratios(ratios)
    return _make_lods(root, slot, ratios, models=models, review=review)


def _make_lods(root, slot, setting, *, models=None, pending=None, review=None):
    def build(data):
        ratios = lod.automatic_ratios(data) if setting == "auto" else setting
        copies, skipped = [], []
        last_count = None
        for ratio in ratios:
            try:
                result, before, after = lod.simplify(data, ratio)
            except lod.NoReduction as error:
                if not copies and ratio == ratios[-1]:
                    if len(ratios) == 1:
                        raise
                    raise AssetError(f"No savings at ratios {ratios}. {error}") from error
                skipped.append(ratio)
                continue
            except AssetError as error:
                if len(ratios) == 1:
                    raise
                raise AssetError(f"Failed at ratio {ratio}. {error}") from error
            if last_count is not None and after >= last_count:
                skipped.append(ratio)
                continue
            last_count = after
            copies.append((result, {"ratio": ratio, "original_triangles": before, "triangles": after,
                                    "original_bytes": len(data), "bytes": len(result), "modified": "Mesh simplified"}))
        if review is not None:
            review.apply(data, copies)
            # After a retry, an earlier duplicate could become a distinct level on restore.
            ratios = [level["ratio"] for _, level in copies]
        if len(ratios) > 1:
            copies[0][1]["ratios"] = ratios  # regeneration targets for asset_restore
        if models is not None:  # render these bytes after the project lock is released
            models.append(data)
            models.extend(result for result, _ in copies)
        return copies, skipped

    return _model_copies(root, slot, "lod", build, pending=pending)


@exclusive
def make_atlas(root, slot, *, join_meshes=False):
    """Pack compatible material maps into a copy of the slot's model."""
    def build(data):
        result, details = atlas.pack(data, join_meshes=join_meshes)
        if details["draws"] >= details["original_draws"] and details["bytes"] >= details["original_bytes"]:
            return [], details
        modified = "Textures packed into atlases: " + ", ".join(details["maps"])
        if join_meshes and details["mesh_draw_savings"]:
            modified += ". Joined meshes"
        details = details | {"modified": modified}
        return [(result, details)], details

    copies, details, credit = _model_copies(root, slot, "atlas", build)
    return copies[0]["path"] if copies else None, details, credit


def _names_page(text, page):
    """Whether text names this very page, not one whose address only begins or ends the same. http, www and a last slash make no difference."""
    if "://" not in page:
        return False
    page = re.sub(r"^\w+://(www\.)?", "", page).rstrip("/")
    return bool(re.search(rf"(?<![\w.-])(?:www\.)?{re.escape(page)}/?(?![\w/?&=%~+@-]|[.:]\w)", text, re.I))


def _credit_kept(old, files, title, author, license, source):
    """What the record of final art says about credit. A changed copy of the work that was there still owes that work its line."""
    said = _owed(title, author, license, source)
    if not _names_page(source, old["source"]):
        return said  # another work
    out = {k: old[k] for k in ("made", "license_check", "moves", "stated_author") if old.get(k)}
    before = old.get("changed", "")
    line = old.get("credit", "").removesuffix(f" ({before})")
    maker = _credited(old)
    if said and not (line and old.get("license_check")):  # no line yet, or only what the user said before: the newest word counts
        line, maker = said["credit"], author
        out.pop("license_check", None)  # it was about another license, and would keep a later correction out
        out.pop("stated_author", None)
    if not line:
        return out
    same = {hashlib.sha256(c).hexdigest() for c in files.values()} <= {old["files"][rel] for rel in original_files(old)}  # a lighter copy beside it is a change
    now = [] if same else ["changed for this game"]
    changed = ", ".join(dict.fromkeys([*filter(None, before.split(", ")), *now]))
    return out | ({"credited": maker} if maker != author else {}) | {"credit": line + (f" ({changed})" if changed else "")} | ({"changed": changed} if changed else {})


@exclusive
def _shape(files, model, repair):
    """What to say about the shape of a model. With repair it is mended in files."""
    if repair:
        try:
            files[model], found = shape.mended(files[model])
        except AssetError as e:
            raise AssetError(f"{e} Nothing was replaced. Leave repair out to place it as it is.") from None
        return [f"Repaired in the game's copy: {done}. Their own file is as it was. An opening wider than about a twelfth of the model stays open. Look at it in the game." if (done := shape.told(found, every=True))
                else "Nothing was wrong with its shape, so repair changed nothing."]
    try:
        wrong = shape.told(shape.faults(files[model]))
    except AssetError as e:
        return [f"Its shape wasn't checked for faults. {e}"]
    return [f"Its shape has faults: {wrong}. Tell the user, and with their yes call asset_finalize again with repair=true: that mends the copy in the game, and their own file stays as it is. "
            "Meant to be seen from the inside, like a room or a sky? Then leave it."] if wrong else []


def finalize(root, slot, path, author, license, source, title="", same_feet=False, *, repair=False, lod_setting=None):
    """Swaps a placeholder for the real art, in the same place. repair: mends the shape of a model. same_feet: moves the drawing in its picture, or the model on its pivot, so it stands where the old one stood.
    -> (files, lines about where it stands)"""
    lod.check_setting(lod_setting)
    data = load(root)
    old = data["assets"].get(slot)
    if not old:
        raise AssetError(f"No slot called {slot}. Slots: {', '.join(data['assets']) or 'none'}.")
    if not (author.strip() and license.strip() and source.strip()):
        raise AssetError("author, license and source are all required, for example: Sam Lee / owned by the studio / made in Blender.")
    _unchanged(root, old, slot, stays=True)
    new = Path(path)
    if new.is_file():
        files = {new.name: new.read_bytes()}
    elif new.is_dir():
        files = {p.relative_to(new).as_posix(): p.read_bytes() for p in sorted(new.rglob("*")) if p.is_file() and not p.name.startswith(".")}
    else:
        raise AssetError(f"No such file or folder: {path}")
    model = next((f for f in files if f.lower().endswith(".glb")), None) if old["kind"] in ("model", "animation") else None
    if repair and not model:
        raise AssetError("repair is for models as glb. Nothing was replaced.")
    faults = _shape(files, model, repair) if model else []
    more, said, stood, cut = {}, list(faults), old.get("stood"), old["cut"]["cut"] if old.get("play") else ""
    if old["kind"] == "sprite":
        if not stood and (before := [rel for rel in old["files"] if rel.endswith(feet.KINDS)]) and len(before) == 1 and inside(root, before[0]).exists():
            stood = feet.stand({before[0]: inside(root, before[0]).read_bytes()}, cut)
        found = feet.compare(stood, files, cut)
        if same_feet and not found:
            raise AssetError("Can't tell where the feet are: that takes one png or webp with a see-through background, old and new, and sheets with the same rows and columns. Nothing was replaced.")
        if found:
            said = feet.told(found, same_feet)
            if found["off"] and same_feet:
                files = feet.moved(found)
            elif found["off"]:
                more["stood"] = stood  # for when the user says yes: the old picture is gone by then
    elif old["kind"] == "model" and model:
        there = next((inside(root, rel) for rel in original_files(old) if rel.endswith(".glb")), None)
        was = there.read_bytes() if there and there.exists() else b""
        found = swap.compare(stood or (swap.stand(was) if was else None), files[model])
        said = faults + (swap.lost(was, files[model]) if was else [])
        if same_feet and not found:
            raise AssetError("Can't tell how the old or the new model stands. Nothing was replaced. Leave feet out and set the offset in the game.")
        if found:
            said = swap.told(found, same_feet) + said
            if found["off"] and same_feet:
                files[model] = swap.right(files[model], found)
            elif found["off"] or found["lies"]:
                more["stood"] = stood or swap.stand(was)  # for when the user says yes, or exports it again: the old model is gone by then
    elif same_feet:
        raise AssetError(f"feet is for sprites and for models as glb, and slot {slot} holds a {old['kind']}. Nothing was replaced.")
    again = old.get("play") and len(files) == 1
    if again:  # a new sheet: its animations are made again
        there = next((inside(root, rel) for rel in old["files"] if rel.endswith(f"/{play.SHEET}")), None)
        if there and there.exists() and (had := sheets.picture_in({there.name: there.read_bytes()}).size) != (has := sheets.picture_in(files).size):
            if more.get("stood") and found["size"] == had and feet.cut_off(found) <= 0:
                raise AssetError(f"Nothing was replaced yet. The new sheet is {has[0]}x{has[1]}px and the one in slot {slot} is {had[0]}x{had[1]}px, with the same frames and more air around the drawings. "
                                 "Tell the user, and with their yes call asset_finalize again with feet=true: the frames get their old size, with the feet where they were, and their file stays as it is.")
            raise AssetError(f"The new sheet must have its frames in the same places: it is {has[0]}x{has[1]}px and the one in slot {slot} is {had[0]}x{had[1]}px. "
                             "For another layout, give a folder with the sheet and its animations, with the same file names.")
        more |= {k: old[k] for k in ("cut", "play")}
    # Compare what the code loads before and after; the paths are the promise slots make.
    option, _, name = slot.rpartition("/")
    before = {rel.removeprefix(f"{_folder(data, option, old['kind'])}/{name}") for rel in original_files(old) if rel.rpartition("/")[2] not in WRITTEN}
    after = {"." + n.rsplit(".", 1)[-1] for n in files} if len(files) == 1 else {"/" + n for n in files}
    if not again and not before <= after:
        raise AssetError(f"The new art must keep the same file names and types, or the game's paths break. Slot {slot} has: {', '.join(sorted(old['files']))}. "
                         f"Missing from the new art: {', '.join(sorted(before - after))}")
    entry = {"status": "final", "title": title or new.stem, "pack": "", "author": author, "license": license, "source": source,
             "replaced": old.get("replaced") or {"title": old["title"], "asset_id": old.get("asset_id", "")} | ({"why": old["why"]} if old.get("why") else {})} | ({"animation": True} if old.get("animation") else {}) | more
    entry |= _credit_kept(old, files, entry["title"], author, license, source)
    if entry.get("credit"):
        said = [*said, f"It asks for credit: the game must show the line in {CREDITS} under 'Credits the game must show'. The user has to know that."]
    elif "credit" in (why := licenses.classify(license)["reason"]):
        said = [*said, f"No credit line was written, look at its license with the user: {why}. For a credit license, give its full name, like CC-BY-4.0."]
    if lod_setting is None:
        lod_setting = old.get("lod_setting")
    placed, _ = _place(root, data, slot, old["kind"], files, entry, lod_setting, said)
    return placed, said


def _by(asset, entry):
    """The asset with the maker's name as the user put it right."""
    return dataclasses.replace(asset, author=entry["author"]) if entry.get("stated_author") else asset


def _credited(a):
    """Who the credit line of a record names. For a changed copy that is the first maker, who can be another than its author: "credited" then."""
    line = a.get("credit", "")
    if a.get("credited") or f'" by {a["author"]} (' in line:
        return a.get("credited") or a["author"]
    # A copy from before 0.87 has only the line: the name ends where the link begins, or words like "made from" and a link.
    named = re.search(r'" by (.+?) \((?=[^()]*://)', line) or re.search(r'" by (.+?) \([^()]*\), ', line)
    return named[1] if named else a["author"]


def _renamed(a, names, page, author):
    """The record with author for a maker from page who goes by one of names, in the record and in its line. What the source states stays beside it."""
    if a.get("moves"):
        a = a | {"moves": _renamed(a["moves"], names, page, author)}
    if not (a["source"] == page or _names_page(a["source"], page) or _names_page(page, a["source"])):
        return a
    out, maker, stated = dict(a), _credited(a), a.get("stated_author")
    theirs = maker in names or stated in names
    if a["author"] in names or theirs and a["author"] == maker:
        out["author"] = author
    if theirs and a.get("credit"):
        out["credit"] = a["credit"].replace(f'" by {maker} (', f'" by {author} (', 1)
        out |= {"credited": author}
    if out.get("credited") == out["author"]:
        del out["credited"]
    if theirs and a.get("license_check"):
        out["stated_author"] = stated or maker
        if out["stated_author"] == author:
            del out["stated_author"]
    return out


def _restated(a, new):
    """The record of final art with what the user says now, and its credit line written again."""
    out, changed = {k: v for k, v in a.items() if k not in ("credit", "credited")} | new, a.get("changed", "")
    if line := _owed(*(out[k] for k in ("title", "author", "license", "source"))).get("credit"):
        out["credit"] = line + (f" ({changed})" if changed else "")
    return out


@exclusive
def correct(root, slot, **given):
    """Puts a wrong credit right and leaves the art alone. given: author, license, source, title; an empty one stays as it is.
    A license and a page that were read at the source are facts, only the maker's name can be wrong there. -> (slots, lines to tell)"""
    data = load(root)
    old = data["assets"].get(slot)
    if not old:
        raise AssetError(f"No slot called {slot}. Slots: {', '.join(data['assets']) or 'none'}.")
    given = {k: v.strip() for k, v in given.items() if v.strip()}
    new, author, maker = {k: v for k, v in given.items() if v != old.get(k)}, given.get("author"), _credited(old)
    names = {old["author"]} | ({old.get("stated_author")} if maker == old["author"] else set())
    if author == old["author"] != maker:  # said again: the line names the same maker, spelled wrong
        new["author"], names = author, {maker, old.get("stated_author")}
    if not new:
        raise AssetError("Nothing to do. For final art, give path. To correct a credit, leave path out and give what is wrong: author, title, license or source.")
    final, checked = old["status"] == "final", bool(old.get("license_check"))
    if no := sorted(new.keys() - ({"author", "title", "license", "source"} if final and not checked else {"author", "title"} if final else {"author"})):
        raise AssetError(f"The {' and '.join(no)} of slot {slot} can't be corrected: this tool took that from the source when it checked the license. "
                         "If it is other art, use asset_place with replace=true, or asset_finalize with a path. Nothing was changed.")
    before, made = dict(data["assets"]), data.get("made_from", {})
    said_same = lambda m: isinstance(m, dict) and all(m.get(k) == old.get(k) for k in ("title", "author", "license", "source"))
    from_it = [rel for rel, m in made.items() if final and not checked and said_same(m)]
    nobody = str(author).lower() in ("unknown", "anonymous")
    if "author" in new and nobody:  # no name to put right elsewhere
        data["assets"][slot] = _renamed(old, names - {None}, old["source"], author)
    elif "author" in new:  # one maker on one page: the same mistake wherever their art is
        data["assets"] = {k: _renamed(a, names - {None}, old["source"], author) for k, a in data["assets"].items()}
        for rel, m in made.items():
            if isinstance(m, dict) and m.get("author") and m.get("source"):
                made[rel] = _renamed(m, names - {None}, old["source"], author)
    if final and not checked:  # all of it is what the user said, so the line is written again
        data["assets"][slot] = _restated(data["assets"][slot], new)
        for rel in from_it:
            made[rel] = _restated(made[rel], new)
    elif "title" in new:
        data["assets"][slot] = data["assets"][slot] | {"title": new["title"]}
    if data["assets"][slot].get("credit") and _credited(data["assets"][slot]).lower() in ("unknown", "anonymous"):
        raise AssetError("This license asks for credit, so the art needs the name of its maker. Nothing was changed.")
    save(root, data)
    now, said = data["assets"][slot], []
    if now.get("credit"):
        said.append(f"The game must show this line, which is in {CREDITS}: {now['credit']}")
    elif final and "credit" in (why := licenses.classify(now["license"])["reason"]):
        said.append(f"No credit line was written, look at its license with the user: {why}. For a credit license, give its full name, like CC-BY-4.0.")
    if (named := _credited(now)) != now["author"]:
        said.append(f"The line names {named}, who made the work this was made from. Only if that is the same maker as {now['author']}: give the same author again, and the line is corrected too.")
    if now.get("stated_author"):
        said.append(f"Its source says {now['stated_author']}. That stays in {MANIFEST}, and art placed from there later gets that name again.")
    return [k for k, a in data["assets"].items() if a != before[k]], said


FITS = 0.9  # share of an animation's bones a character must have for its clips to play


def _clips(data):
    try:
        return [c[0] for c in glb.motion(data)["clips"]]
    except (AssetError, ValueError, KeyError, IndexError, TypeError, struct.error):
        return []


def _motion(root, entry):
    """What the slot's .glb holds (clips, body, bones), or None when it has no .glb that can be read."""
    for rel in original_files(entry):
        if rel.endswith(".glb"):
            try:
                return glb.motion(inside(root, rel).read_bytes())
            except (AssetError, OSError, ValueError, KeyError, IndexError, TypeError, struct.error):
                return None
    return None


def _reach(root, entry):
    """glb.bounds of a slot's model as a clip begins, or None when it can't be read."""
    for rel in entry["files"]:
        if rel.endswith(".glb"):
            try:
                return glb.bounds(inside(root, rel).read_bytes(), True)
            except (AssetError, OSError, ValueError, KeyError, IndexError, TypeError, struct.error):
                return None
    return None


def _round(v):
    return f"{v + 0:.3g}" if abs(v) >= 0.0005 else "0"


MANY_TRIANGLES = 100_000  # in one model


def drawn(root, entry):
    """-> (how many pieces an engine draws one by one for a placed model, how many triangles), or None when that can't be read here"""
    try:
        for file in (root / f for f in original_files(entry)):
            if file.suffix.lower() == ".fbx":
                return fbx.cost(file.read_bytes())
            if file.suffix.lower() == ".glb":
                return glb.drawn_apart(data := file.read_bytes()), glb.triangles_drawn(data)
    except Exception:  # a damaged file must not hide the rest of the answer
        pass
    return None


def _heavy(root, entry, said=()):
    if (cost := drawn(root, entry)) and cost[1] > MANY_TRIANGLES and not any(f"{cost[1]:,} triangles" in line for line in said):
        return [f"It has {cost[1]:,} triangles, a lot for one thing in a game: asset_lod makes a lighter copy of a glb, or pick a lighter one (max_triangles in asset_search)."]
    return []


def measures(root, slot):
    """Lines on how big a model is, where its pivot sits, and whether it goes with the other models of its look."""
    data = load(root)
    entry = data["assets"][slot]
    if entry["kind"] != "model":
        return []
    if not (reach := _reach(root, entry)):
        cost = drawn(root, entry)
        return ([glb.pieces(cost[0])] if cost and cost[0] > glb.MANY else []) + _heavy(root, entry)
    (low, high), size = reach, [b - a for a, b in zip(*reach, strict=True)]
    middle = all(abs(low[k] + high[k]) <= 0.1 * max(size[0], size[2]) for k in (0, 2))
    tall = size[1] or 1
    place = "on the floor" if abs(low[1]) <= 0.05 * tall else "at half its height" if abs(low[1] + high[1]) <= 0.1 * tall else f"{_round(abs(low[1]))} {'above its lowest point' if low[1] < 0 else 'under its lowest point'}"
    out = [f"Size: {_round(size[0])} wide, {_round(size[1])} high, {_round(size[2])} deep (x, y, z in the file's own units, as it stands). Its pivot is {place}, {'in the middle' if middle else 'not in the middle'}: "
           f"x {_round(low[0])} to {_round(high[0])}, y {_round(low[1])} to {_round(high[1])}, z {_round(low[2])} to {_round(high[2])}."]
    file = next(inside(root, rel) for rel in entry["files"] if rel.endswith(".glb"))
    model = file.read_bytes()
    web = data["style"].get("engine") == "web"
    if faces := glb.facing(model):
        out.append(f"It faces {faces}." + ("" if not web else " lookAt() of three.js turns that side to a target." if faces == "+z" else
                                          f" lookAt() of three.js turns +z to a target, so put it in a Group, turned {'half' if faces == '-z' else 'a quarter'} around, and turn the group."))
    out += glb.costs(model)
    if web:
        out += glb.needs(model)
        if 2**20 < len(model) <= 5 * 2**20 and (few := sum(glb.triangles(model))) < 6000:  # a cow of 3,000 triangles was 2.6 MB
            much, why = f"It is {len(model) / 2**20:.1f} MB for only {few:,} triangles", ""
            if glb.weighs(model) * 2 > len(model):
                smaller_by = [] if glb.packed_pictures(model) else ([] if entry.get("max_px", 9999) <= 512 else ["max_px=512"]) + ([] if entry.get("picture_format") else ["format=jpg"])
                why = ". Its pictures are most of that" + (f", and {' or '.join(smaller_by)} makes them smaller" if smaller_by else "")
            elif len(entry.get("clips", [])) > 1:
                why = ". Its animations are most of that" + (", and clips with only the ones the game plays makes it lighter" if not entry.get("kept_clips") else "")
            out.append(f"{much}{why}.")
        if len(model) > 5 * 2**20:
            pictures, better, packed = glb.weighs(model), [] if entry.get("max_px", 9999) <= 1024 else ["max_px=1024"], glb.packed_pictures(model)
            better += [] if entry.get("picture_format") else ["format=jpg"]
            out.append(f"It is {len(model) / 2**20:.0f} MB, a lot for a web game. " + (
                f"Its pictures are {pictures / 2**20:.0f} MB of that" + (", in a packed format (KTX2) that the tool can't make smaller. Pick a lighter one." if packed else f": place it again with replace=true, {' and '.join(better)}." if better else ", already made smaller. max_px=512 makes them smaller still.") if pictures * 2 > len(model) else
                f"Its {sum(glb.triangles(model)):,} triangles and its animations are most of that. " + (f"asset_lod with ratios=[{max(0.05, round(lod.LIGHT * 4 / few, 2))}] writes a lighter copy beside it, which the game can load instead. Or " if (few := sum(glb.triangles(model))) > lod.LIGHT * 8 else "To make it lighter, ") + ("keep only the clips the game plays (clips), or " if entry.get("clips") and not entry.get("kept_clips") else "") + "pick a lighter one (max_triangles in asset_search)."))
    out += _heavy(root, entry, out)
    look = slot.rpartition("/")[0]
    others = [max(b - a for a, b in zip(*r, strict=True)) for k, a in data["assets"].items() if k != slot and k.rpartition("/")[0] == look and a["kind"] == "model" and (r := _reach(root, a))]
    if len(others) > 2:
        usual, mine = sorted(others)[len(others) // 2], max(size)
        if usual and mine and not 1 / 20 < mine / usual < 20:
            out.append(f"That is about {round(usual / mine) if mine < usual else round(mine / usual)} times {'smaller' if mine < usual else 'bigger'} than the other models here: scale it in the game.")
    return out


def standing(root, slot):
    """Where the feet of a character's sheet are in each frame: for its shadow, and for drawing who stands lower in front."""
    entry = load(root)["assets"][slot]
    if entry["kind"] != "sprite" or not re.search(r"walk|run|idle|move", entry.get("play", ""), re.I):
        return []
    try:
        sheet = {rel: inside(root, rel).read_bytes() for rel in entry["files"] if rel.endswith(feet.KINDS)}
    except OSError:
        return []
    if not (found := feet.stand(sheet, entry["cut"]["cut"])):
        return []
    spots = [tuple(map(float, one.partition(":")[2].split(","))) for one in found["feet"].split()]
    x, y = (sorted(s[k] for s in spots)[len(spots) // 2] for k in (0, 1))
    many = sum(abs(s[1] - y) <= 1 and abs(s[0] - x) <= 2 for s in spots)
    return [f"In a frame of {found['cut']} its feet are at {x:g},{y:g} from the top left" + ("." if many == len(spots) else f" in most frames ({many} of {len(spots)}).") + " Put its shadow there, and sort by that line."]


CODE = {".js", ".mjs", ".ts", ".jsx", ".tsx", ".vue", ".svelte", ".html", ".css", ".json", ".gd", ".tscn", ".tres", ".cs", ".py", ".lua", ".rs", ".go", ".java", ".kt", ".cpp", ".h", ".hx", ".yaml", ".yml", ".toml", ".xml", ".txt"}
NOT_CODE = {"node_modules", "dist", "build", "out", "target", "vendor", "__pycache__", "venv", MANIFEST, PATHS, "package-lock.json"}


def _pieced(name, code):
    """Whether the code puts names like this one together, as in 'sfx-' + what or `${who}-weapon`."""
    cuts = [m.start() for m in re.finditer(r"[-_]", name)]
    return any(re.search(re.escape(name[:i + 1]) + r"""['"`$%{]""", code) or re.search(r"""['"`}]""" + re.escape(name[i:]) + r"""['"`$.]""", code) for i in cuts)


def weights(root, data):
    """{slot: the bytes of its files that are there}"""
    return {slot: sum(p.stat().st_size for rel in a["files"] if (p := inside(root, rel)).is_file()) for slot, a in data["assets"].items()}


def unused(root, data):
    """Slots whose name no file of the game's code has in it, also not written as one word or put together from parts. Unity names art by ids in its scenes, so not there. None: can't be told."""
    if data["style"].get("engine") not in ("web", "godot", "other") or not data["assets"]:
        return None
    names = {re.sub(r"[-_]", "", k.rpartition("/")[2]): [] for k in data["assets"]}
    for k in data["assets"]:
        names[re.sub(r"[-_]", "", k.rpartition("/")[2])].append(k)
    left, seen, todo, art = set(names), 0, [root], inside(root, data["style"]["asset_dir"])
    try:
        while todo and left:
            folder = todo.pop()
            for p in sorted(folder.iterdir()):
                if p.name.startswith(".") or p.name in NOT_CODE or p == art or p.is_symlink():
                    continue
                if p.is_dir():
                    todo.append(p)
                elif p.suffix.lower() in CODE and p.stat().st_size < 2**20:
                    seen += 1
                    if seen > 3000:
                        return None  # too much to read for a hint
                    raw = p.read_text(encoding="utf-8", errors="replace").lower()
                    text = re.sub(r"[-_]", "", raw)
                    # walk-000 and the others of a row: the code counts the number up, so 'walk' is enough.
                    left = {n for n in left if n not in text and not (len(row := re.sub(r"\d+$", "", n)) > 2 and row != n and re.search(rf"""['"`/]{re.escape(row)}['"`$]""", text)) and not any(_pieced(k.rpartition("/")[2], raw) for k in names[n])}
    except OSError:  # a folder it may not read, or a file a build just took away: no hint, and the rest of the audit goes on
        return None
    return sorted(k for n in left for k in names[n]) if seen else None


def fits(root, slot):
    """Lines that say which of the game's characters an animation's clips fit, or which of its animations fit a character.
    Clips play only on a skeleton with the same bones; for anything else, place can put them on the character."""
    data = load(root)
    entry = data["assets"][slot]
    mine = _motion(root, entry)
    if entry["kind"] == "animation" and not mine:
        return ["Its skeleton can't be read from this format, so the tool can't say which characters it fits. The glb version can be checked."]
    if not mine or not mine["joints"]:
        return []

    def clips(e):
        """An animation, also one kept in models/ because it was placed there before. Never judged by the clips in its file:
        a rigged character can carry many, and the user may have labeled it a model."""
        return e["kind"] == "animation" or e.get("animation", False)
    animation = clips(entry)
    out = []
    if animation:
        names = [c[0] for c in mine["clips"]]
        out.append(f"{len(names)} clips: {', '.join(names)}")
    others = [(k, m) for k, e in data["assets"].items()
              if k != slot and e["kind"] in ("model", "animation") and (m := _motion(root, e)) and m["joints"] and clips(e) != animation]
    if not others:
        return out
    me = set(mine["joints"])

    def share(clips, character):
        """How many of the bones the clips move the character has."""
        return len(clips & character) / len(clips)
    score = sorted(((share(me, set(m["joints"])) if animation else share(set(m["joints"]), me), k) for k, m in others), reverse=True)
    good = [k for s, k in score if s >= FITS]
    what = "characters" if animation else "animations"
    if good:
        out.append(f"Placed {what} with the same skeleton: {', '.join(good)}.")
    else:
        best, closest = score[0]
        out.append(f"None of the placed {what} has the same skeleton (closest: {closest}, {best:.0%} of the bones). The clips won't play on "
                   f"{'them' if animation else 'it'} as they are. asset_place with the character, moves=<id of the animation> and clips puts them on it, if both have two arms and two legs, or both go on four legs.")
    return out


ROBLOX_TRIANGLES = 20_000  # in one mesh: https://create.roblox.com/docs/art/modeling/specifications
NO_WEBP = ("unity", "unreal", "roblox")  # their importers don't read WebP pictures inside a model (EXT_texture_webp)
ROBLOX_REFUSES = (".svg", ".webp", ".gif", ".hdr", ".exr")  # it takes png, jpg, bmp and tga


def for_roblox(root, slot):
    """Lines on getting a slot's files into Roblox Studio, and on what it won't take as it is."""
    data = load(root)
    if data["style"].get("engine") != "roblox":
        return []
    entry, out = data["assets"][slot], ["Roblox can't load files from the project folder: bring them in with File > Import in Studio."]
    for rel in entry["files"]:
        if rel.endswith(".glb"):
            try:
                heavy = max(glb.triangles(inside(root, rel).read_bytes()), default=0)
            except (AssetError, OSError, ValueError, LookupError, TypeError, AttributeError, struct.error) as e:  # it is placed already: an odd file is no reason to fail
                out.append(f"Can't count the triangles of {rel} ({type(e).__name__}): look at it in Studio. Roblox takes {ROBLOX_TRIANGLES:,} in one mesh.")
                continue
            if heavy > ROBLOX_TRIANGLES:
                out.append(f"TOO HEAVY for Roblox: one mesh in {rel} has {heavy:,} triangles and the limit is {ROBLOX_TRIANGLES:,}. Pick a lighter one: asset_search with max_triangles={ROBLOX_TRIANGLES}.")
    if wrong := [rel for rel in entry["files"] if rel.lower().endswith(ROBLOX_REFUSES)]:
        out.append(f"Roblox takes pictures only as png, jpg, bmp or tga, so not {', '.join(wrong)}." + (" Place this sky again with format=cube and replace=true: Roblox wants it as six pictures." if entry["kind"] == "hdri" else ""))
    return out


@exclusive
def remove(root, *slots):
    """Takes placeholders out of the game: their files and their records, all of them or none. Final art is the user's own and stays. -> [removed files]"""
    data, gone = load(root), []
    for slot in slots:
        entry = data["assets"].get(slot)
        if not entry:
            raise AssetError(f"No slot called {slot}. Slots: {', '.join(data['assets']) or 'none'}. Nothing was removed.")
        if entry["status"] == "final":
            raise AssetError(f"Slot {slot} holds final art, which this tool doesn't delete. Remove it by hand if the user wants it gone. Nothing was removed.")
        _unchanged(root, entry, slot)
        gone += entry["files"]
    data["assets"] = {k: a for k, a in data["assets"].items() if k not in slots}
    with all_or_nothing(root, [*gone, *(f"{rel}.meta" for rel in gone)]):
        for rel in gone:
            inside(root, rel).unlink(missing_ok=True)
            inside(root, f"{rel}.meta").unlink(missing_ok=True)
        save(root, data)
    _tidy(root, gone)
    return gone


def _again(root, data, slot):
    """What is missing of one slot, fetched the way it was placed. -> ({path: bytes}, the .meta files Unity needs, [(asset, proof)], what its license check says when that is no longer what the list says)"""
    entry, (option, _, name) = data["assets"][slot], slot.rpartition("/")
    if entry["status"] == "final" or not entry.get("asset_id"):
        raise AssetError("it is final art, which only whoever made it has. Get it from them or from a backup.")
    source, asset, proof = _found(data, entry["asset_id"])
    moves, cut, had = entry.get("moves"), entry.get("cut", {}), {rel: entry["files"][rel] for rel in original_files(entry)}
    other = _found(data, moves["asset_id"]) if moves else None
    fmt = next((e for e in ("fbx", "obj") if any(rel.endswith(f".{e}") for rel in had)), "glb") if asset.kind == "model" else ""
    files, _, _, _, made_from, _ = _fetch(source, asset, other, fmt, entry.get("resolution", "1k"), ", ".join([*((moves.get("asked") or moves["clips"]) if moves else []), *entry.get("kept_clips", [])]), cut.get("cut", ""), cut.get("pieces", ""), entry.get("play", ""),
                                    entry.get("max_px", 0), entry.get("picture_format", ""), sound=entry.get("sound", ""), png=entry.get("png_pictures", False),
                                    tiles=False)  # one that was placed as "frames" was cut before the tiles of its pack counted, or without them
    folder, metas, ours = _folder(data, option, entry["kind"]), {}, set()
    if f"{folder}/{name}/material.tres" in had and "material.tres" not in files:
        files = files | {"material.tres": godot_material(files)}
    if entry.get("material"):
        # The ids its files had, so a material or scene that stayed finds them. Not read from the material: the user can have pointed that at other pictures.
        known = {f"{f}.meta": unity.meta(f, guid) for f, guid in entry.get("unity_ids", {}).items() if not inside(root, f"{folder}/{name}/{f}.meta").exists()}
        more, metas = unity.dress(root, inside(root, f"{folder}/{name}"), files | known, [], None)
        files, metas, ours = files | more, {f"{folder}/{name}/{f}": c for f, c in (metas | known).items()}, {f"{folder}/{name}/{f}" for f in more}
    if entry.get("play"):
        files, more, _ = play.made_for(style_for(data, option), files, cut["cut"], entry["play"], entry.get("unity_ids"))
        metas = {f"{folder}/{name}/{f}": c for f, c in more.items()}
    placed = _where(folder, name, files)
    same = {rel for rel, c in placed.items() if hashlib.sha256(c).hexdigest() == had.get(rel)}
    before = entry.get("made_from") or hashlib.sha256("".join(had[rel] for rel in sorted(had)).encode()).hexdigest()  # a font placed up to 0.57 came as it was
    if made_from and made_from == before:
        same = set(placed)
    if not set(had) - ours <= same or not set(had) <= set(placed):
        raise AssetError("what its source has now is not the same file. asset_place with replace=true takes the new one.")
    today = _today(entry, _record(source, _by(asset, entry), proof, entry.get("changed", "")))
    if other and (theirs := _today(moves, _record(other[0], _by(other[1], moves), other[2], f"fitted to {asset.title}"))):
        today["moves"] = moves | theirs
    if (rel := f"{folder}/{name}/{play.SHEET}.meta") in metas and entry.get("unity_sheet") and not inside(root, rel).exists():
        today["unity_sheet"] = _text_hash(metas[rel])
    return {rel: placed[rel] for rel in had if not inside(root, rel).exists()}, metas, [(asset, proof), *([other[1:]] if other else [])], today


def _today(old, new):
    """What the license check says now, when that is another license than in the list; {} when nothing changed."""
    if (old["license"], old.get("credit", "")) == (new["license"], new.get("credit", "")):
        return {}
    return {k: new.get(k, "") for k in ("license", "license_check", "credit")}


def restore(root):
    """Fetches the files of placeholders that are gone and writes those that are the same as before. Files that are there are never touched.
    -> ([files that are back], {slot: why its files are not})"""
    data = load(root)
    slots = [slot for slot, a in data["assets"].items() if any(not inside(root, rel).exists() for rel in original_files(a))]

    def fetch(slot):
        try:
            return _again(root, data, slot)
        except AssetError as e:
            return str(e)
        except Exception as e:  # one odd entry must not keep the others from coming back
            return repr(e)
    back, failed = [], {}
    for slot, got in zip(slots, net.side_by_side(fetch, slots, 4), strict=True):
        if isinstance(got, str):
            failed[slot] = got
            continue
        with net.locked(root):
            now = load(root)  # it can have changed during the download
            if now["assets"].get(slot) != data["assets"][slot]:
                failed[slot] = "it was changed in the meantime. Try again."
                continue
            files, metas = ({rel: c for rel, c in some.items() if not inside(root, rel).exists()} for some in got[:2])
            now["assets"][slot] |= got[3]
            now["assets"][slot]["files"] |= {rel: hashlib.sha256(c).hexdigest() for rel, c in files.items()}
            try:
                for asset, proof in got[2]:
                    _check_allowed(now, asset, proof)
                with all_or_nothing(root, [*files, *metas]):
                    for rel, content in (metas | files).items():  # the .meta first, so Unity never makes up its own
                        net.write_atomic(inside(root, rel), content)
                    if now != data or not inside(root, CREDITS).exists():
                        save(root, now)
            except AssetError as e:
                failed[slot] = str(e)
                continue
            data["assets"][slot] = now["assets"][slot]
        back += files
    for slot, entry in data["assets"].items():
        if slot in failed:
            continue
        hints = []
        missing = [level["path"] for level in _lods(entry) if not inside(root, level["path"]).is_file()]
        if missing:
            first = entry["lod"]
            setting = f"ratios={first['ratios']}" if "ratios" in first else f"ratio={first['ratio']}"
            hints.append(f"Run asset_lod with {setting} to regenerate {', '.join(missing)}.")
        if (derived := entry.get("atlas")) and not inside(root, derived["path"]).exists():
            option = " with join_meshes=true" if derived.get("join_meshes") else ""
            hints.append(f"Run asset_atlas{option} to regenerate {derived['path']}.")
        if hints:
            failed[slot] = " ".join(hints)
    return back, failed


_HERO = re.compile(r"hero|player|avatar|protagonist|main", re.I)


def one_way_only(data, slot):
    """What to say about a hero of a game seen from above whose sheet never shows it from behind, [] when there is nothing to say."""
    names = re.findall(r"(?:^|,)\s*([\w-]+)", data["assets"][slot].get("play", "").lower())
    look, _, mine = slot.rpartition("/")
    if not _HERO.search(mine) and any(k != slot and k.rpartition("/")[0] == look and (a.get("play") or _HERO.search(k.rpartition("/")[2])) for k, a in data["assets"].items()):
        return []  # the hero is another one, or was placed before this one
    if style_for(data, slot.rpartition("/")[0]).get("view") != "topdown" or not any(re.search(r"walk|run|move", n) for n in names) or any(re.search(r"up|back|north|away|rear", n) for n in names):
        return []
    return ["No walk here goes up. In a game seen from above that feels wrong for the hero: walking up, it should show its back. Look at the sheet for rows that face up and down, and name them walk-up, walk-down and walk-side. "
            "None there? Choose a hero that has them; for a small enemy one side can do."]


def _row_name(slot, there):
    """walk-000 is a frame of walk, when there are more of them."""
    row = re.fullmatch(r"(.+)-(\d{3})", slot)
    return row[1] if row and sum(bool(re.fullmatch(rf"{re.escape(row[1])}-\d{{3}}", s)) for s in there) > 1 else slot


def lacking(data):
    """[line for each look that has nothing in a slot the others fill]. No problem by itself: walls of tiles need more slots than walls of models."""
    def names(some):
        return {_row_name(s, some) for s in some}
    looks = {o: names({k.partition("/")[2] for k in data["assets"] if k.startswith(f"{o}/")}) for o in data.get("options", {})}
    shared = names({k for k in data["assets"] if "/" not in k})
    filled = {o: slots for o, slots in looks.items() if slots}  # one that is still empty is not begun yet
    everything, out = set().union(*filled.values()), []
    for o, slots in filled.items():
        if lacks := everything - slots - shared - set(data["options"][o].get("without", [])):  # what all looks share fills it too
            alone = {s for s in lacks if sum(s in other for other in filled.values()) == 1}
            most = sorted(lacks - alone) if len(filled) > 2 else sorted(lacks)
            if most:
                tiles = [s.partition("/")[2] for s, a in data["assets"].items() if s.startswith(f"{o}/") and a.get("kind") == "tileset"]
                out.append(f"{o}: {', '.join(most)}" + (f" (its tileset{'s' * (len(tiles) > 1)} {', '.join(tiles)} may hold some of these)" if tiles else ""))
    return out


def audit(root, *, tolerate_unreadable=False):
    data = load(root)
    problems, known = [], set()
    for slot, a in data["assets"].items():
        for rel, digest in a["files"].items():
            known.add(rel)
            path = inside(root, rel)
            if not path.exists():
                problems.append(f"missing: {rel} (slot {slot})")
            elif rel != a.get("material"):
                try:
                    if sha(path) != digest:
                        problems.append(f"changed since it was placed: {rel} (slot {slot})")
                except OSError:
                    if not tolerate_unreadable:
                        raise
                    problems.append(f"unreadable: {rel} (slot {slot})")
        if not (a.get("license") and a.get("source")):
            problems.append(f"no license or source: {slot}")
    if data["style"]:
        base = inside(root, data["style"]["asset_dir"])
        for p in sorted(base.rglob("*")) if base.is_dir() else []:
            rel = p.relative_to(root).as_posix()
            if p.is_file() and p.suffix[1:].lower() in TRACKED and rel not in known and not isinstance(data.get("made_from", {}).get(rel), dict):
                problems.append(f"no record of where this came from: {rel}")
    return data, problems
