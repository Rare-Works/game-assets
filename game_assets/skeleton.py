"""Makes a skeleton for a still animal that stands on four legs, so it can move with the clips of other animals (fourlegs.py).
The model is cut in level slices from the ground up: four columns that stand on it are the legs, and where they run into each other the body begins.
What reaches out over the front legs is neck and head, the thin end behind is a tail. An animal that sits or lies down has no four columns, and is refused."""
import functools
import math
import struct
from collections import defaultdict

from . import AssetError, glb
from .motion import _add, _dot, _unit, cross

LEVELS = 120  # slices over the whole height
MOST = 100_000  # triangles: beyond that it takes minutes
ROUNDS = 8  # how often neighbors share their pull
UP = (0.0, 1.0, 0.0)


def _smooth(x, a, b):
    """0 up to a, 1 from b on, and an even curve between."""
    if a == b:
        return float(x >= b)
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _slice(triangles, y, cell):
    """What a level cut goes through: [(lowest x, highest x, lowest z, highest z)], one for each separate outline."""
    cells = defaultdict(list)
    for tri in triangles:
        cut = []
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            if (a[1] < y) != (b[1] < y):
                t = (y - a[1]) / (b[1] - a[1])
                cut.append((a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t))
        if len(cut) == 2:
            (ax, az), (bx, bz) = cut
            steps = max(1, math.ceil(max(abs(bx - ax), abs(bz - az)) / cell))
            for i in range(steps + 1):
                x, z = ax + (bx - ax) * i / steps, az + (bz - az) * i / steps
                cells[math.floor(x / cell), math.floor(z / cell)].append((x, z))
    out = []
    while cells:
        todo, points = [next(iter(cells))], []
        while todo:
            at = todo.pop()
            if at in cells:
                points += cells.pop(at)
                todo += [(at[0] + i, at[1] + k) for i in (-1, 0, 1) for k in (-1, 0, 1)]
        xs, zs = [p[0] for p in points], [p[1] for p in points]
        out.append((min(xs), max(xs), min(zs), max(zs)))
    # An outline inside another one is the inside of a wall, or a part that is stuck in it.
    return [a for a in out if not any(b != a and b[0] <= a[0] and b[1] >= a[1] and b[2] <= a[2] and b[3] >= a[3] for b in out)]


def _mid(b):
    return (b[0] + b[1]) / 2, (b[2] + b[3]) / 2


def _four(outlines, middle, wide, long):
    """The outlines of the four legs {"front.l": ...}, or None."""
    area = [(b[1] - b[0]) * (b[3] - b[2]) for b in outlines]
    legs = {}
    for side, sign in (("l", 1), ("r", -1)):
        mine = [b for b, a in zip(outlines, area, strict=True) if a > 0.12 * max(area) and (_mid(b)[0] - middle) * sign > 0.06 * wide]
        if len(mine) < 2:
            return None
        mine.sort(key=lambda b: _mid(b)[1])
        legs[f"back.{side}"], legs[f"front.{side}"] = mine[0], mine[-1]
    if min(_mid(legs[f"front.{s}"])[1] - _mid(legs[f"back.{s}"])[1] for s in "lr") < 0.2 * long:
        return None
    if any(abs(_mid(legs[f"{end}.l"])[1] - _mid(legs[f"{end}.r"])[1]) > 0.3 * long for end in ("front", "back")):
        return None  # a paw and the tail, not two legs
    return legs


def _read(triangles):
    """Where the parts of the animal are, in its own directions: x to its left, y up, z to the front."""
    points = [p for t in triangles for p in t]
    low, high = [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]
    wide, tall, long = (high[k] - low[k] for k in range(3))
    cell, middle = max(wide, long) / 90, (low[0] + high[0]) / 2
    step = tall / LEVELS
    count = int(LEVELS * 0.75)

    @functools.cache
    def cut(i):  # only when it is asked for: each one goes through every triangle
        return _slice(triangles, low[1] + (i + 0.5) * step, cell)

    found = None
    for start in range(1, LEVELS // 5):
        edges = [_mid(b)[0] for b in cut(start)]
        for middle in (middle, (min(edges) + max(edges)) / 2) if edges else ():  # a tail that swings to one side makes that side wider
            found = found or _four(cut(start), middle, wide, long)
        if found:
            break
    if not found:
        raise AssetError("has no skeleton and can't get one, because it doesn't stand on four separate legs. One that sits or lies down in its file stays that way: choose one that stands")
    if math.dist(_mid(found["front.l"]), _mid(found["back.r"])) > 4 * tall:  # from leg to leg: a long tail makes no animal flat
        raise AssetError("has no skeleton and can't get one: it is flat, not an animal that stands")
    legs = {leg: {start: b} for leg, b in found.items()}
    for i in range(start - 1, -1, -1):  # down to the ground: the foot
        for leg, own in legs.items():
            before = own[i + 1]  # a paw that ends higher than the others keeps its last outline
            own[i] = next((b for b in cut(i) if b[0] < before[1] and b[1] > before[0] and b[2] < before[3] and b[3] > before[2]), before)
    tops = {}
    for i in range(start + 1, count):
        for leg, own in legs.items():
            if leg in tops:
                continue
            x, z = _mid(own[i - 1])
            near = [b for b in cut(i) if b[0] - cell <= x <= b[1] + cell and b[2] - cell <= z <= b[3] + cell]
            b = min(near, key=lambda b, x=x, z=z: math.dist(_mid(b), (x, z)), default=None)
            before = own[i - 1]
            shared = b and any(b[0] <= _mid(o[max(o)])[0] <= b[1] and b[2] <= _mid(o[max(o)])[1] <= b[3] for k, o in legs.items() if k != leg)
            if not b or shared or (b[3] - b[2]) > 1.7 * (before[3] - before[2]) + cell or (b[1] - b[0]) > 1.7 * (before[1] - before[0]) + cell:
                tops[leg] = i
            else:
                own[i] = b
        if len(tops) == 4:
            break
    for leg in legs:
        tops.setdefault(leg, count)
    top = {end: low[1] + step * min(tops[f"{end}.l"], tops[f"{end}.r"]) for end in ("front", "back")}
    if min(top.values()) - low[1] < 0.06 * tall:
        raise AssetError("has no skeleton and can't get one: its legs are too short to walk on")
    return {"low": low, "high": high, "step": step, "cell": cell, "legs": legs, "top": top}


def _slanted(triangles):
    """[what may be the front], when four legs stand at an angle in the file"""
    low, high = (pick(p[1] for t in triangles for p in t) for pick in (min, max))
    size = max(max(p[k] for t in triangles for p in t) - min(p[k] for t in triangles for p in t) for k in (0, 2))
    for i in range(1, LEVELS // 5):
        cut = _slice(triangles, low + (i + 0.5) * (high - low) / LEVELS, size / 90)
        most = max(((b[1] - b[0]) * (b[3] - b[2]) for b in cut), default=0)
        legs = [_mid(b) for b in cut if (b[1] - b[0]) * (b[3] - b[2]) > 0.12 * most]
        if len(legs) == 4:
            a = legs[0]
            pairs = [((a, legs[k]), [p for j, p in enumerate(legs) if j not in (0, k)]) for k in (1, 2, 3)]
            one, two = min(pairs, key=lambda p: math.dist(*p[0]) + math.dist(*p[1]))  # left and right stand closer than front and back
            x, z = (one[0][k] + one[1][k] - two[0][k] - two[1][k] for k in (0, 1))
            angle = math.degrees(math.atan2(x, z))
            even = 45 * round(angle / 45)  # one paw a little ahead of the other turns the whole square
            fronts = [(math.sin(math.radians(a)), 0.0, math.cos(math.radians(a))) for a in ([even, angle] if abs(angle - even) < 16 else [angle])]

            def width(front):
                across = [_dot(p, cross(UP, front)) for t in triangles for p in t]
                return max(across) - min(across)
            return [min(fronts, key=width)]  # looked at from the front, an animal is at its narrowest
    return []


def _toes(legs):
    """How far the paws reach out to the front of the legs, against how thick those are; below 0 to the back."""
    out = 0.0
    for own in legs.values():
        top = max(own)
        paw, leg = [b for i, b in own.items() if i <= max(1, 0.15 * top)], [b for i, b in own.items() if 0.3 * top <= i <= 0.55 * top]
        if paw and leg:
            (a, b), (c, d) = ((sum(o[2] for o in some) / len(some), sum(o[3] for o in some) / len(some)) for some in (paw, leg))
            out += ((b - d) - (c - a)) / max(d - c, 1e-9)
    return out


def _forward(triangles, seen):
    """Above 0 when the head is in front, below 0 when that is the tail. Long paws tell; else the head is the end that is larger, reaches out farther, is higher up and has more detail."""
    toes = _toes(seen["legs"])
    if abs(toes) > 1:
        return math.copysign(10.0, toes)
    legs, low, tall = seen["legs"], seen["low"][1], seen["high"][1] - seen["low"][1]
    ends = []
    for sign, pick, end in ((1, max, "front"), (-1, min, "back")):
        edge = pick(_mid(b)[1] for side in "lr" for b in legs[f"{end}.{side}"].values())
        size = far = high = count = 1e-6
        for t in triangles:
            z = (t[0][2] + t[1][2] + t[2][2]) / 3
            if (z - edge) * sign > 0:
                much = math.hypot(*cross(_add(t[1], t[0], -1), _add(t[2], t[0], -1)))
                size, far, high, count = size + much, far + much * abs(z - edge), high + much * ((t[0][1] + t[1][1] + t[2][1]) / 3 - low), count + 1
        ends.append((math.log(size), math.log(far / size), high / size / tall, math.log(count)))
    size, far, high, count = (a - b for a, b in zip(*ends, strict=True))
    return size + far + 3 * high + count + 0.5 * toes


def _seen(triangles, front):
    space = cross(UP, front), UP, front
    turned = [tuple(tuple(_dot(p, d) for d in space) for p in t) for t in triangles]
    return space, turned, _read(turned)


def _side(triangles):
    """-> (how the model stands: its left, up, front), looked at from the four legs"""
    failed, best = None, None
    for front in ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), *_slanted(triangles)):
        try:
            space, turned, seen = _seen(triangles, front)
        except AssetError as e:
            failed = failed or e
            continue
        legs = {leg: sum(_mid(b)[1] for b in own.values()) / len(own) for leg, own in seen["legs"].items()}
        wide, _, deep = (seen["high"][k] - seen["low"][k] for k in range(3))
        long = legs["front.l"] + legs["front.r"] - legs["back.l"] - legs["back.r"] + 0.2 * deep - 0.25 * wide
        if not best or long > best[0] + 0.02 * deep:  # from the side it has four legs too, but a body is longer than wide
            best = long, front, space, turned, seen
    if not best:
        raise failed
    _, front, space, turned, seen = best
    if _forward(turned, seen) + 0.5 * (front[2] > 0.9) - 0.5 * (front[2] < -0.9) < 0:  # most files have it look along +z
        return _seen(triangles, tuple(-x for x in front))
    return space, turned, seen


class Plan:
    """The bones, and how much each one pulls at a point."""

    def __init__(self, triangles):
        self.space, turned, seen = _side(triangles)
        self.seen, points = seen, [p for t in turned for p in t]
        low, high = seen["low"], seen["high"]
        self.tall = high[1] - low[1]
        at = {leg: {i: _mid(b) for i, b in own.items()} for leg, own in seen["legs"].items()}
        z = {end: sum(at[f"{end}.{s}"][max(at[f"{end}.{s}"])][1] for s in "lr") / 2 for end in ("front", "back")}
        self.z, self.long = z, z["front"] - z["back"]
        middle = self.middle = sum(at[leg][max(at[leg])][0] for leg in at) / 4
        trunk = [p for p in points if z["back"] + 0.35 * self.long < p[2] < z["back"] + 0.65 * self.long and p[1] > min(seen["top"].values())]
        trunk = trunk or [p for p in points if z["back"] <= p[2] <= z["front"]]
        self.belly, self.back = min(p[1] for p in trunk), max(p[1] for p in trunk)
        thick = self.back - self.belly
        spine = self.belly + 0.62 * thick
        self.bones, self.parent = {}, {}

        def bone(name, place, parent=None):
            self.bones[name], self.parent[name] = place, parent
        bone("Hips", (middle, spine, z["back"]))
        bone("Spine", (middle, spine, z["back"] + 0.5 * self.long), "Hips")
        bone("Chest", (middle, spine, z["front"]), "Spine")
        self.joint = {}
        for leg, own in at.items():
            end, side = leg.split(".")
            top = seen["top"][end]
            joint = self.joint[leg] = top + 0.3 * max(spine - top, 0.0)
            name, foot, rows = end.capitalize(), low[1], sorted(own)

            def there(y, own=own, rows=rows):
                i = min(rows, key=lambda i: abs(low[1] + (i + 0.5) * seen["step"] - y))
                return own[i][0], y, own[i][1]
            height = joint - foot
            bone(f"{name}UpperLeg.{side.upper()}", there(joint), "Chest" if end == "front" else "Hips")
            bone(f"{name}LowerLeg.{side.upper()}", there(foot + 0.52 * height), f"{name}UpperLeg.{side.upper()}")
            bone(f"{name}Foot.{side.upper()}", there(foot + 0.16 * height), f"{name}LowerLeg.{side.upper()}")
        # Neck and head: everything that reaches out over the front legs, or stands higher than the back there.
        ahead = max(b[3] for leg in ("front.l", "front.r") for i, b in seen["legs"][leg].items())
        out = [p for p in points if p[2] > ahead and p[1] > self.belly - 0.2 * thick or p[2] > z["back"] + 0.75 * self.long and p[1] > self.back + 0.12 * thick]
        self.neck = None
        if out:
            head = tuple(sum(p[k] for p in out) / len(out) for k in range(3))
            base = (middle, spine, z["front"])
            way = (0.0, head[1] - base[1], head[2] - base[2])
            reach = math.hypot(*way)
            if reach > 0.12 * self.tall:
                self.neck = base, tuple(x / reach for x in way), reach
                bone("Neck", _add(base, way, 0.25), "Chest")
                bone("Head", _add(base, way, 0.62), "Neck")
        self._tail(points, bone)
        self.order = list(self.bones)

    def _tail(self, points, bone):
        """The thin end behind the back legs."""
        self.tail = None
        rows, count = defaultdict(list), 40
        rear, full = min(p[2] for p in points), self.z["back"]
        size = (full - rear) / count
        if size <= 0:
            return
        for p in points:
            if p[2] < full and p[1] > self.seen["low"][1] + 0.12 * self.tall:
                rows[int((p[2] - rear) / size)].append(p)

        def spread(some):
            return math.sqrt((max(p[0] for p in some) - min(p[0] for p in some)) * (max(p[1] for p in some) - min(p[1] for p in some))) if some else 0.0
        trunk = max(spread(rows[i]) for i in range(count))
        edge = next((i for i in range(count) if spread(rows[i]) > 0.5 * trunk), count)
        tail = [p for i in range(edge) for p in rows[i]]
        if len(tail) < 12 or edge * size < 0.05 * self.long:
            return
        start = rear + edge * size
        near = [p for p in tail if p[2] > start - 2.5 * size] or tail
        base = tuple(sum(p[k] for p in near) / len(near) for k in range(3))
        tip = max(tail, key=lambda p: math.dist(p, base))
        long = math.dist(tip, base)
        self.tail = start, base, long, size
        for i in range(3):
            ring = [p for p in tail if abs(math.dist(p, base) / long - i / 3) < 0.12] or [base]
            bone(f"Tail{i + 1}", base if i == 0 else tuple(sum(p[k] for p in ring) / len(ring) for k in range(3)), f"Tail{i}" if i else "Hips")

    def _leg(self, p):
        """(the leg that a point is on, how much of it is leg)"""
        best, low = (math.inf, None, 0.0), self.seen["low"][1]
        for leg, own in self.seen["legs"].items():
            end, side = leg.split(".")
            sign = 1 if side == "l" else -1
            i = min(int((p[1] - low) / self.seen["step"]), max(own))
            b = own.get(i) or own[min(own, key=lambda k: abs(k - i))]
            if i <= 0.25 * max(own):  # the underside of a paw is narrow, but all of the paw is around it
                paw = [o for k, o in own.items() if k <= 0.25 * max(own)]
                b = min(o[0] for o in paw), max(o[1] for o in paw), min(o[2] for o in paw), max(o[3] for o in paw)
            half, deep = (b[1] - b[0]) / 2, (b[3] - b[2]) / 2
            off = max((abs(p[0] - _mid(b)[0]) - half) / max(half, 1e-9), (abs(p[2] - _mid(b)[1]) - deep) / max(deep, 1e-9))
            away = math.hypot(max(abs(p[0] - _mid(b)[0]) - half, 0.0), max(abs(p[2] - _mid(b)[1]) - deep, 0.0))
            top, joint = self.seen["top"][end], self.joint[leg]
            if p[1] <= top:
                near = _smooth(p[1], low + 0.25 * (top - low), low + 0.5 * (top - low))  # claws reach far out of a paw, and nothing else is down there but a tail
                much = 1.0 - _smooth(off, 0.25 + 1.75 * (1.0 - near), 0.7 + 2.3 * (1.0 - near))
            else:
                much = (1.0 - _smooth(p[1], top - 0.1 * (joint - low), joint + 0.6 * (joint - top) + 0.02 * self.tall)) * (1.0 - _smooth(off, 0.1, 0.9))
                much *= _smooth((p[0] - self.middle) * sign, -0.02 * self.tall, 0.06 * self.tall)
            if away < best[0] or away == best[0] and much > best[2]:
                best = away, leg, much
        return best[1:]

    def pull(self, p):
        """{bone: how much} for a point, all of it together 1."""
        out = defaultdict(float)
        leg, much = self._leg(p)
        rest = 1.0 - much
        if much:
            end, side = leg.split(".")
            name, foot = end.capitalize(), self.seen["low"][1]
            h = (p[1] - foot) / (self.joint[leg] - foot)
            upper, sole = _smooth(h, 0.42, 0.62), 1.0 - _smooth(h, 0.1, 0.22)
            out[f"{name}UpperLeg.{side.upper()}"] += much * upper
            out[f"{name}Foot.{side.upper()}"] += much * sole
            out[f"{name}LowerLeg.{side.upper()}"] += much * (1.0 - upper - sole)
        if rest and self.tail:
            start, base, long, size = self.tail
            share = 1.0 - _smooth(p[2], start - size, start + 2 * size)
            if share:
                t = math.dist(p, base) / long * 3
                second, third = _smooth(t, 0.6, 1.4), _smooth(t, 1.6, 2.4)
                out["Tail1"] += rest * share * (1.0 - second)
                out["Tail2"] += rest * share * (second - third)
                out["Tail3"] += rest * share * third
                rest *= 1.0 - share
        if rest and self.neck:
            base, way, reach = self.neck
            t = _dot(_add(p, base, -1), way) / reach
            neck, head = _smooth(t, 0.05, 0.45), _smooth(t, 0.42, 0.8)
            out["Head"] += rest * head
            out["Neck"] += rest * (neck - head)
            rest *= 1.0 - neck
        if rest:
            t = (p[2] - self.z["back"]) / self.long
            first, last = _smooth(t, 0.0, 0.5), _smooth(t, 0.5, 1.0)
            out["Hips"] += rest * (1.0 - first)
            out["Spine"] += rest * (first - last)
            out["Chest"] += rest * last
        return dict(out)


def _shared(points, order, pulls, near):
    """The pulls with those of the points around mixed in, so skin between two bones stretches evenly. near: how far apart neighbors may be."""
    same, first = {}, []
    for p in points:
        first.append(same.setdefault(tuple(round(x, 5) for x in p), len(first)))
    around = defaultdict(dict)
    for i in range(0, len(order) - 2, 3):
        a, b, c = (first[order[i + k]] for k in range(3))
        for x, y in ((a, b), (b, c), (c, a)):
            if x != y and y not in around[x]:
                around[x][y] = around[y][x] = math.exp(-(math.dist(points[x], points[y]) / near) ** 2)
    todo = [i for i, some in around.items() if any(pulls[k] != pulls[i] for k in some)]
    now = {i: pulls[i] for i in set(first)}
    for _ in range(ROUNDS):
        new = {}
        for i in todo:
            mix, whole = defaultdict(float), 1.0
            for k, v in now[i].items():
                mix[k] += v
            for other, much in around[i].items():
                whole += much
                for k, v in now[other].items():
                    mix[k] += v * much
            new[i] = {k: v / whole for k, v in mix.items() if v > 0.002 * whole}
        now |= new
    return [now[i] for i in first]


def _loose(points, order):
    """Which piece each point belongs to: points in the same place count as one, and a triangle holds its corners together."""
    same, first = {}, []
    for i, p in enumerate(points):
        first.append(same.setdefault(tuple(round(x, 5) for x in p), i))
    above = list(range(len(points)))

    def root(i):
        while above[i] != i:
            above[i] = above[above[i]]
            i = above[i]
        return i
    for i in range(0, len(order) - 2, 3):
        a = root(first[order[i]])
        for k in (1, 2):
            above[root(first[order[i + k]])] = a
    return [root(first[i]) for i in range(len(points))]


def plan(data, body=Plan):
    """The Plan for a .glb of a still animal, or a twolegs.Person for one of a person. Raises AssetError with the reason when it can't have a skeleton."""
    doc = glb.document(data)
    if doc.get("skins") or doc.get("animations"):
        raise AssetError("has moves of its own but no skeleton, so it can't take others")
    if (many := sum(glb.triangles(data))) > MOST:
        raise AssetError(f"has no skeleton, and with {many:,} triangles it is too heavy to get one here (at most {MOST:,}). Choose a lighter one")
    triangles = glb.solid(data, MOST)
    if not triangles:
        raise AssetError("has no skeleton and can't get one: its body can't be read")
    return body(triangles)


def make(data, body=Plan):
    """data: a .glb of a still animal or person. -> the same with a skeleton, standing just as it did"""
    doc, blob = glb.split(data)
    body = plan(data, body)
    places, nodes, blob = glb._places(doc, {}), doc["nodes"], bytearray(blob)
    bones = {name: len(nodes) + 1 + i for i, name in enumerate(body.order)}

    def world(p):
        return tuple(sum(p[k] * body.space[k][i] for k in range(3)) for i in range(3))
    where = {name: world(p) for name, p in body.bones.items()}

    def store(rows, kind, form, code, more=None):
        blob.extend(b"\0" * (-len(blob) % 4))
        flat = [x for row in rows for x in row]
        start = len(blob)
        blob.extend(struct.pack(f"<{len(flat)}{form}", *flat))
        doc["bufferViews"].append({"buffer": 0, "byteOffset": start, "byteLength": len(blob) - start})
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": code, "count": len(rows), "type": kind} | (more or {}))
        return len(doc["accessors"]) - 1

    bodies = []
    for n, place in places.items():
        if "mesh" not in nodes[n]:
            continue
        turn = [_unit(place[c * 4:c * 4 + 3]) for c in range(3)]
        mirrored = _dot(cross(turn[0], turn[1]), turn[2]) < 0
        parts = []
        for part in doc["meshes"][nodes[n]["mesh"]]["primitives"]:
            has = {k: v for k, v in part["attributes"].items() if k not in ("TANGENT",)}
            raw = glb._values(doc, blob, has["POSITION"])
            points = [tuple(sum(place[c * 4 + k] * p[c] for c in range(3)) + place[12 + k] for k in range(3)) for p in raw]
            order = [i for i, in glb._values(doc, blob, part["indices"])] if "indices" in part else list(range(len(points)))
            has["POSITION"] = store(points, "VEC3", "f", 5126, {"min": [min(p[k] for p in points) for k in range(3)], "max": [max(p[k] for p in points) for k in range(3)]})
            if "NORMAL" in has:
                has["NORMAL"] = store([_unit(tuple(sum(turn[c][k] * v[c] for c in range(3)) for k in range(3))) for v in glb._values(doc, blob, has["NORMAL"])], "VEC3", "f", 5126)
            own = [tuple(_dot(p, d) for d in body.space) for p in points]
            pieces, piece = defaultdict(list), _loose(points, order)
            for i, k in enumerate(piece):
                pieces[k].append(i)
            pulls = [None] * len(points)
            for some in pieces.values():
                box = [(min(own[i][k] for i in some), max(own[i][k] for i in some)) for k in range(3)]
                if max(b - a for a, b in box) < 0.3 * body.tall:  # an eye, a horn or a hoof is not bent
                    pull = body.pull(tuple((a + b) / 2 for a, b in box))
                    for i in some:
                        pulls[i] = pull
                else:
                    for i in some:
                        pulls[i] = body.pull(own[i])
            pulls = _shared(points, order, pulls, 0.05 * body.tall)
            names = {name: i for i, name in enumerate(body.order)}
            rows = []
            for p in pulls:
                most = sorted(p.items(), key=lambda x: -x[1])[:4]
                whole = sum(v for _, v in most)
                rows.append([(k, v / whole) for k, v in most] + [(body.order[0], 0.0)] * (4 - len(most)))
            has["JOINTS_0"] = store([[names[k] for k, _ in row] for row in rows], "VEC4", "B", 5121)
            has["WEIGHTS_0"] = store([[v for _, v in row] for row in rows], "VEC4", "f", 5126)
            new = {k: v for k, v in part.items() if k != "targets"} | {"attributes": has}
            if mirrored and part.get("mode", 4) == 4:  # its triangles would show their inside now
                new["indices"] = store([(i,) for t in range(0, len(order) - 2, 3) for i in (order[t], order[t + 2], order[t + 1])], "SCALAR", "I", 5125)
            parts.append(new)
        doc["meshes"].append({"name": nodes[n].get("name", "body"), "primitives": parts})
        bodies.append({"name": nodes[n].get("name", "body"), "mesh": len(doc["meshes"]) - 1, "skin": 0})
    turned = [[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *(-x for x in where[name]), 1] for name in body.order]
    doc["skins"] = [{"joints": [bones[name] for name in body.order], "skeleton": bones["Hips"], "inverseBindMatrices": store(turned, "MAT4", "f", 5126)}]
    # The old nodes go: the bones say now where everything is.
    first = len(bodies) + 1
    bones = {name: first + i for i, name in enumerate(body.order)}
    doc["skins"][0] |= {"joints": list(bones.values()), "skeleton": bones["Hips"]}
    skeleton = []
    for name in body.order:
        up = body.parent[name]
        own = {"name": name, "translation": list(_add(where[name], where[up], -1) if up else where[name])}
        if kids := [bones[k] for k in body.order if body.parent[k] == name]:
            own["children"] = kids
        skeleton.append(own)
    doc["nodes"] = [{"name": "Body", "children": [bones["Hips"], *range(1, first)]}, *bodies, *skeleton]
    doc["scenes"], doc["scene"] = [{"nodes": [0]}], 0
    kept = [b["mesh"] for b in bodies]
    doc["meshes"] = [doc["meshes"][k] for k in kept]
    for i, b in enumerate(bodies):
        b["mesh"] = i
    return glb.rebuilt(doc, bytes(blob))
