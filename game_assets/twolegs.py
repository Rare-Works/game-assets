"""Finds the bones of a still person or anything else that stands on two legs, so skeleton.py can give it a skeleton and the clips of other people fit it.
The model is cut in level slices from the ground up. Two outlines that stand on it are the legs, and where they run into each other the body begins.
Next to the body come the arms: as outlines of their own when they hang away from it, or at once when they are held out to the sides.
Arms against the body and legs under a robe can't be told apart from it, so those are refused."""
import functools
import math
from collections import defaultdict

from . import AssetError, skeleton
from .motion import _add, _dot, _unit, cross

SIDES = (("l", 1), ("r", -1))


def _wide(b):
    return b[1] - b[0]


def _level(degrees):
    """A direction along the ground."""
    return math.cos(math.radians(degrees)), 0.0, math.sin(math.radians(degrees))


def _rows(triangles, way, start, step):
    """{slice: the triangles it can go through}, so that a slice needn't look at all of them"""
    out = defaultdict(list)
    for t in triangles:
        some = [int((p[way] - start) // step) for p in t]
        for i in range(max(min(some), 0), max(some) + 1):
            out[i].append(t)
    return out


class Person:
    """The bones, and how much each one pulls at a point."""

    def __init__(self, triangles):
        try:
            self._read(triangles)
        except AssetError as e:
            why = e
        else:
            why = None
        if across := self._across(triangles):
            other = object.__new__(type(self))
            try:
                other._read(triangles, across)
            except AssetError:
                pass
            else:
                if why or other._askew() < self._askew() - 0.3:
                    self.__dict__, why = other.__dict__, None
        if why:
            raise why

    def _askew(self):
        """How far its hips and its shoulders are from lying straight across, in the directions it was read in."""
        return sum(abs(a[2] - b[2]) / max(abs(a[0] - b[0]), self.cell) for a, b in ((self.bones[f"{n}.L"], self.bones[f"{n}.R"]) for n in ("UpperLeg", "UpperArm")))

    def _read(self, triangles, across=None):
        self.space, turned = self._front(triangles, across)
        points = [p for t in turned for p in t]
        self.low, high = [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]
        self.tall, self.step = high[1] - self.low[1], (high[1] - self.low[1]) / skeleton.LEVELS
        self.cell = max(high[0] - self.low[0], self.tall) / 110

        rows = _rows(turned, 1, self.low[1], self.step)

        @functools.cache
        def cut(i):
            return skeleton._slice(rows[i], self.low[1] + (i + 0.5) * self.step, self.cell)
        self.cut = cut
        self._legs()
        self._trunk()
        self._arms(turned, points)
        self._neck()
        self._bones()

    def _y(self, i):
        return self.low[1] + (i + 0.5) * self.step

    @staticmethod
    def _across(triangles):
        """The way its arms point when it stands turned in its file, off both x and z. None when it doesn't."""
        points = {tuple(p) for t in triangles for p in t}
        low, high = min(p[1] for p in points), max(p[1] for p in points)
        middle = [p for p in points if p[1] > low + 0.35 * (high - low)]

        def reach(degrees):
            some = [_dot(p, _level(degrees)) for p in middle]
            return max(some) - min(some)
        most = max(range(0, 180, 5), key=reach)
        return _level(most) if min(most % 90, -most % 90) > 10 else None

    @staticmethod
    def _front(triangles, across=None):
        """-> (its left, up, front; the triangles in those directions). The feet reach out to the front, and the arms to the sides. across: the way the arms point, when that is known."""
        points = [p for t in triangles for p in t]
        low, high = [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]
        tall = high[1] - low[1]
        middle = [p for p in points if p[1] > low[1] + 0.35 * tall]  # a stride makes the feet reach far, but not the arms
        reach = [max(p[k] for p in middle) - min(p[k] for p in middle) for k in (0, 2)]
        front = cross(across, skeleton.UP) if across else (0.0, 0.0, 1.0) if reach[0] >= reach[1] else (1.0, 0.0, 0.0)
        if front[2] < 0:  # most files have it look along +z, so it only looks the other way when its toes say so
            front = tuple(-x for x in front)

        def feet(a, b):
            some = [_dot(p, front) for p in points if low[1] + a * tall <= p[1] <= low[1] + b * tall]
            return (min(some), max(some)) if some else (0.0, 0.0)
        (a, b), (c, d) = feet(0.0, 0.05), feet(0.1, 0.2)
        if (b - d) - (c - a) < (-0.02 if front[2] > 0 else 0.0) * tall:
            front = tuple(-x for x in front)
        space = cross(skeleton.UP, front), skeleton.UP, front
        return space, [tuple(tuple(_dot(p, d) for d in space) for p in t) for t in triangles]

    def _legs(self):
        found = None
        for start in range(1, skeleton.LEVELS // 6):
            cut = self.cut(start)
            most = max(((b[1] - b[0]) * (b[3] - b[2]) for b in cut), default=0)
            two = sorted((b for b in cut if (b[1] - b[0]) * (b[3] - b[2]) > 0.25 * most), key=lambda b: skeleton._mid(b)[0])
            if len(two) == 2 and two[0][1] < two[1][0] + self.cell:
                found = two
                break
        if not found:
            raise AssetError("has no skeleton and can't get one, because it doesn't stand on two separate legs. One that sits, or wears a robe down to the ground, stays as it is")
        if any(b[0] <= found[0][0] and b[1] >= found[1][1] for i in range(start) for b in self.cut(i)):
            raise AssetError("has no skeleton and can't get one, because it is one piece with the base it stands on")
        self.legs = {"r": {start: found[0]}, "l": {start: found[1]}}
        self.middle = (skeleton._mid(found[0])[0] + skeleton._mid(found[1])[0]) / 2
        top = None
        for i in range(start + 1, int(skeleton.LEVELS * 0.65)):
            new = {}
            for side, own in self.legs.items():
                x, z = skeleton._mid(own[i - 1])
                new[side] = min((b for b in self.cut(i) if b[0] - self.cell <= x <= b[1] + self.cell and b[2] - self.cell <= z <= b[3] + self.cell), key=lambda b, x=x, z=z: math.dist(skeleton._mid(b), (x, z)), default=None)
            if None in new.values() or new["l"] == new["r"]:
                top = i
                break
            for side, b in new.items():
                self.legs[side][i] = b
        if top is None or top < 0.1 * skeleton.LEVELS:
            raise AssetError("has no skeleton and can't get one: " + ("its legs are too short to walk on" if top else "it can't be seen where its legs end"))
        for i in range(start - 1, -1, -1):
            for own in self.legs.values():
                before = own[i + 1]
                own[i] = next((b for b in self.cut(i) if b[0] < before[1] and b[1] > before[0] and b[2] < before[3] and b[3] > before[2]), before)
        self.crotch = top

    def _trunk(self):
        """The body from the crotch up to where the arms join it: there it is suddenly much wider."""
        x, z = self.middle, sum(skeleton._mid(self.legs[s][self.crotch - 1])[1] for s in "lr") / 2
        self.trunk, self.pit = {}, None
        for i in range(self.crotch, int(skeleton.LEVELS * 0.92)):
            inside = [b for b in self.cut(i) if b[0] - self.cell <= x <= b[1] + self.cell]
            if not inside:
                break
            self.trunk[i] = b = min(inside, key=lambda b, z=z: (max(b[2] - z, z - b[3], 0), -_wide(b)))
            z = skeleton._mid(b)[1]
            before = self.trunk.get(i - 3)
            if before and _wide(b) > 1.3 * _wide(before) and _wide(b) - _wide(before) > 0.07 * self.tall:
                self.pit = max(range(i - 2, i + 1), key=lambda k: _wide(self.trunk[k]) - _wide(self.trunk[k - 1]))
                break
        if self.pit is None:
            raise AssetError("has no skeleton and can't get one, because its arms are against its body. Choose one that holds them out")
        self.trunk = {i: b for i, b in self.trunk.items() if i < self.pit}

    def _arms(self, turned, points):
        """Where each arm begins, where it ends, and its middle on the way. Followed from the shoulder outward in upright slices, so ears and hips are not taken for it."""
        below = [self.trunk[i] for i in sorted(self.trunk)[-max(3, len(self.trunk) // 5):]]
        self.half, self.arms, self.wing = sum(_wide(b) for b in below) / len(below) / 2, {}, 2 * self.cell
        none = AssetError("has no skeleton and can't get one, because it has no two arms that are held away from its body")
        for side, sign in SIDES:
            beside = [tuple((p[2], (p[0] - self.middle) * sign, p[1]) for p in t) for t in turned]
            beside = [t for t in beside if max(p[1] for p in t) > self.half]
            rows = _rows(beside, 1, self.half, self.wing)
            far, self.arms[side] = max((p[1] for t in beside for p in t), default=0), {"cuts": (cuts := [])}
            last = (-math.inf, math.inf, self._y(self.pit), self._y(self.pit) + 0.02 * self.tall)
            while (x := self.half + (len(cuts) + 0.5) * self.wing) < far:
                on = [b for b in skeleton._slice(rows[len(cuts)], x, self.cell) if b[0] <= last[1] + self.cell and b[1] >= last[0] - self.cell and b[2] <= last[3] + self.cell and b[3] >= last[2] - self.cell]
                if not on:
                    break
                last = min(on, key=lambda b: b[3] - b[2]) if not cuts else max(on, key=lambda b: min(b[3], last[3]) - max(b[2], last[2]))
                cuts.append(last)
            if len(cuts) < 2:
                raise none
            mine = [p for p in points if self._on(p, side)]
            if len(mine) < 8:
                raise none
            first = cuts[0]
            at = (self.middle + sign * 0.95 * self.half, first[3] - 0.5 * min(first[3] - first[2], 1.1 * (first[1] - first[0])), skeleton._mid(first)[0])
            tip = max(mine, key=lambda p, at=at: math.dist(p, at))
            self.arms[side] |= {"at": at, "tip": tip, "mine": mine, "long": math.dist(tip, at)}
        short = min(a["long"] for a in self.arms.values())
        if short < 0.12 * self.tall:
            raise none
        for side, arm in self.arms.items():
            at, mine, far = arm["at"], arm.pop("mine"), arm["long"]
            lines = [(tuple((b - a) / far for a, b in zip(at, arm.pop("tip"), strict=True)), min(far, 1.3 * short))]
            if far > 1.1 * short:  # that much longer than the other arm: its tip can be that of a sword
                edges = {(min(a, b), max(a, b)) for t in turned for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
                along = (tuple(x + (y - x) * i / 8 for x, y in zip(a, b, strict=True)) for a, b in edges for i in range(9))  # the arm of a plain figure has corners at its ends only
                mine = [p for p in along if self._on(p, side)]
                lines.insert(0, self._hand(at, mine, short))
            for way, long in lines:
                rings = defaultdict(list)
                for p in mine:
                    t = _dot(_add(p, at, -1), way) / long
                    if 0 <= t <= 1 and math.dist(p, _add(at, way, t * long)) < 0.45 * long:
                        rings[min(int(t * 10), 9)].append(p)
                if rings[4] and rings[8]:  # there is an arm where the elbow and the hand would be
                    break
            arm["way"], arm["long"] = way, long
            arm["middle"] = {k: tuple((max(p[j] for p in some) + min(p[j] for p in some)) / 2 for j in range(3)) for k, some in rings.items() if some}
            radius = sorted(max(math.dist(p, _add(at, way, _dot(_add(p, at, -1), way))) for p in some) for k, some in rings.items() if some and 2 <= k <= 7)
            arm["thick"] = max(radius[len(radius) // 2] if radius else 0, self.cell)

    @staticmethod
    def _hand(at, mine, short):
        """-> (the way an arm goes, how long it is) by its middle part, for one that holds something. Where its points leave that line, the hand ends."""
        fore = [p for p in mine if 0.35 * short < math.dist(p, at) < 0.75 * short] or mine
        way = _unit(_add(tuple((max(p[k] for p in fore) + min(p[k] for p in fore)) / 2 for k in range(3)), at, -1))
        off = {p: math.dist(p, _add(at, way, _dot(_add(p, at, -1), way))) for p in mine}
        thick = 1.5 * max(off[p] for p in fore)
        return way, min(max(_dot(_add(p, at, -1), way) for p in mine if off[p] <= thick), 1.3 * short)

    def _on(self, p, side):
        """Whether a point beside the body lies on the arm that was followed outward."""
        cuts, x = self.arms[side]["cuts"], (p[0] - self.middle) * (1 if side == "l" else -1) - self.half
        if x < 0:
            return False
        b = cuts[min(int(x / self.wing), len(cuts) - 1)]
        near = self.wing
        return b[0] - near <= p[2] <= b[1] + near and b[2] - near <= p[1] <= b[3] + near

    def _held(self, p):
        """Whether a point below the arms is on none of the outlines of the body: a shield, a staff."""
        i = int((p[1] - self.low[1]) / self.step)
        own = [self.legs[s].get(i) for s in "lr"] if i < self.crotch else [self.trunk.get(i)]
        near = self.tall * (0.12 if i < 0.35 * self.crotch else 0.04 if i < 0.6 * self.crotch else 0) + self.cell  # the edge of a shoe is not held
        return not any(b and b[0] - near <= p[0] <= b[1] + near and b[2] - near <= p[2] <= b[3] + near for b in own)

    def _neck(self):
        shoulders = max(a["at"][1] + 0.6 * a["thick"] for a in self.arms.values())
        first = min(int((shoulders - self.low[1]) / self.step) + 1, skeleton.LEVELS - 4)

        def across(i):
            some = [b for b in self.cut(i) if b[0] - self.cell <= self.middle <= b[1] + self.cell]
            return max(map(_wide, some)) if some else math.inf
        rows = range(first, max(first + 1, int(first + 0.35 * (skeleton.LEVELS - first))))
        self.neck = self._y(min(rows, key=across))
        if self._y(self.crotch) - self.low[1] < 0.2 * (self.neck - self.low[1]):
            raise AssetError("has no skeleton and can't get one, because a robe or dress hides its legs")
        if self.neck - self._y(self.crotch) < 0.35 * (self.neck - self.low[1]):  # what sticks out there is a belt
            raise AssetError("has no skeleton and can't get one, because its arms are against its body. Choose one that holds them out")
        if self.tall + self.low[1] - self.neck < 0.05 * self.tall:
            raise AssetError("has no skeleton and can't get one: it has no head that could be found")

    def _bones(self):
        self.bones, self.parent = {}, {}

        def bone(name, place, parent=None):
            self.bones[name], self.parent[name] = place, parent
        self.fork = self._y(self.crotch)
        trunk = [self.trunk[i] for i in sorted(self.trunk)]
        deep = sum(skeleton._mid(b)[1] for b in trunk) / len(trunk)
        body = self.neck - self.fork
        self.hip = self.fork + 0.12 * body
        for name, share, parent in (("Hips", 0.15, None), ("Spine", 0.38, "Hips"), ("Chest", 0.64, "Spine"), ("Neck", 1.0, "Chest")):
            bone(name, (self.middle, self.fork + share * body, deep), parent)
        bone("Head", (self.middle, self.neck + 0.12 * (self.low[1] + self.tall - self.neck), deep), "Neck")
        for side, _ in SIDES:
            arm, end = self.arms[side], side.upper()
            for name, t, parent in (("UpperArm", 0.0, "Chest"), ("LowerArm", 0.42, f"UpperArm.{end}"), ("Hand", 0.78, f"LowerArm.{end}")):
                near = arm["middle"].get(round(t * 10))
                bone(f"{name}.{end}", near if t and near else _add(arm["at"], arm["way"], t * arm["long"]), parent)
            own, rows = self.legs[side], sorted(self.legs[side])
            foot = self.low[1]
            for name, share, parent in (("UpperLeg", 1.0, "Hips"), ("LowerLeg", 0.52, f"UpperLeg.{end}"), ("Foot", 0.13, f"LowerLeg.{end}")):
                y = foot + share * (self.hip - foot)
                x, z = skeleton._mid(own[min(rows, key=lambda i, y=y: abs(self._y(i) - y))])
                bone(f"{name}.{end}", (x, y, z), parent)
        self.order = list(self.bones)

    def _arm(self, p):
        """(the arm on this side, how much of the point it holds, how far along it is)"""
        side, sign = SIDES[0] if p[0] >= self.middle else SIDES[1]
        arm = self.arms[side]
        t = _dot(_add(p, arm["at"], -1), arm["way"]) / arm["long"]
        off = math.dist(p, _add(arm["at"], arm["way"], t * arm["long"])) / arm["thick"]
        out = (p[0] - self.middle) * sign / self.half
        i = int((p[1] - self.low[1]) / self.step)
        if i < self.pit:  # here it is an outline of its own
            return side, float(self._on(p, side) or out > 0.5 and t > 0.3 and self._held(p)), t
        if out > 1.1 and not self._on(p, side):  # an ear, a wide hat
            return side, 0.0, t
        much = skeleton._smooth(out, 0.75, 1.15) * (1.0 - skeleton._smooth(off, 1.7, 2.8) * (1.0 - skeleton._smooth(t, 0.6, 0.8)))  # a hand is wider than its arm
        return side, much * (1.0 - skeleton._smooth(p[1], self.neck, self.neck + 0.05 * self.tall) * (1.0 - skeleton._smooth(out, 1.6, 2.2))), t

    def pull(self, p):
        """{bone: how much} for a point, all of it together 1."""
        out = defaultdict(float)
        side, much, t = self._arm(p)
        rest, end = 1.0 - much, side.upper()
        if much:
            low, hand = skeleton._smooth(t, 0.34, 0.5), skeleton._smooth(t, 0.72, 0.84)
            out[f"UpperArm.{end}"] += much * (1.0 - low)
            out[f"LowerArm.{end}"] += much * (low - hand)
            out[f"Hand.{end}"] += much * hand
        if rest:
            leg = 1.0 - skeleton._smooth(p[1], self.fork - 0.02 * self.tall, self.hip + 0.05 * self.tall)
            if leg:
                h = (p[1] - self.low[1]) / (self.hip - self.low[1])
                upper, sole = skeleton._smooth(h, 0.44, 0.6), 1.0 - skeleton._smooth(h, 0.1, 0.2)
                gap = 0.03 * self.tall * skeleton._smooth(p[1], self.fork - 0.08 * self.tall, self.fork)  # only at the crotch do both pull
                left = skeleton._smooth(p[0] - self.middle, -gap, gap)
                for e, share in (("L", left), ("R", 1.0 - left)):
                    out[f"UpperLeg.{e}"] += rest * leg * share * upper
                    out[f"LowerLeg.{e}"] += rest * leg * share * (1.0 - upper - sole)
                    out[f"Foot.{e}"] += rest * leg * share * sole
                rest *= 1.0 - leg
        if rest:
            y = (p[1] - self.fork) / (self.neck - self.fork)
            spine, chest, neck, head = skeleton._smooth(y, 0.2, 0.45), skeleton._smooth(y, 0.5, 0.75), skeleton._smooth(y, 0.93, 1.03), skeleton._smooth(y, 1.0, 1.1)
            for name, share in (("Hips", 1.0 - spine), ("Spine", spine - chest), ("Chest", chest - neck), ("Neck", neck - head), ("Head", head)):
                out[name] += rest * share
        return {k: v for k, v in out.items() if v > 0}
