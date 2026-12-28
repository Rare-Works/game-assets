"""The skeletons of animals on four legs, and how one moves like another. Their legs have one bone or seven, and paws that don't hang on the leg, so a bone has no partner:
a piece of a leg turns as the same height of the other animal's leg does. Back, neck, head and tail turn as the nearest bone there. See motion.py for the rest."""
import math
import re

from . import AssetError, glb
from .motion import Rig, _add, _back, _between, _dot, _from_axes, _in, _mul, _turn, _undo, _unit, cross, plain

LEGS = ("front.l", "front.r", "back.l", "back.r")
_FRONT, _BACK = re.compile(r"front|fore|(?:^|_)f(?:_|$)"), re.compile(r"back|hind|rear|(?:^|_)b(?:_|$)")
_ARM, _LEG = re.compile(r"arm|hand|wrist|elbow|humerus|scapula"), re.compile(r"leg|thigh|shin|calf|knee|foot|feet|paw|hoof|ankle|toe|pastern|hock|femur|tibia")
_NO_LEG = re.compile(r"pole|target|control|ctrl|wing|(?:^|_)(?:ik|ear|eye|fin(?:_|$)|horn|brow|cheek|lip)")
_ABOVE = re.compile(r"shoulder|clavicle|collar|scapula|pelvis|hip|humerus")
STILL = (0.0, 0.0, 0.0, 1.0)


class Animal(Rig):
    """part: {"hips": the bone that carries it all, "back": [those from there to the front legs], "rump": [those on the way to the back legs], "neck": [...], "head": one, "tail": [...]}
    legs: {"front.l": [bones from the top down]}, loose: {a paw that hangs on no leg: its leg}"""

    def _named(self):
        names = {n: plain(self.nodes[n].get("name", "")) for n in self.order if n in self.bind}
        told = {n: (name, side) for n, (name, side) in names.items() if side and not _NO_LEG.search(name)}
        clear = {n: ("front" if _FRONT.search(name) else "back", side) for n, (name, side) in told.items() if (_FRONT.search(name) or _BACK.search(name)) and (_LEG.search(name) or _ABOVE.search(name) or _ARM.search(name))}
        if len({v for n, v in clear.items() if _LEG.search(names[n][0]) or _ARM.search(names[n][0])}) < 4:  # an animal with the names of a person: its arms are its front legs
            clear = {n: ("front" if _ARM.search(name) or "shoulder" in name or "clavicle" in name else "back", side) for n, (name, side) in told.items() if _ARM.search(name) or _LEG.search(name) or "shoulder" in name or "clavicle" in name}
        if any("mid" in names[n][0].split("_") for n in clear):
            raise AssetError("has more than four legs")
        self.legs = {}
        for leg in LEGS:
            mine = [n for n in clear if ".".join(clear[n]) == leg]
            held = [n for n in mine if len(self.above(n)) > 2] or mine  # one on the root is a paw that something else moves
            if not held:
                raise AssetError("has no bones that could be recognized as four legs")
            low = max(held, key=lambda n: sum(m in held for m in self.above(n)))
            self.legs[leg] = [n for n in reversed(self.above(low)) if n in held]
        heads = [n for n, (name, side) in names.items() if not side and re.search(r"head(?!_?(?:tip|end|leaf|nub))", name)]
        ends = [leg[0] for leg in self.legs.values()] + heads[:1]
        shared = [n for n in self.above(ends[0])[1:] if all(n in self.above(m)[1:] for m in ends) and n in self.bind]
        if not shared:
            raise AssetError("has no bone that holds all four legs")
        return {"hips": shared[0], "head": heads[0] if heads else None, "tail": sorted((n for n, (name, side) in names.items() if "tail" in name and not side), key=lambda n: len(self.above(n)))}

    def _stand(self):
        legs = {leg: [self.rest[n][0] for n in bones] for leg, bones in self.legs.items()}
        self.ground = min(p[0][1] for p in (self.rest[n] for n in self.bind))
        loose = {}
        in_legs = {n for bones in self.legs.values() for n in bones}
        body = self.part["hips"]
        high = max(p[0][1] for p in legs.values()) - self.ground
        for n in self.bind:
            place = self.rest[n][0]
            if n in in_legs or body in self.above(n) or n in self.above(body) or place[1] - self.ground > 0.3 * high or not plain(self.nodes[n].get("name", ""))[1]:
                continue
            leg = min(legs, key=lambda k: math.dist(place[::2], legs[k][-1][::2]))
            if math.dist(place[::2], legs[leg][-1][::2]) < 0.6 * high:
                loose[n] = leg
        self.loose = loose
        self.top, self.line, self.end = {}, {}, {}  # which bone of the leg is its top; its points from there to the ground; the paw
        for leg, bones in self.legs.items():
            places, first = legs[leg], 0
            while first < len(bones) - 1 and (_ABOVE.search(plain(self.nodes[bones[first]].get("name", ""))[0]) or places[first][1] - places[first + 1][1] < 0.1 * (places[first][1] - self.ground)):
                first += 1
            paws = [self.rest[n][0] for n, k in loose.items() if k == leg]
            end = min(paws, key=lambda p: p[1]) if paws else (places[-1][0], self.ground, places[-1][2])
            self.top[leg], self.end[leg], self.line[leg] = first, end, [*places[first:], end]
        self.hip, self.chest = (tuple(sum(self.line[f"{end}.{s}"][0][i] for s in "lr") / 2 for i in range(3)) for end in ("back", "front"))
        along = _add(self.chest, self.hip, -1)
        self.long = math.hypot(along[0], along[2])
        self.high = self.hip[1] - self.ground
        if self.high <= 0 or self.long < 0.3 * self.high:
            raise AssetError("doesn't stand on four legs")
        up = (0.0, 1.0, 0.0)
        front = _unit((along[0], 0.0, along[2]))
        self.front = front
        self.space = _from_axes(cross(up, front), up, front)

        def far(n):
            """How far along the body: 0 at the back legs, 1 at the front ones."""
            return _dot(_add(self.rest[n][0], self.hip, -1), front) / self.long
        both = [n for n in self.above(self.legs["front.l"][0])[1:] if n in self.above(self.legs["front.r"][0])]
        back = [n for n in reversed(both) if body in self.above(n)]
        neck = [n for n in reversed(self.above(self.part["head"])[1:]) if body in self.above(n) and n not in back] if self.part["head"] is not None else []
        self.part |= {"back": back, "neck": [n for n in neck if far(n) > 0.75],
                      "rump": [n for n in reversed(self.above(self.legs["back.l"][0])[1:]) if n in self.above(self.legs["back.r"][0]) and body in self.above(n) and n not in back]}
        self.far = {n: far(n) for n in back}
        self.sole = self.soles()
        for end in ("front", "back"):  # the arms of a T-Rex end in the air
            bones = {n for leg in LEGS if leg.startswith(end) for n in self.legs[leg]} | {n for n, leg in loose.items() if leg.startswith(end)}
            low = min(self.rest[n][0][1] - self.ground for n in bones)
            if not any(bones & set(self.above(n)) for n, _ in self.sole) or len(bones) > 4 and low > 0.6 * (self.line[f"{end}.l"][0][1] - self.ground):
                raise AssetError(f"has {end} legs that don't reach the ground")

    def soles(self):
        """What touches the ground at rest: [(a bone, a place on the body that it carries)], a few for each bone."""
        moved = _in(self.rest[self.part["hips"]], _undo(self.bind[self.part["hips"]]))
        spots = {}
        for node in self.nodes:
            if "mesh" not in node or "skin" not in node:
                continue
            joints = self.doc["skins"][node["skin"]]["joints"]
            for part in self.doc["meshes"][node["mesh"]]["primitives"]:
                has = part["attributes"]
                rows = [glb._values(self.doc, self.blob, has[name]) if name in has else None for name in ("POSITION", "JOINTS_0", "WEIGHTS_0")]
                if all(rows):
                    for place, held, much in zip(*rows, strict=True):
                        spots.setdefault(joints[int(held[much.index(max(much))])], []).append(_in(moved, (place, STILL, 1.0))[0])
        if not spots:
            return [(self.legs[leg][-1], self.end[leg]) for leg in LEGS]
        low = min(p[1] for places in spots.values() for p in places)
        out = []
        for n, places in spots.items():
            if near := [p for p in places if p[1] - low < 0.08 * self.high]:
                out += [(n, pick(near, key=lambda p, side=side: _dot(p, side))) for side in (self.front, cross((0.0, 1.0, 0.0), self.front)) for pick in (min, max)]
        return out

    def heights(self, leg):
        """How high each point of a leg is: 1 at its top, 0 on the ground, never more than the one before."""
        line = self.line[leg]
        tall, out = max(line[0][1] - self.ground, 1e-9), []
        for p in line:
            out.append(min([(p[1] - self.ground) / tall, *out[-1:]]))
        return [max(h, 0.0) for h in out]

    def points(self, leg, world):
        """The points of line, where they are now."""
        bones = self.legs[leg][self.top[leg]:]
        paw = next((n for n, k in self.loose.items() if k == leg and self.rest[n][0] == self.end[leg]), None)
        last = paw if paw is not None else bones[-1]
        return [world[n][0] for n in bones] + [_in(world[last], _in(_undo(self.rest[last]), (self.end[leg], STILL, 1.0)))[0]]


def _where(heights, h):
    """-> (the piece of a leg that is at this height, how far down that piece)"""
    for i in range(len(heights) - 1):
        a, b = heights[i], heights[i + 1]
        if h >= b - 1e-9 and a - b > 1e-6:
            return i, min(max((a - h) / (a - b), 0.0), 1.0)
    return len(heights) - 2, 1.0


def _spread(mine, theirs):
    """Seven bones in one tail, three in the other: each with the one about as far along."""
    return {n: theirs[min(int((i + 0.5) / len(mine) * len(theirs)), len(theirs) - 1)] for i, n in enumerate(mine)} if theirs else {}


def follow(source, target, anim):
    """-> (times, {node: [turns]}, {node: [positions]}) for the target, as motion._follow"""
    space, size = _mul(target.space, _back(source.space)), target.high / source.high
    body = target.part["hips"]
    like = {n: source.part["back"][0] for n in target.part["rump"]}
    theirs = source.part["back"]
    like |= {n: min(theirs, key=lambda m: abs(source.far[m] - target.far[n])) for n in target.part["back"][1:]}
    like |= _spread(target.part["neck"], source.part["neck"]) | _spread(target.part["tail"], source.part["tail"])
    if target.part["head"] is not None and source.part["head"] is not None:
        like[target.part["head"]] = source.part["head"]
    pieces = {}  # {a bone of a leg: (leg, height of its start and end, the bone there)}
    for leg in LEGS:
        own, other = target.heights(leg), source.heights(leg)
        bones, others = target.legs[leg][target.top[leg]:], source.legs[leg][source.top[leg]:]
        for i, n in enumerate(bones):
            at = min(_where(other, (own[i] + own[i + 1]) / 2)[0], len(others) - 1)
            pieces[n] = leg, own[i], own[i + 1], others[at]
        for n, k in target.loose.items():
            if k == leg:
                paws = [m for m, j in source.loose.items() if j == leg]
                like[n] = paws[0] if paws else others[min(_where(other, 0.05)[0], len(others) - 1)]
    lines = {leg: (source.heights(leg), source.line[leg]) for leg in LEGS}
    order = [n for n in target.order if not any(k in target.above(n) for k in target.loose)]
    order += [n for n in target.order if n not in order]
    moved = {body, *like, *pieces, *target.loose}
    soles = target.sole
    floor = min(p[1] for _, p in soles)
    soles = [(n, _in(_undo(target.rest[n]), (p, STILL, 1.0))) for n, p in soles]
    times, turns, places = [], {n: [] for n in moved}, {n: [] for n in (body, *target.loose)}

    def ends(line, now, a, b):
        def at(points, h):
            i, share = _where(line[0], h)
            return _add(points[i], _add(points[i + 1], points[i], -1), share)
        return _add(at(line[1], b), at(line[1], a), -1), _add(at(now, b), at(now, a), -1)

    def middle(points, end):
        return tuple((points[f"{end}.l"][0][i] + points[f"{end}.r"][0][i]) / 2 for i in range(3))

    def bent(change, was, now):
        """The turn, and then the little that is missing until a piece points where the other one's does."""
        if min(math.hypot(*was), math.hypot(*now)) < 1e-9:
            return change
        return _mul(_between(_turn(change, was), now), change)

    for t, world in source.clip(anim):
        times.append(t)
        points = {leg: source.points(leg, world) for leg in LEGS}

        def change(n, world=world):
            return _mul(world[n][1], _back(source.rest[n][1]))
        turned = {n: change(m) for n, m in like.items()}
        whole = change(theirs[0])
        hip, chest = middle(points, "back"), middle(points, "front")
        turned[body] = bent(whole, _add(source.chest, source.hip, -1), _add(chest, hip, -1)) if len(target.part["back"]) == 1 else whole
        for n, (leg, a, b, m) in pieces.items():
            turned[n] = bent(change(m), *ends(lines[leg], points[leg], a, b))
        turned = {n: _unit(_mul(_mul(space, q), _back(space))) for n, q in turned.items()}
        middle_now = _add(target.hip, _turn(space, _add(hip, source.hip, -1)), size)

        def pose(up):
            now = {}
            for n in order:
                outer = now[target.parent[n]] if n in target.parent else ((0.0, 0.0, 0.0), STILL, 1.0)
                place, turn, scale = _in(outer, target.local[n])
                if n in turned:
                    turn = _unit(_mul(turned[n], target.rest[n][1]))
                if n == body:
                    place = _add(_add(middle_now, (0.0, up, 0.0)), _turn(turned[n], _add(target.rest[n][0], target.hip, -1)))
                if n in target.loose:
                    last = target.legs[target.loose[n]][-1]
                    place = _in(now[last], _in(_undo(target.rest[last]), target.rest[n]))[0]
                now[n] = place, turn, scale
            return now
        now = pose(0.0)
        # Legs with other proportions would let it float or sink: its lowest paw comes as high as the other one's.
        want = (min(p[1] for leg in LEGS for p in points[leg]) - min(source.end[leg][1] for leg in LEGS)) * size
        have = min(_in(now[n], own)[0][1] for n, own in soles) - floor
        now = pose(want - have)
        for n in moved:
            own = _in(_undo(now[target.parent[n]]) if n in target.parent else ((0.0, 0.0, 0.0), STILL, 1.0), now[n])
            q = own[1]
            if turns[n] and _dot(q, turns[n][-1]) < 0:
                q = tuple(-x for x in q)
            turns[n].append(q)
            if n in places:
                places[n].append(own[0])
    return times, turns, places
