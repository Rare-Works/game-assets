"""Puts the clips of one .glb on the character of another. Bones are matched by what they are called; each one then turns in the world as its partner does,
so other bone axes, rest poses and proportions don't matter. For characters with two arms and two legs; animals on four legs are in fourlegs.py."""
import json
import math
import re
import struct

from . import AssetError, glb, lod
from .primitives import cross

FPS = 30
LIMBS = ("shoulder", "upperarm", "lowerarm", "hand", "thigh", "shin", "foot", "toe")
NEEDED = ("upperarm", "lowerarm", "thigh", "shin")
_NAMES = [(part, re.compile(words)) for part, words in (
    ("skip", r"ik|pole|target|control|ctrl|twist|roll|end$|nub|slot|weapon|index|middle|ring|pinky|little|thumb|finger|ear\d|eye|jaw|hair"),
    ("lowerarm", r"lower_?arm|fore_?arm|elbow"), ("upperarm", r"upper_?arm|^arm$"), ("shoulder", r"shoulder|clavicle|collar"), ("hand", r"hand|wrist|fist"),
    ("shin", r"lower_?leg|shin|calf|knee|^leg$"), ("thigh", r"upper_?leg|up_?leg|thigh"), ("toe", r"toe|ball"), ("foot", r"foot|^fot$|ankle"),
    ("hips", r"hips?$|pelvis"), ("neck", r"neck"), ("head", r"head"), ("spine", r"spine|chest|torso|abdomen|waist"))]


# Turns are (x, y, z, w). A place in the world is (position, turn, scale), with one scale for all three directions.
def _mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _back(q):
    return (-q[0], -q[1], -q[2], q[3])


def _unit(v):
    size = math.sqrt(sum(x * x for x in v))
    return tuple(x / size for x in v) if size > 1e-9 else tuple(v)


def _turn(q, v):
    return _mul(_mul(q, (*v, 0.0)), _back(q))[:3]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _add(a, b, times=1.0):
    return tuple(x + y * times for x, y in zip(a, b, strict=True))


def _between(a, b):
    """The shortest turn from one direction to another."""
    a, b = _unit(a), _unit(b)
    if _dot(a, b) < -0.9999:
        return (*_unit(cross(a, (1, 0, 0) if abs(a[0]) < 0.9 else (0, 1, 0))), 0.0)
    return _unit((*cross(a, b), 1 + _dot(a, b)))


def _from_axes(x, y, z):
    """The turn whose columns are these three."""
    m = ((x[0], y[0], z[0]), (x[1], y[1], z[1]), (x[2], y[2], z[2]))
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0:
        s = 2 * math.sqrt(trace + 1)
        return _unit(((m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, s / 4))
    i = max(range(3), key=lambda n: m[n][n])
    j, k = (i + 1) % 3, (i + 2) % 3
    s = 2 * math.sqrt(max(1 + m[i][i] - m[j][j] - m[k][k], 1e-12))
    q = [0.0] * 4
    q[i], q[j], q[k], q[3] = s / 4, (m[j][i] + m[i][j]) / s, (m[k][i] + m[i][k]) / s, (m[k][j] - m[j][k]) / s
    return _unit(q)


def _parts(m):
    """A glTF matrix -> (position, turn, scale)"""
    x, y, z = m[0:3], m[4:7], m[8:11]
    return tuple(m[12:15]), _from_axes(_unit(x), _unit(y), _unit(z)), math.sqrt(_dot(x, x))


def _in(outer, inner):
    return _add(outer[0], _turn(outer[1], inner[0]), outer[2]), _unit(_mul(outer[1], inner[1])), outer[2] * inner[2]


def _undo(t):
    turn = _back(t[1])
    return tuple(-x / t[2] for x in _turn(turn, t[0])), turn, 1 / t[2]


def plain(name):
    """The name of a bone without what programs put around it -> ("front_leg", "l", "r" or "")"""
    name = re.sub(r"^.*[:|]", "", name)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", re.sub(r"_0?\d{1,3}$", "", name)).lower()
    name = re.sub(r"^(def|bip\d*|mixamorig\d*|bn|b|j|jnt|org)[-_ .]+", "", name)
    side = re.search(r"(?:^|[-_ .])(l|r|left|right)(?=$|[-_ .\d])", name)
    name = re.sub(r"(?:^|(?<=[-_ .]))(l|r|left|right)(?=$|[-_ .\d])", "", name)
    return re.sub(r"[-_ .]+", "_", re.sub(r"[._]\d+$", "", name)).strip("_"), side[1][0] if side else ""


class Rig:
    """A .glb with its bones: who is whose parent, how they rest, and which part of a body each one is."""

    def __init__(self, data):
        self.doc = glb.document(data)
        size = struct.unpack_from("<I", data, 12)[0]
        self.blob = data[28 + size:28 + size + struct.unpack_from("<I", data, 20 + size)[0]] if len(data) > 28 + size else b""
        self.nodes = self.doc.get("nodes", [])
        self.parent = {c: n for n, node in enumerate(self.nodes) for c in node.get("children", [])}
        if len(self.parent) < sum(len(node.get("children", [])) for node in self.nodes):
            raise AssetError("has a bone that hangs on two others")
        self.local = [self._own(node) for node in self.nodes]
        self.order = []
        todo = [n for n in range(len(self.nodes)) if n not in self.parent]
        while todo:
            self.order.append(n := todo.pop())
            todo += self.nodes[n].get("children", [])
        if len(self.order) < len(self.nodes):
            raise AssetError("has bones that hang on each other in a circle")
        self.bind = {}
        for skin in self.doc.get("skins", []):
            if "inverseBindMatrices" in skin:
                for j, m in zip(skin["joints"], self.read(skin["inverseBindMatrices"]), strict=False):
                    self.bind.setdefault(j, _undo(_parts(m)))
        if not self.bind:
            raise AssetError("has no skeleton")
        self.part = self._named()
        now = self.world({})
        hips = self.part["hips"]
        moved = _in(now[hips], _undo(self.bind[hips]))  # some files keep the skeleton in another space than the scene
        self.rest = {n: _in(moved, self.bind[n]) if n in self.bind else now[n] for n in range(len(self.nodes))}
        self._stand()

    def _stand(self):
        """What only counts for this kind of body, once it is known how it rests."""
        body, leg = _unit(_add(self.at("upperarm.l"), self.at("thigh.l"), -1)), _unit(_add(self.at("shin.l"), self.at("thigh.l"), -1))
        if _dot(body, leg) > -0.5:  # the body doesn't stand on its legs: a rhino, a horse
            raise AssetError("goes on four legs or sits")

    @staticmethod
    def _own(node):
        if "matrix" in node:
            return _parts(node["matrix"])
        return tuple(node.get("translation", (0, 0, 0))), _unit(node.get("rotation", (0, 0, 0, 1))), node.get("scale", (1, 1, 1))[0]

    def read(self, n):
        a = self.doc["accessors"][n]
        if "bufferView" not in a or "sparse" in a:
            raise AssetError("keeps its numbers in a way that can't be read here")
        view = self.doc["bufferViews"][a["bufferView"]]
        wide = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        code, most = {5126: ("f", 1), 5120: ("b", 127), 5121: ("B", 255), 5122: ("h", 32767), 5123: ("H", 65535)}[a["componentType"]]
        one = struct.Struct(f"<{wide}{code}")
        start, step = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or one.size
        rows = (one.unpack_from(self.blob, start + i * step) for i in range(a["count"]))
        return [row if most == 1 else tuple(max(x / most, -1.0) for x in row) for row in rows]

    def above(self, n):
        out = [n]
        while out[-1] in self.parent:
            out.append(self.parent[out[-1]])
        return out

    def _named(self):
        """-> {"hips": node, "thigh.l": node, "spine": [nodes from the hips up], ...}"""
        found = {}
        for n in self.order:
            if n not in self.bind:
                continue
            name, side = plain(self.nodes[n].get("name", ""))
            part = next((part for part, words in _NAMES if words.search(name)), "")
            if part in LIMBS and side:
                found.setdefault(f"{part}.{side}", n)
            elif part in ("neck", "head", "hips") and not side:
                found.setdefault(part, n)
            elif part == "spine" and not side:
                found.setdefault("spine", []).append(n)
        missing = [f"{side} {part.replace('arm', ' arm')}" for part in NEEDED for side in ("left", "right") if f"{part}.{side[0]}" not in found]
        if missing:
            raise AssetError(f"has no bones that could be recognized as: {', '.join(missing)}")
        legs = [self.above(found[f"thigh.{side}"])[1:] for side in "lr"]
        both = [n for n in legs[0] if n in legs[1] and n in self.above(found["upperarm.l"]) and n in self.bind]
        if found.get("hips") not in both:
            if not both:
                raise AssetError("has no bone that holds both the legs and the arms")
            found["hips"] = both[0]
        found["spine"] = [n for n in reversed(self.above(found["upperarm.l"])[1:]) if n in found.get("spine", []) and n != found["hips"] and found["hips"] in self.above(n)]
        return found

    def world(self, posed):
        """posed: {node: (position, turn, scale)} in its parent, for the ones that moved."""
        out = {}
        for n in self.order:
            own = posed.get(n, self.local[n])
            out[n] = _in(out[self.parent[n]], own) if n in self.parent else own
        return out

    def at(self, part):
        return self.rest[self.part[part]][0]

    def facing(self):
        """The turn from "x to the left, y up" to how this character stands."""
        left = _add(self.at("thigh.l"), self.at("thigh.r"), -1)
        up = _add(self.at("upperarm.l"), self.at("thigh.l"), -1)
        n = max(range(3), key=lambda i: abs(up[i]))
        up = tuple(math.copysign(1, up[n]) if i == n else 0.0 for i in range(3))
        left = _unit(_add(left, up, -_dot(left, up)))
        return _from_axes(left, up, cross(left, up))

    def leg(self):
        ends = [self.at("thigh.l"), self.at("shin.l")] + ([self.at("foot.l")] if "foot.l" in self.part else [])
        return sum(math.dist(a, b) for a, b in zip(ends, ends[1:], strict=False))

    def aim(self, part):
        """Where a limb points at rest, or None."""
        name, side = part.split(".")
        after = {"upperarm": "lowerarm", "lowerarm": "hand", "thigh": "shin", "shin": "foot"}.get(name)
        if not after or f"{after}.{side}" not in self.part:
            return None
        return _add(self.at(f"{after}.{side}"), self.at(part), -1)

    def clip(self, anim):
        """-> [world at each frame], FPS a second"""
        curves, end = [], 0.0
        for c in anim["channels"]:
            if c["target"].get("node") is None or c["target"]["path"] not in ("translation", "rotation", "scale"):
                continue
            s = anim["samplers"][c["sampler"]]
            times, values, how = [t for (t,) in self.read(s["input"])], self.read(s["output"]), s.get("interpolation", "LINEAR")
            curves.append((c["target"]["node"], ("translation", "rotation", "scale").index(c["target"]["path"]), times, values, how, [0]))
            end = max(end, times[-1])
        if end > 60:
            raise AssetError("is longer than a minute")
        for t in [f / FPS for f in range(math.ceil(end * FPS - 1e-6))] + [end]:
            posed = {}
            for node, which, times, values, how, spot in curves:
                while spot[0] < len(times) - 1 and times[spot[0] + 1] <= t:
                    spot[0] += 1
                i = spot[0]
                cubic = how == "CUBICSPLINE"  # three rows a key: the slope into it, its value, the slope out of it
                v = values[3 * i + 1] if cubic else values[i]
                if how != "STEP" and i + 1 < len(times) and t > times[i]:
                    long = times[i + 1] - times[i]
                    share, w = (t - times[i]) / long, values[3 * i + 4 if cubic else i + 1]
                    if cubic:
                        s2, s3 = share ** 2, share ** 3
                        v = tuple((2 * s3 - 3 * s2 + 1) * a + (s3 - 2 * s2 + share) * long * out + (3 * s2 - 2 * s3) * b + (s3 - s2) * long * into
                                  for a, out, b, into in zip(v, values[3 * i + 2], w, values[3 * i + 3], strict=True))
                    else:
                        if which == 1 and _dot(v, w) < 0:
                            w = tuple(-x for x in w)
                        v = tuple(a + (b - a) * share for a, b in zip(v, w, strict=True))
                own = list(posed.get(node, self.local[node]))
                own[which] = _unit(v) if which == 1 else v[0] if which == 2 else v
                posed[node] = tuple(own)
            yield t, self.world(posed)


def _pairs(source, target):
    """-> [(the target's bone, the source's bone, its part)], from the hips outward"""
    out = [("hips", target.part["hips"], source.part["hips"])]
    mine, theirs = target.part["spine"], source.part["spine"]
    if theirs:  # three bones in one back, two in the other: each follows the one at about its height
        out += [("spine", n, theirs[round((i + 1) / len(mine) * len(theirs)) - 1 if round((i + 1) / len(mine) * len(theirs)) else 0]) for i, n in enumerate(mine)]
    out += [(part, target.part[part], source.part[part]) for part in ("neck", "head", *(f"{p}.{s}" for s in "lr" for p in LIMBS)) if part in target.part and part in source.part]
    taken, once = set(), []
    for pair in out:
        if pair[1] not in taken:
            taken.add(pair[1])
            once.append(pair)
    return once


def _follow(source, target, anim):
    """-> (times, {node: [turns]}, {node: [positions]}) for the target"""
    pairs = _pairs(source, target)
    space = _mul(target.facing(), _back(source.facing()))
    size = target.leg() / source.leg()
    even, by_node = {}, {}
    for part, mine, theirs in pairs:
        lean = (0.0, 0.0, 0.0, 1.0)
        if "." in part:
            a, b = target.aim(part), source.aim(part)
            if a and b:
                lean = _between(a, _turn(space, b))
            elif part.startswith("hand"):
                lean = even.get("lowerarm" + part[4:], lean)
        even[part] = lean
        by_node[mine] = (part, theirs, _mul(lean, target.rest[mine][1]))
    loose = {}  # {a foot that hangs on the root instead of the leg: the leg it has to stay on}
    for part, before in (("hand", "lowerarm"), ("foot", "shin"), ("toe", "foot"), ("shin", "thigh"), ("lowerarm", "upperarm")):
        for side in "lr":
            n, m = target.part.get(f"{part}.{side}"), target.part.get(f"{before}.{side}")
            if n is not None and m is not None and m not in target.above(n):
                loose[n] = m
    # A loose bone comes after the one it stays on, whatever the order in the file.
    order = [n for n in target.order if not any(k in target.above(n) for k in loose)]
    order += sorted((n for n in target.order if n not in order), key=lambda n: (max((_steps(k, loose) for k in target.above(n) if k in loose), default=0)))
    times, turns, places = [], {n: [] for n in by_node}, {n: [] for n in (target.part["hips"], *loose)}
    for n in loose:
        turns.setdefault(n, [])
    for t, world in source.clip(anim):
        times.append(t)
        now = {}
        for n in order:
            outer = now[target.parent[n]] if n in target.parent else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), 1.0)
            place, turn, scale = _in(outer, target.local[n])
            if n in by_node:
                part, theirs, start = by_node[n]
                change = _mul(world[theirs][1], _back(source.rest[theirs][1]))
                turn = _unit(_mul(_mul(_mul(space, change), _back(space)), start))
                if part == "hips":
                    place = _add(target.rest[n][0], _turn(space, _add(world[theirs][0], source.rest[theirs][0], -1)), size)
            if n in loose:
                leg = _in(now[loose[n]], _in(_undo(target.rest[loose[n]]), target.rest[n]))
                place, turn = leg[0], turn if n in by_node else leg[1]
            now[n] = place, turn, scale
            if n in turns:
                own = _in(_undo(outer), now[n])
                q = own[1]
                if turns[n] and _dot(q, turns[n][-1]) < 0:  # the same turn, written so that it doesn't spin the long way round
                    q = tuple(-x for x in q)
                turns[n].append(q)
                if n in places:
                    places[n].append(own[0])
    return times, turns, places


def _steps(n, loose):
    count = 1
    while loose[n] in loose:
        n, count = loose[n], count + 1
    return count


def clips(data):
    return [a.get("name") or f"clip {n + 1}" for n, a in enumerate(glb.document(data).get("animations", []))]


def same_rig(character, skeleton, clips, size=1.0):
    """Clips made for this very skeleton, each in a file of its own, all in the one .glb. A body of other proportions keeps its own bone lengths.
    skeleton: the .glb the clips were made on. clips: [(name, .glb bytes)]. size: how far the character moves beside the skeleton."""
    doc, blob = glb.split(character)
    bones, blob = {node.get("name"): n for n, node in enumerate(doc["nodes"])}, bytearray(blob)
    at_rest = {node.get("name"): node.get("translation", (0, 0, 0)) for node in glb.document(skeleton)["nodes"]}

    def store(rows, kind, code="f"):
        blob.extend(b"\0" * (-len(blob) % 4))
        flat = [x for row in rows for x in row]
        packed = struct.pack(f"<{len(flat)}{code}", *(flat if code == "f" else (round(x * 32767) for x in flat)))
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(packed)})
        blob.extend(packed)
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": 5126 if code == "f" else 5122, "count": len(rows), "type": kind} | ({} if code == "f" else {"normalized": True})
                                | ({"min": [min(rows)[0]], "max": [max(rows)[0]]} if kind == "SCALAR" else {}))
        return len(doc["accessors"]) - 1

    doc["animations"] = []
    for name, data in clips:
        its, its_blob = glb.split(data)
        samplers, channels, times = [], [], {}
        for c in its["animations"][0]["channels"]:
            bone, path = its["nodes"][c["target"]["node"]].get("name"), c["target"]["path"]
            if bone not in bones:
                continue
            node, sampler = doc["nodes"][bones[bone]], its["animations"][0]["samplers"][c["sampler"]]
            rows = glb._values(its, its_blob, sampler["output"])
            if path == "translation":
                rows = [_add(node.get("translation", (0, 0, 0)), _add(row, at_rest[bone], -1), size) for row in rows]
            rest = node.get(path, {"translation": (0, 0, 0), "rotation": (0, 0, 0, 1)}.get(path, (1, 1, 1)))
            if path != "rotation" and all(math.dist(row, rest) < 1e-3 * (1 + math.hypot(*rest)) for row in rows):
                continue
            if sampler["input"] not in times:
                times[sampler["input"]] = store(glb._values(its, its_blob, sampler["input"]), "SCALAR")
            turn = path == "rotation"
            samplers.append({"input": times[sampler["input"]], "output": store([_unit(r) for r in rows] if turn else rows, "VEC4" if turn else "VEC3", "h" if turn else "f"), "interpolation": sampler.get("interpolation", "LINEAR")})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": bones[bone], "path": path}})
        doc["animations"].append({"name": name, "samplers": samplers, "channels": channels})
    doc["buffers"] = [{"byteLength": len(blob)}]
    return glb.rebuilt(doc, blob)


def rigged(data):
    """The skeleton of a model, whichever kind of body it is."""
    try:
        return Rig(data)
    except AssetError as e:
        try:
            return fourlegs.Animal(data)
        except (AssetError, ZeroDivisionError) as other:
            raise e if "four legs" not in str(e) else other from None


def body(data):
    """The kind of skeleton in a .glb: "person", "animal" (on four legs), "none", or None for one whose bones can't be recognized."""
    if boneless(data):
        return "none"
    try:
        return "animal" if isinstance(rigged(data), fourlegs.Animal) else "person"
    except (AssetError, ValueError, LookupError, TypeError, ZeroDivisionError, struct.error):
        return None


def boneless(data):
    """Whether a model has no bones that move its body."""
    return not glb.motion(data)["joints"]


def put_on(character, moves, wanted):
    """character, moves: .glb bytes. wanted: names of clips in moves. -> (the character with those clips added to its own, their names in it)
    One without a skeleton gets one: a person that stands with its arms away from its body, or an animal that stands on four legs."""
    def rig(data, who):
        try:
            return rigged(data)
        except AssetError as e:
            raise AssetError(f"The {who} {e}. This works for characters with two arms and two legs, and for animals on four legs.") from None
        except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError, struct.error) as e:
            raise AssetError(f"The {who}'s skeleton can't be read ({e!r}).") from None
    source = rig(moves, "animation")
    if boneless(character):  # nothing holds it together yet
        kind, plan = (fourlegs.Animal, skeleton.Plan) if isinstance(source, fourlegs.Animal) else (Rig, twolegs.Person)
        try:
            target = kind(skeleton.make(lod.unpacked(character), plan))
        except AssetError as e:
            raise AssetError(f"The character {e}.") from None
        except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError, struct.error) as e:
            raise AssetError(f"The character has no skeleton, and its body can't be read to make one ({e!r}).") from None
    else:
        target = rig(character, "character")
    if isinstance(target, fourlegs.Animal) != isinstance(source, fourlegs.Animal):
        legs = ["stands on two legs", "goes on four legs"]
        raise AssetError(f"The character {legs[isinstance(target, fourlegs.Animal)]} and the animation is for one that {legs[isinstance(source, fourlegs.Animal)]}. Choose moves for the same kind of body.")
    follow = fourlegs.follow if isinstance(target, fourlegs.Animal) else _follow
    names = clips(moves)
    doc, blob = target.doc, bytearray(target.blob)

    def store(rows, kind):
        blob.extend(b"\0" * (-len(blob) % 4))
        flat = [x for row in rows for x in row]
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": 4 * len(flat)})
        blob.extend(struct.pack(f"<{len(flat)}f", *flat))
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": 5126, "count": len(rows), "type": kind}
                                | ({"min": [min(rows)[0]], "max": [max(rows)[0]]} if kind == "SCALAR" else {}))
        return len(doc["accessors"]) - 1

    taken, added = set(clips(character)), []
    for name in wanted:
        times, turns, places = follow(source, target, source.doc["animations"][names.index(name)])
        when, samplers, channels = store([(t,) for t in times], "SCALAR"), [], []
        for path, kind, curves in (("rotation", "VEC4", turns), ("translation", "VEC3", places)):
            for n, rows in curves.items():
                still = all(math.dist(row, rows[0]) < 1e-5 for row in rows)
                samplers.append({"input": when, "output": store(rows, kind), "interpolation": "LINEAR"} if not still
                                else {"input": store([(0.0,)], "SCALAR"), "output": store(rows[:1], kind), "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": n, "path": path}})
                node = doc["nodes"][n]
                if "matrix" in node:  # an animated bone may not use one
                    del node["matrix"]
                    place, turn, scale = target.local[n]
                    node |= {"translation": list(place), "rotation": list(turn), "scale": [scale] * 3}
        short = name.rpartition("|")[2]
        added.append(next(n for n in (short, *(f"{short}_{i}" for i in range(2, 99))) if n not in taken))
        taken.add(added[-1])
        doc.setdefault("animations", []).append({"name": added[-1], "samplers": samplers, "channels": channels})
    blob.extend(b"\0" * (-len(blob) % 4))
    doc["buffers"] = [{"byteLength": len(blob)}]
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob)), added


from . import fourlegs, skeleton, twolegs  # noqa: E402  it builds on what is above
