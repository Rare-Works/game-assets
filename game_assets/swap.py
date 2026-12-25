"""What changes for the game when a final model takes the place of a placeholder. The path stays, but its pivot can go from the floor to its middle, and then it sinks into the ground."""
import struct

from . import AssetError, glb

SAME = 0.8  # sizes closer than this are the same size
BROKEN = (AssetError, ValueError, KeyError, IndexError, TypeError, struct.error)


def stand(data):
    """How far a .glb reaches from its pivot, to keep in the project's file. None when it can't be read."""
    try:
        reach = glb.bounds(data, True)
    except BROKEN:
        return None
    return {"low": [round(v, 5) for v in reach[0]], "high": [round(v, 5) for v in reach[1]]} if reach else None


def _tall(stood):
    return [b - a for a, b in zip(stood["low"], stood["high"], strict=True)]


def _like(one, other):
    """Whether two sizes have the same proportions."""
    a, b = max(one) or 1, max(other) or 1
    return all(abs(x / a - y / b) <= 0.12 for x, y in zip(one, other, strict=True))


def _side(at):
    return "at its lowest point" if abs(at) < 0.06 else "at its highest point" if abs(at - 1) < 0.06 else "at half its height" if abs(at - 0.5) < 0.06 else f"{round(at * 100)}% up" if 0 < at < 1 else "outside of it"


def compare(stood, data):
    """stood: how the old model stood. -> {what is off, how much to move and scale it}, or None when one of them can't be read."""
    now = stand(data)
    if not stood or not now or "low" not in stood:
        return None
    was, has = _tall(stood), _tall(now)
    if not max(was) or not max(has):
        return None
    out = {"lies": not _like(was, has) and _like(was, [has[0], has[2], has[1]]), "times": max(has) / max(was), "moved": [], "move": [0, 0, 0], "scale": 1}
    if out["lies"]:
        return out | {"off": False}
    if not SAME <= out["times"] <= 1 / SAME:
        out["scale"] = 1 / out["times"]
    loose = 0.3 if glb.document(data).get("skins") else 0.15  # a sword at one side moves the middle of a character
    for k in range(3):
        # Where the pivot is in the body, 0 at its low end and 1 at its high end. Flat things are measured by their width.
        long_was, long_has = (size[k] if size[k] > 0.02 * max(size) else max(size) for size in (was, has))
        before, after = -stood["low"][k] / long_was, -now["low"][k] / long_has
        if k == 1:
            # What stands keeps its lowest point where it was, whatever its new proportions, and what hangs from its pivot its highest.
            end = "high" if abs(before - 1) < 0.06 else "low"
            move = stood[end][k] - now[end][k] * out["scale"]
            if abs(move) > 0.06 * long_was:
                out |= {"before": before, "after": after, "end": end}
                out["moved"].append("y")
                out["move"][k] = move
        elif abs(after - before) > loose:
            out["moved"].append("xyz"[k])
            out["move"][k] = (after - before) * long_has * out["scale"]
    return out | {"off": bool(out["moved"]) or out["scale"] != 1}


def right(data, found):
    """The model with its pivot and size as the old one had them: everything in it goes under one new node, so its clips still play."""
    try:
        doc, blob = glb.split(data)
        scene = doc["scenes"][doc.get("scene", 0)]
        doc["nodes"].append({"name": "stand", "children": scene["nodes"], "translation": found["move"], "scale": [found["scale"]] * 3})
        scene["nodes"] = [len(doc["nodes"]) - 1]
        return glb.rebuilt(doc, blob)
    except AssetError:
        raise
    except BROKEN as e:
        raise AssetError("The new model can't be changed here. Nothing was replaced. Leave feet out and set the offset in the game.") from e


def told(found, done):
    """What to tell the user about how it stands, as lines."""
    if found["lies"]:
        return ["It seems to lie on its side beside the old one: its height and depth have changed places. Export it again with y up."]
    if not found["off"]:
        return ["It already stands as the old one did."] if done else []
    what = []
    if "y" in found["moved"]:
        after, before = _side(found["after"]), _side(found["before"])
        what.append((f"its pivot is {after} and was {before}" if after != before else f"its {found['end']}est point is not where the old one's was") + ", so it would float or sink")
    if sides := [k for k in found["moved"] if k != "y"]:
        what.append(f"its pivot is somewhere else along {' and '.join(sides)}, so it would stand beside its place")
    if found["scale"] != 1:
        times = found["times"]
        what.append(f"it is {times if times > 1 else 1 / times:.3g} times {'bigger' if times > 1 else 'smaller'} than the old one")
    if done:
        return ["Put right in the game's copy: " + "; ".join(what) + ". The user's own file is unchanged."]
    return ["Not as the old one stood: " + "; ".join(what) + ". Tell the user, and with their yes call asset_finalize again with the same file and feet=true: pivot and size become those of the old one, and their file stays as it is."]


def lost(old, new):
    """Lines on what the old model could do and the new one can't: its clips, its skeleton, and which way it faces."""
    try:
        was, has = glb.motion(old), glb.motion(new)
        before, after = glb.facing(old), glb.facing(new)
    except BROKEN:
        return []
    out = []
    if before and after and before != after:
        out.append(f"It faces {after} and the old one faced {before}, so it would walk sideways or backwards. Turn it in the program it was made in, or in the game's code.")
    if gone := [c[0] for c in was["clips"] if c[0] not in {c[0] for c in has["clips"]}]:
        out.append(f"{len(gone)} clip{'s' if len(gone) > 1 else ''} of the old one {'are' if len(gone) > 1 else 'is'} missing: {', '.join(gone[:12])}{', ...' if len(gone) > 12 else ''}. Where the game plays {'them' if len(gone) > 1 else 'it'} by name, nothing moves. "
                   + (f"The new one has: {', '.join(c[0] for c in has['clips'][:12])}{', ...' if len(has['clips']) > 12 else ''}." if has["clips"] else "The new one has no clips."))
    if was["joints"] and not has["joints"]:
        out.append("It has no skeleton, and the old one had.")
    elif was["joints"] and len(set(was["joints"]) & set(has["joints"])) < 0.9 * len(set(was["joints"])):
        out.append("Its bones have other names than the old ones: clips from other files, and things the game puts in its hand, go by those names.")
    return out
