"""What is wrong with the shape of a model, and mending it: faces that point inward, small holes, faces twice in one place.
Only which points a face uses is changed, and which way the light meets it. Colors, textures, bones and moves stay as they are."""
import bisect
import math
import struct
from collections import Counter, defaultdict

from . import AssetError, glb
from .motion import _add, _dot, cross

MOST = 200_000  # triangles: with more it takes too long
HOLE = 0.08  # of the size of its mesh: a wider opening is a neck, a cup or a sleeve


def _area(t):
    return cross(_add(t[1], t[0], -1), _add(t[2], t[0], -1))


def _edges(t):
    return (t[0], t[1]), (t[1], t[2]), (t[2], t[0])


class _Mesh:
    """One mesh: its faces with the points that lie on each other as one, whatever material they have."""

    def __init__(self, doc, blob, mesh):
        self.parts, self.at, self.faces, self.flat, self.twice = [], [], [], [], []  # a face: (part, its three numbers there, the same as places)
        places, raw = {}, []
        for part in mesh["primitives"]:
            if part.get("mode", 4) != 4:
                continue
            points = glb._values(doc, blob, part["attributes"]["POSITION"])
            order = [i for (i,) in glb._values(doc, blob, part["indices"]) or ()] if "indices" in part else range(len(points or ()))
            if not points or not order:
                raise AssetError("This model's data is packed in a way the tool can't look into.")
            raw.append((part, points, order))
        every = [p for _, points, _ in raw for p in points]
        self.low = [min((p[k] for p in every), default=0) for k in range(3)]
        self.size = math.dist(self.low, [max((p[k] for p in every), default=0) for k in range(3)]) or 1
        for n, (part, points, order) in enumerate(raw):
            self.parts.append(part)
            seen = set()
            number = [places.setdefault(tuple(round((v - lo) / self.size * 1e6) for v, lo in zip(p, self.low, strict=True)), len(places)) for p in points]
            self.at += [None] * (len(places) - len(self.at))
            for i, p in zip(number, points, strict=True):
                self.at[i] = p
            for k in range(0, len(order) - 2, 3):
                own = tuple(order[k:k + 3])
                face = tuple(number[i] for i in own)
                first = face.index(min(face))
                if len(set(face)) < 3:
                    self.flat.append((n, own, face))
                elif (same := face[first:] + face[:first]) in seen:
                    self.twice.append((n, own, face))
                else:
                    seen.add(same)
                    self.faces.append((n, own, face))
        self.turned = self._turned()
        self.holes = self._holes()

    def _pieces(self):
        """The faces that hang together, as [{face: 1 or -1}]: which ones go the same way round. None for a piece where that can't be said."""
        beside = defaultdict(list)
        for f, (_, _, face) in enumerate(self.faces):
            for a, b in _edges(face):
                beside[min(a, b), max(a, b)].append((f, a < b))
        self.beside, out, done = beside, [], set()
        for start in range(len(self.faces)):
            if start in done:
                continue
            piece, todo, sure = {start: 1}, [start], True
            while todo:
                f = todo.pop()
                for a, b in _edges(self.faces[f][2]):
                    if len(both := beside[min(a, b), max(a, b)]) != 2:  # an edge of a sheet, or where more than two meet
                        continue
                    (g, way), (h, other) = both
                    if g == h:
                        continue
                    next_, same = (h if g == f else g), way != other
                    sign = piece[f] if same else -piece[f]
                    if next_ not in piece:
                        piece[next_] = sign
                        todo.append(next_)
                    elif piece[next_] != sign:
                        sure = False
            done |= set(piece)
            if sure:
                out.append(piece)
        return out

    def _turned(self):
        """The faces that point the wrong way."""
        found, self.closed = [], []
        for piece in self._pieces():
            shape = {f: [self.at[i] for i in self.faces[f][2]] for f in piece}
            points = [p for t in shape.values() for p in t]
            box = [(min(p[k] for p in points), max(p[k] for p in points)) for k in range(3)]
            middle = [(a + b) / 2 for a, b in box]
            room = sum(piece[f] * _dot(_add(t[0], middle, -1), cross(_add(t[1], middle, -1), _add(t[2], middle, -1))) for f, t in shape.items()) / 6
            sides = [e for f in piece for a, b in _edges(self.faces[f][2]) for e in ((min(a, b), max(a, b)),)]
            alone = sum(len(self.beside[e]) == 1 for e in sides)
            closed = alone <= 0.05 * len(sides) and abs(room) > 0.02 * math.prod(b - a for a, b in box)
            if closed:
                right = 1 if room > 0 else -1
                self.closed.append((set(piece), box))
            else:  # a sheet has no outside: the few go along with the many
                right = 1 if sum(piece[f] * math.hypot(*_area(t)) for f, t in shape.items()) >= 0 else -1
            found.append((box, closed, {f for f, sign in piece.items() if sign != right}, len(piece)))
        out, right = set(), sorted(box for box, _, wrong, many in found if len(wrong) < many)
        for box, closed, wrong, many in found:
            if closed and len(wrong) == many:
                low, high = box[0]
                near = right[bisect.bisect_left(right, [(low,)]):bisect.bisect_right(right, [(low + 0.3 * (high - low), math.inf)])]
                if any(all(a <= c and d <= b and d - c > 0.7 * (b - a) for (a, b), (c, d) in zip(box, other, strict=True)) for other in near):
                    continue  # a drawn outline: a wider copy that is turned inside out on purpose
            out |= wrong
        return out

    def _holes(self):
        """The small holes in what is closed otherwise, each as the new faces that close it: [(part, [three of its own numbers, ...]), ...]"""
        out, whole = [], {f for piece, _ in self.closed for f in piece}
        after, own = defaultdict(list), {}
        for f in whole:
            n, mine, face = self.faces[f]
            if f in self.turned:
                mine, face = mine[::-1], face[::-1]
            for (a, b), (i, j) in zip(_edges(face), _edges(mine), strict=True):
                if len(self.beside[min(a, b), max(a, b)]) == 1:
                    after[b].append(a)
                    own[n, a], own[n, b] = i, j
                    own.setdefault(a, n)
        done = set()
        for start in list(after):
            ring, at = [], start
            while at not in done and len(after.get(at, ())) == 1 and len(ring) <= 64:
                done.add(at)
                ring.append(at)
                at = after[at][0]
            points = [self.at[i] for i in ring]
            if at != start or len(ring) < 3 or math.dist(*([f(p[k] for p in points) for k in range(3)] for f in (min, max))) > HOLE * self.size:
                continue
            part = own.get(ring[0])
            if all((part, i) in own for i in ring) and (new := _filled(ring, self.at)):
                out.append((part, [tuple(own[part, i] for i in t) for t in new]))
        return out


def _filled(ring, at):
    """The triangles that fill a ring of places, going round as it does."""
    points = [at[i] for i in ring]
    up = [0.0, 0.0, 0.0]
    for a, b in zip(points, points[1:] + points[:1], strict=True):
        up = _add(up, cross(_add(a, points[0], -1), _add(b, points[0], -1)))
    if not math.hypot(*up):
        return []
    left, out = list(ring), []
    while len(left) > 3:
        for k in range(len(left)):
            a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
            t = [at[a], at[b], at[c]]
            if _dot(_area(t), up) > 0 and not any(all(_dot(_area([t[j], t[(j + 1) % 3], at[p]]), up) >= 0 for j in range(3)) for p in left if p not in (a, b, c)):
                out.append((a, b, c))
                del left[k]
                break
        else:
            return []
    return [*out, tuple(left)]


def _read(data):
    if sum(glb.triangles(data)) > MOST:
        raise AssetError(f"This model has more than {MOST:,} triangles, too many to look through.")
    doc, blob = glb.split(data)
    return doc, blob, [_Mesh(doc, blob, mesh) for mesh in doc.get("meshes", [])]


def _count(meshes):
    return {"faces": sum(len(m.faces) + len(m.flat) + len(m.twice) for m in meshes), "inward": sum(len(m.turned) for m in meshes),
            "holes": sum(len(m.holes) for m in meshes), "twice": sum(len(m.twice) for m in meshes)}


def faults(data):
    """{"faces": how many it has, "inward", "holes", "twice"}. None when it can't be read, or has too many triangles."""
    try:
        return _count(_read(data)[2])
    except (AssetError, KeyError, IndexError, TypeError, ValueError, struct.error):
        return None


def told(found):
    """What is wrong with it in words, "" for nothing."""
    def some(n, one, more):
        return f"{n:,} {one if n == 1 else more}"
    return "; ".join(filter(None, [
        found["inward"] and f"{found['inward']:,} of its {found['faces']:,} faces point inward, so you look right through it there, or it is dark",
        found["holes"] and some(found["holes"], "small hole", "small holes"),
        found["twice"] and some(found["twice"], "face is", "faces are") + " in the same place twice"]))


def mended(data):
    """-> (the .glb with all of that put right, what was found)"""
    try:
        doc, blob, meshes = _read(data)
    except (KeyError, IndexError, TypeError, ValueError, struct.error):
        raise AssetError("This model's data is packed in a way the tool can't look into.") from None
    found, blob = _count(meshes), bytearray(blob)

    def written(rows, form, more):
        blob.extend(b"\0" * (-len(blob) % 4))
        data = b"".join(struct.pack(form, *row) for row in rows)
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
        blob.extend(data)
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "count": len(rows)} | more)
        return len(doc["accessors"]) - 1

    for mesh in meshes:
        faces, wrong = defaultdict(list), defaultdict(set)
        for f, (n, own, _) in enumerate(mesh.faces):
            faces[n].append(own[::-1] if f in mesh.turned else own)
            if f in mesh.turned:
                wrong[n] |= set(own)
        for n, new in mesh.holes:
            faces[n] += new
        for n in {f[0] for f in mesh.flat + mesh.twice} | set(wrong) | {n for n, _ in mesh.holes}:
            part = mesh.parts[n]
            if n in wrong and "NORMAL" in part["attributes"]:
                _lit(doc, blob, part, faces[n], wrong[n], written)
            if not faces[n]:  # nothing but flat faces: a part can't be empty
                continue
            wide = max(map(max, faces[n])) > 65534
            part["indices"] = written(faces[n], "<3I" if wide else "<3H", {"componentType": 5125 if wide else 5123, "type": "SCALAR"})
            doc["accessors"][-1]["count"] *= 3
    return glb.rebuilt(doc, bytes(blob)), found


def _lit(doc, blob, part, faces, among, written):
    """Turns the light of the points whose face was turned, where it came from the inside."""
    def read(n):
        if rows := glb._values(doc, blob, n):
            return rows
        raise AssetError("This model's data is packed in a way the tool can't change.")
    points, light = read(part["attributes"]["POSITION"]), read(part["attributes"]["NORMAL"])
    toward = Counter()
    for f in faces:
        up = _area([points[i] for i in f])
        for i in f:
            toward[i] += _dot(up, light[i])
    back = {i for i in among if toward[i] < 0}
    if not back:
        return
    part["attributes"]["NORMAL"] = written([tuple(-v for v in r) if i in back else r for i, r in enumerate(light)], "<3f", {"componentType": 5126, "type": "VEC3"})
    if "TANGENT" in part["attributes"]:
        part["attributes"]["TANGENT"] = written([(*r[:3], -r[3]) if i in back else r for i, r in enumerate(read(part["attributes"]["TANGENT"]))], "<4f", {"componentType": 5126, "type": "VEC4"})
    for target in part.get("targets", []):
        if "NORMAL" in target:
            target["NORMAL"] = written([tuple(-v for v in r) if i in back else r for i, r in enumerate(read(target["NORMAL"]))], "<3f", {"componentType": 5126, "type": "VEC3"})
