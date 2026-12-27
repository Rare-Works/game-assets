"""The scene that is open in the user's editor: what is in it, and art put in it.

The panel in the editor does the work, so undo takes it back. The two talk through small files in ~/.game-assets/editors/<editor>/, and nothing listens on the network:
open.json says which game is open and is written again every second or two while the user lets the agent in; <n>.ask is a question, which the panel renames when it takes it; <n>.answer is what it says."""
import collections
import json
import math
import struct
import time
from pathlib import Path

from . import HOME, AssetError, glb, net, project as games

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


def heavy(root, rows):
    """A line when the models of this game that stand in the scene are a lot to draw. [] when they aren't."""
    assets, copies = games.load(root)["assets"], collections.Counter(r["slot"] for r in rows if r.get("slot"))
    cost = {}
    for slot, times in copies.items():
        file = next((root / f for f in games.original_files(assets[slot]) if f.endswith(".glb") and (root / f).exists()), None) if slot in assets else None
        try:
            if file:
                data = file.read_bytes()
                cost[slot] = (times, glb.drawn_apart(data), glb.triangles_drawn(data))
        except (AssetError, OSError, ValueError, KeyError, IndexError, struct.error):  # one that can't be read must not hide the scene
            continue
    out = []
    for n, limit, what, advice in ((1, DRAWS, "separate pieces to draw", "asset_atlas with join_meshes can join the pieces of one model, and copies of one model can be drawn as instances"),
                                   (2, TRIANGLES, "triangles", "asset_lod makes lighter copies for what stands far away")):
        if (total := sum(c[0] * c[n] for c in cost.values())) > limit:
            most = sorted(cost, key=lambda slot: -cost[slot][0] * cost[slot][n])[:3]
            out.append(f"HEAVY: the {sum(c[0] for c in cost.values())} models listed here that this tool placed are {total:,} {what} when all are in view, and every light with shadows draws them again. "
                       f"Most of it: {', '.join(f'{s} {cost[s][0]} x {cost[s][n]:,}' for s in most)}. To make it lighter: {advice}.")
    return out


def picture(said):
    """The picture a panel saved with its answer, once."""
    path = Path(said.get("picture") or "")
    if not said.get("picture") or path.resolve().parent.parent != EDITORS.resolve() or not path.exists():
        return b""
    png = path.read_bytes()
    path.unlink(missing_ok=True)
    return png
