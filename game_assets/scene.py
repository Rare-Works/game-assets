"""The scene that is open in the user's editor: what is in it, and art put in it.

The panel in the editor does the work, so undo takes it back. The two talk through small files in ~/.game-assets/editors/<editor>/, and nothing listens on the network:
open.json says which game is open and is written again every second or two while the user lets the agent in; <n>.ask is a question, which the panel renames when it takes it; <n>.answer is what it says."""
import collections
import hashlib
import json
import math
import struct
import time
from pathlib import Path

from . import HOME, AssetError, fbx, glb, net, project as games

EDITORS = HOME / "editors"
ALIVE = 120  # seconds since a panel last wrote. Long, because an editor that imports or compiles does nothing else
TAKEN = 30  # seconds a panel has to take a question
DONE = 240  # and to answer it: the first import of a big model takes a while
KNOWN = ("unity", "godot", "unreal", "blender")
SWITCH = "Let my AI agent work in this scene"


def _open(root, editor="", again=True):
    """The folder of the editor that has this game open. Blender has no game open, so it comes last, unless it is asked for by name."""
    found = []
    for note in EDITORS.glob("*/open.json"):
        try:
            said, at = json.loads(note.read_text(encoding="utf-8")), note.stat().st_mtime
            if time.time() - at < ALIVE and editor in ("", said["editor"]) and (not said["project"] or Path(said["project"]).resolve() == root):
                found.append((bool(said["project"]), at, str(note.parent)))
        except (OSError, ValueError, KeyError, TypeError):  # closed just now, or not one of ours
            continue
    if not found and again:  # the note may just be written anew
        time.sleep(0.3)
        return _open(root, editor, False)
    if not found:
        raise AssetError(f'{editor.capitalize() or "No editor"} {"does not let" if editor else "lets"} you into its scene for {root}. Ask the user to open the game in Unity, Godot or Unreal, or a scene in Blender, and in the Game Assets panel there (in Unreal: the Tools menu) to switch on "{SWITCH}". '
                         "It is off each time the editor starts. No panel there yet? The README says how to install it: https://github.com/Rare-Works/game-assets#set-up")
    return Path(max(found)[2])


def ask(root, question, editor=""):
    """Asks the panel and waits. -> its answer"""
    if editor not in ("", *KNOWN):
        raise AssetError(f"editor must be one of: {', '.join(KNOWN)}")
    box, name = _open(root, editor), str(time.time_ns())
    asked, answer = box / f"{name}.ask", box / f"{name}.answer"
    net.write_atomic(asked, json.dumps(question, ensure_ascii=False).encode())
    end = time.monotonic() + TAKEN
    while asked.exists():
        if time.monotonic() > end:
            try:
                asked.unlink()  # taken back, so it doesn't happen later when nobody expects it
            except FileNotFoundError:
                break  # taken at the last moment
            raise AssetError("The editor doesn't react, so nothing was changed. It may be busy, or show a question the user has to answer first.")
        time.sleep(0.05)
    end = time.monotonic() + DONE
    while not answer.exists():
        if not box.exists():  # the panel takes it away
            raise AssetError("The user switched this off in the editor, or closed it. Ask before you try again.")
        if time.monotonic() > end:
            raise AssetError("The editor took the job but didn't say how it went. Look at the scene with scene_look before you try again.")
        time.sleep(0.05)
    said = json.loads(answer.read_text(encoding="utf-8"))
    answer.unlink(missing_ok=True)
    if said.get("error"):
        raise AssetError(said["error"])
    return said


def _numbers(name, values, sizes):
    if len(values) not in sizes or not all(math.isfinite(v) and abs(v) < 1e7 for v in values):
        raise AssetError(f"{name} must be {' or '.join(map(str, sizes))} numbers, like {[1.5, 0, 3][:max(sizes)]}.")
    return list(map(float, values))


def spot(at, turn, scale):
    if not (math.isfinite(scale) and 0 < scale < 1e5):
        raise AssetError("scale must be more than 0.")
    return {"at": _numbers("at", at, (2, 3)), "turn": _numbers("turn", turn, (1, 3)) if turn else [], "scale": float(scale)}


def art(root, slot):
    """What a panel has to know about a slot."""
    data = games.load(root)
    entry = data["assets"].get(slot)
    if not entry:
        raise AssetError(f"There is no slot {slot} in this game. Put the art in the game with asset_place first.")
    files = games.original_files(entry)
    if gone := [f for f in files if not (root / f).exists()]:
        raise AssetError(f"{gone[0]} is missing. asset_restore fetches it again.")
    return {"root": str(root), "slot": slot, "kind": entry["kind"], "look": games.style_for(data, slot.rpartition("/")[0]).get("look", ""), "id": entry.get("asset_id", ""), "title": entry["title"], "author": entry["author"],
            "license": entry["license"], "page": entry["source"], "files": files}


def told(row):
    """One thing in the scene as a line for the agent."""
    def three(values):
        return "(" + ", ".join(f"{round(v, 2) + 0:.10g}" for v in values) + ")"
    facts = [row["what"], f"at {three(row['at'])}"]
    if row.get("size"):
        facts.append(f"size {three(row['size'])}")
    if any(abs(t) > 0.05 for t in row.get("turn", [])):
        facts.append(f"turned {three(row['turn'])}")
    if row.get("slot"):
        if abs(row.get("scale", 1) - 1) > 0.001:
            facts.append(f"scale {row['scale']:.3g}")
        facts.append(f"shows slot {row['slot']}")
    return f"{row['name']}: " + ", ".join(facts)


DRAWS, TRIANGLES = 600, 2_000_000  # in one picture, from where a scene gets slow on an ordinary computer or in a browser


def _static(doc):
    """Conservative candidates only. The editor cannot confirm that copies share materials and transforms are compatible."""
    if doc.get("animations") or doc.get("skins") or doc.get("cameras"):
        return False
    if {"EXT_mesh_gpu_instancing", "KHR_lights_punctual", "KHR_materials_transmission"}.intersection(doc.get("extensionsUsed", [])):
        return False
    if any(m.get("alphaMode") == "BLEND" for m in doc.get("materials", [])):
        return False
    return all(not p.get("targets") and p.get("mode", 4) == 4 for m in doc["meshes"] for p in m["primitives"])


def _cost(root, entry, copy=None, *, budget=False):
    """Count the original or one verified alternative. Only suggest instancing for static GLBs."""
    try:
        if copy is not None:
            rel = copy["path"]
        else:
            rel = next(f for f in games.original_files(entry) if f.lower().endswith((".glb", ".fbx")))
        data = games.inside(root, rel).read_bytes()
        # Hash the bytes already in memory, only when comparing generated files.
        verify = copy is not None or (budget and ("atlas" in entry or "lod" in entry))
        changed = verify and hashlib.sha256(data).hexdigest() != entry["files"].get(rel)
        if copy is not None and changed:
            return None
        if rel.lower().endswith(".fbx"):
            draws, triangles = fbx.cost(data)
            return (draws, triangles, False, changed) if draws else None
        doc = glb.document(data)
        draws, triangles = glb.scene_cost(doc)
        if draws:
            return draws, triangles, not entry.get("animation") and _static(doc), changed
    except (AssetError, OSError, StopIteration, KeyError, TypeError, IndexError, AttributeError, ValueError, RecursionError, struct.error):
        pass  # A damaged model must not hide the rest of the scene.
    return None


def _margin(total, limit, partial):
    if total > limit:
        return ("at least " if partial else "") + f"{total - limit:,} over"
    if partial:
        return f"at most {limit - total:,} to spare"
    return f"{limit - total:,} to spare" if total < limit else "at the limit"


def _budget(root, assets, cost, limits, missing):
    draws = sum(n * d for n, d, *_ in cost.values())
    triangles = sum(n * t for n, _, t, *_ in cost.values())
    out = ["Scene budget estimate per pass for identified models, using originals with all copies in view."]
    if missing:
        out.append("Partial count: " + ". ".join(missing) + ".")
    out.extend(f"  {name}: {total:,} / {limit:,} ({_margin(total, limit, missing)})"
               for name, total, limit in zip(("Draws", "Triangles"), (draws, triangles), limits))
    batches, levels, skipped = [], [], []
    for slot, (n, parts, tris, static, changed) in sorted(cost.items()):
        entry = assets[slot]
        part = "part" if parts == 1 else "parts"
        out.append(f"  {slot} · {n:,} × {parts:,} {part} · {n * parts:,} draws · {n * tris:,} triangles")
        if static and n > 1:
            batches.append(((n - 1) * parts, f"{slot} · instance {n:,} compatible static copies together (same triangles)"))
        if changed:
            out.append(f"    {slot}: original changed since placement. Skipped its generated copies.")
            continue
        if atlas := entry.get("atlas"):
            if not (other := _cost(root, entry, atlas)):
                skipped.append(f"{slot} atlas")
            elif other[0] < parts:
                label = "joined atlas" if atlas.get("join_meshes") else "atlas"
                batches.append((n * (parts - other[0]), f"{slot} · {label} on {n:,} ({parts:,} → {other[0]:,} draws each)"))
        for i, level in enumerate(games._lods(entry), 1):
            if not (other := _cost(root, entry, level)):
                skipped.append(f"{slot} LOD {i}")
            elif (each := tris - other[1]) > 0:
                label = f"{slot} · LOD {i} on {n:,} ({tris:,} → {other[1]:,} triangles each)"
                quality = level.get("quality")
                if quality:
                    label += f", quality {quality}"
                if quality == "flagged":
                    label += " (review before use)"
                if not missing and triangles > limits[1]:
                    needed = (triangles - limits[1] + each - 1) // each
                    if needed > n:
                        label += ", all copies still exceed the limit"
                    elif quality == "flagged":
                        label += f", {needed} of {n} would meet the limit if approved"
                    else:
                        label += f", switch {needed} of {n} to meet the limit"
                levels.append((n * each, label))
    if skipped:
        out.append("Skipped missing, changed or unreadable copies: " + ", ".join(skipped) + ".")
    if batches or levels:
        out.append("Savings assume all copies of the slot switch from the original. Do not add overlapping savings.")
        for options, unit, total, limit in ((batches, "draws", draws, limits[0]), (levels, "triangles", triangles, limits[1])):
            for saving, label in sorted(options, key=lambda row: -row[0]):
                after = total - saving
                out.append(f"  {label}: save up to {saving:,} {unit} → {after:,} ({_margin(after, limit, missing)}).")
    out.append("Visibility, engine batching, active LODs and shadow passes can change runtime costs.")
    return out


def heavy(root, said, *, budget=False, filtered=False):
    """Warn only above a limit unless the caller asks for a full breakdown."""
    data = games.load(root)
    limits = (data["style"].get("draw_budget", DRAWS), data["style"].get("triangle_budget", TRIANGLES))
    assets, cost = data["assets"], {}
    missing = ["filtered by find"] if filtered else []
    # Panels before 0.74.0 only sent the displayed rows.
    slots = said.get("slots")
    if slots is None:
        slots = collections.Counter(r["slot"] for r in said["things"] if r.get("slot"))
    if said.get("slots") is None and said["count"] > len(said["things"]):
        missing.append("the editor sent only the displayed rows")
    elif (untracked := said["count"] - sum(slots.values())) > 0:
        missing.append(f"{untracked:,} without a slot")
    for slot, times in slots.items():
        entry = assets.get(slot)
        if entry and entry.get("kind", "model") != "model":
            continue
        if entry and (each := _cost(root, entry, budget=budget)):
            cost[slot] = (times, *each)
        else:
            missing.append(f"{slot} × {times:,} missing or unreadable")
    # The panel counts every matching object, even when it only displays the first few.
    if (omitted := said["count"] - sum(c[0] for c in cost.values())) > 0:
        noun = "thing" if omitted == 1 else "things"
        missing.insert(0, f"{omitted:,} {noun} not counted")
    if budget:
        return _budget(root, assets, cost, limits, missing)
    out = []
    for n, limit, what, advice in ((1, limits[0], "separate pieces to draw", "asset_atlas with join_meshes can join the pieces of one model, and copies of one model can be drawn as instances"),
                                   (2, limits[1], "triangles", "asset_lod makes lighter copies for what stands far away")):
        if (total := sum(c[0] * c[n] for c in cost.values())) > limit:
            most = sorted(cost, key=lambda slot: -cost[slot][0] * cost[slot][n])[:3]
            out.append(f"HEAVY: the {sum(c[0] for c in cost.values())} models in it that this tool placed are {total:,} {what} when all are in view, and shadow passes can add more. "
                       f"Budget {limit:,} ({_margin(total, limit, missing)}). Most of it: {', '.join(f'{s} {cost[s][0]} x {cost[s][n]:,}' for s in most)}. To make it lighter: {advice}.")
    if out and missing:
        out.append("Partial estimate for identified models only. Use budget=true for details.")
    return out


def answer(said):
    """What a panel says it did, and how the things stand now"""
    return "\n".join([said["says"], *(f"  {told(r)}" for r in said["things"])])


def picture(said):
    """The picture a panel saved with its answer, once."""
    path = Path(said.get("picture") or "")
    if not said.get("picture") or path.resolve().parent.parent != EDITORS.resolve() or not path.exists():
        return b""
    png = path.read_bytes()
    path.unlink(missing_ok=True)
    return png
