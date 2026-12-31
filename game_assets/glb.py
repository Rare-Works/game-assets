"""Packs a .gltf and the files it points at into one .glb, so a model is always one file at one path."""
import base64
import bisect
import json
import math
import re
import struct
import urllib.parse

from . import AssetError

_MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}


def pack(gltf_bytes, load):
    """load(relative_path) -> bytes for each external file."""
    doc = json.loads(gltf_bytes)
    blob = bytearray()

    def add(data):
        blob.extend(b"\0" * (-len(blob) % 4))
        start = len(blob)
        blob.extend(data)
        return start

    def read(uri):
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        return load(urllib.parse.unquote(uri))

    if not str(doc.get("asset", {}).get("version", "2")).startswith("2"):
        raise AssetError("This model is in the first version of glTF, which today's engines don't read. Pick another one.")
    starts = [add(read(b["uri"])) for b in doc.get("buffers", [])]
    views = doc.setdefault("bufferViews", [])
    for v in views:
        v["byteOffset"] = v.get("byteOffset", 0) + starts[v["buffer"]]
        v["buffer"] = 0
    for image in doc.get("images", []):
        uri = image.pop("uri", None)
        if uri is None:
            continue
        data = read(uri)
        if "mimeType" not in image:
            image["mimeType"] = uri[5:].split(";")[0] if uri.startswith("data:") else _MIME.get(uri.rsplit(".", 1)[-1].lower())
        if not image["mimeType"]:
            raise AssetError(f"The model uses a picture of an unknown type: {uri}")
        image["bufferView"] = len(views)
        views.append({"buffer": 0, "byteOffset": add(data), "byteLength": len(data)})
    blob.extend(b"\0" * (-len(blob) % 4))
    doc["buffers"] = [{"byteLength": len(blob)}]
    if not views:
        del doc["bufferViews"]
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(blob)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))


def textures_named(some, name=""):
    """Every (what it is for, like baseColorTexture, the number of the texture) in a part of a model's materials, extensions included"""
    if isinstance(some, dict):
        if name.endswith("Texture") and "index" in some:
            yield name, some["index"]
        for k, v in some.items():
            yield from textures_named(v, k)
    elif isinstance(some, list):
        for v in some:
            yield from textures_named(v)


def whole(data):
    """split(), when the length the file states is the length it has. Raises ValueError when it was cut short."""
    if len(data) < 20 or struct.unpack_from("<I", data, 8)[0] != len(data):
        raise ValueError
    return split(data)


def split(data):
    """-> (the JSON part of a .glb, its binary part)"""
    doc = document(data)
    at = 20 + struct.unpack_from("<I", data, 12)[0]
    if len(data) < at + 8:
        return doc, b""
    return doc, data[at + 8:at + 8 + struct.unpack_from("<I", data, at)[0]]


def _numbered(doc):
    """Every place that names an accessor, as (dict or list, key)."""
    for mesh in doc.get("meshes", []):
        for part in mesh["primitives"]:
            for named in (part["attributes"], *part.get("targets", [])):
                yield from ((named, k) for k in named)
            if "indices" in part:
                yield part, "indices"
    for skin in doc.get("skins", []):
        if "inverseBindMatrices" in skin:
            yield skin, "inverseBindMatrices"
    for anim in doc.get("animations", []):
        for s in anim["samplers"]:
            yield from ((s, k) for k in ("input", "output"))
    for node in doc.get("nodes", []):
        if copies := node.get("extensions", {}).get("EXT_mesh_gpu_instancing"):
            yield from ((copies["attributes"], k) for k in copies["attributes"])


def _views(some):
    """Every dict that names a bufferView, however deep: accessors, pictures and what extensions add."""
    if isinstance(some, dict):
        if isinstance(some.get("bufferView"), int):
            yield some
        for k, v in some.items():
            if k != "extras":
                yield from _views(v)
    elif isinstance(some, list):
        for v in some:
            yield from _views(v)


def rebuilt(doc, blob, pictures=None):
    """The .glb again with only the data its JSON part still uses. pictures: {number of a picture: (new bytes, its type)}"""
    if any("extensions" in v for v in doc.get("bufferViews", [])) or len(doc.get("buffers", [])) > 1 or "EXT_structural_metadata" in doc.get("extensionsUsed", []):
        raise AssetError("This model's data is packed in a way the tool can't change. Place it as it is.")
    places = list(_numbered(doc))
    used = sorted({where[k] for where, k in places})
    new = {old: n for n, old in enumerate(used)}
    for where, k in places:
        where[k] = new[where[k]]
    if "accessors" in doc:
        doc["accessors"] = [doc["accessors"][n] for n in used]
        if not used:
            del doc["accessors"]
    own, views, out, moved = {}, doc.pop("bufferViews", []), bytearray(), {}
    for n, (data, kind) in (pictures or {}).items():
        own[id(doc["images"][n])] = data
        doc["images"][n]["mimeType"] = kind
    kept = []
    for user in _views(doc):
        old = user["bufferView"]
        if id(user) not in own and old in moved:
            user["bufferView"] = moved[old]
            continue
        start, size = views[old].get("byteOffset", 0), views[old]["byteLength"]
        data = own.get(id(user)) or blob[start:start + size]
        out.extend(b"\0" * (-len(out) % 4))
        kept.append({k: v for k, v in views[old].items() if k != "byteOffset"} | {"buffer": 0, "byteOffset": len(out), "byteLength": len(data)})
        out.extend(data)
        user["bufferView"] = len(kept) - 1
        if id(user) not in own:
            moved[old] = len(kept) - 1
    out.extend(b"\0" * (-len(out) % 4))
    doc.pop("buffers", None)
    if kept:
        doc["bufferViews"], doc["buffers"] = kept, [{"byteLength": len(out)}]
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + (8 + len(out) if out else 0)) + struct.pack("<I4s", len(text), b"JSON") + text
            + (struct.pack("<I4s", len(out), b"BIN\0") + bytes(out) if out else b""))


def with_clips(data, wanted):
    """The .glb with only these of its own clips, by their numbers."""
    doc, blob = split(data)
    doc["animations"] = [doc["animations"][n] for n in wanted]
    return rebuilt(doc, blob)


def parts(data):
    """The names of the parts with a body, in their order: what a game can show, hide or turn by itself, like a lid."""
    doc = document(data)
    return list(dict.fromkeys(n["name"] for n in doc.get("nodes", []) if "mesh" in n and n.get("name")))


def document(data):
    """The JSON part of a .glb."""
    magic, version, _ = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2:
        raise AssetError("Not a glTF 2 .glb file.")
    size, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise AssetError("The .glb has no JSON part first.")
    return json.loads(data[20:20 + size])


def _in_part(doc, part):
    corners = part.get("indices", part["attributes"].get("POSITION"))
    n = doc["accessors"][corners]["count"] if corners is not None else 0
    return {4: n // 3, 5: max(n - 2, 0), 6: max(n - 2, 0)}.get(part.get("mode", 4), 0)  # strips and fans; points and lines have none


def triangles(data):
    """How many triangles each part of a .glb has, one number for every mesh and material in it."""
    doc = document(data)
    return [_in_part(doc, part) for mesh in doc.get("meshes", []) for part in mesh["primitives"]]


def scene_meshes(doc):
    """Mesh index and instance count for each mesh node in the default or first scene."""
    if not doc.get("scenes"):
        yield from ((i, 1) for i in range(len(doc["meshes"])))
        return
    todo = list(doc["scenes"][doc.get("scene", 0)].get("nodes", []))
    seen = set()
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        node = doc["nodes"][n]
        if "mesh" in node:
            instances = node.get("extensions", {}).get("EXT_mesh_gpu_instancing")
            copies = doc["accessors"][next(iter(instances["attributes"].values()))]["count"] if instances else 1
            yield node["mesh"], copies
        todo.extend(node.get("children", []))


def scene_cost(doc):
    """A mesh node takes one draw per part, even when it carries several GPU instances."""
    meshes = doc["meshes"]
    each = [sum(_in_part(doc, part) for part in mesh["primitives"]) for mesh in meshes]
    draws = triangles = 0
    for i, copies in scene_meshes(doc):
        draws += len(meshes[i]["primitives"])
        triangles += each[i] * copies
    return draws, triangles


def triangles_drawn(data):
    """How many triangles an engine draws for it: a mesh that stands in it twice counts twice."""
    doc = document(data)
    each = [sum(_in_part(doc, part) for part in mesh["primitives"]) for mesh in doc.get("meshes", [])]
    return sum(each[n["mesh"]] for n in doc.get("nodes", []) if "mesh" in n)


def motion(data):
    """-> {"clips": [[name, seconds]], "mesh": whether it has a body, "joints": the bone names its skins use}, read from a .glb."""
    doc = document(data)
    accessors, nodes = doc.get("accessors", []), doc.get("nodes", [])
    clips = []
    for n, anim in enumerate(doc.get("animations", [])):
        ends = [accessors[s["input"]].get("max", [0])[0] for s in anim.get("samplers", []) if s.get("input") is not None]
        clips.append([anim.get("name") or f"clip {n + 1}", round(max(ends, default=0), 2)])
    joints = sorted({nodes[j].get("name", "") for skin in doc.get("skins", []) for j in skin.get("joints", [])} - {""})
    return {"clips": clips, "mesh": bool(doc.get("meshes")), "joints": joints}


_FACE = re.compile(r"blink|smil|eye|(?<![a-z])lids?(?![a-z])|brow|mouth|jaw|(?<![a-z])lips?(?![a-z])|viseme|vrc_v|happy|angry|(?<![a-z])(?:sad|joy|fun)(?![a-z])|sorrow|surpris|cheek|tongue", re.I)
_FACE_BONE = re.compile(r"jaw|eye_?lid|brow|mouth|(?<![a-z])lips?(?![a-z])", re.I)


def moving_face(data):
    """Whether the face of a .glb can move, by the names of its shapes and bones. None: it has shapes without names."""
    doc = document(data)
    parts = [(mesh, part) for mesh in doc.get("meshes", []) for part in mesh["primitives"] if part.get("targets")]
    names = [name for mesh, part in parts for of in (mesh, part) for name in (of.get("extras") or {}).get("targetNames", [])]
    if any(_FACE.search(str(n)) for n in names) or any(_FACE_BONE.search(j) for j in motion(data)["joints"]):
        return True
    return None if parts and not names else False


def _times(a, b):
    """Two 4x4 matrices, column by column as glTF keeps them, multiplied."""
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def _own(node):
    if "matrix" in node:
        return node["matrix"]
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    s, t = node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    turned = (1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w),
              2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y))
    return [v for c in range(3) for v in (*(turned[c * 3 + r] * s[c] for r in range(3)), 0)] + [*t, 1]


_FULL = {5120: 127, 5121: 255, 5122: 32767, 5123: 65535}  # whole numbers that stand for 0 to 1


_KIND = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
_WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _values(doc, blob, n, step=1, most=None):
    """Every step-th entry of an accessor, each a tuple. None when it is packed in a way that isn't read here."""
    a = doc["accessors"][n]
    if "bufferView" not in a or "sparse" in a or "EXT_meshopt_compression" in doc["bufferViews"][a["bufferView"]].get("extensions", {}):
        return None
    view, form = doc["bufferViews"][a["bufferView"]], f"<{_WIDE[a['type']]}{_KIND[a['componentType']]}"
    start, apart = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or struct.calcsize(form)
    full = _FULL.get(a["componentType"], 1) if a.get("normalized") else 1
    rows = (struct.unpack_from(form, blob, start + i * apart) for i in range(0, min(a["count"], most or a["count"]), step))
    return [tuple(v / full for v in row) for row in rows] if full != 1 else list(rows)


def healed(data):
    """The .glb without points that are no number: one of them is enough for a game to work out that the whole model is nowhere, and never draw it.
    Such a point takes its values from the nearest one in the file that is whole. The same bytes when nothing is wrong, or it can't be read here."""
    try:
        doc, blob = split(data)
        out, done = None, set()
        for part in (p for mesh in doc.get("meshes", []) for p in mesh["primitives"]):
            for name, n in part["attributes"].items():
                a = doc["accessors"][n]
                if n in done or a["componentType"] != 5126 or not (rows := _values(doc, blob, n)):
                    continue
                done.add(n)
                if math.isfinite(sum(map(sum, rows))):  # quick, and true for nearly every file
                    continue
                whole = [i for i, row in enumerate(rows) if all(map(math.isfinite, row))]
                if not whole or len(whole) == len(rows):
                    continue
                out = out or bytearray(blob)
                # The bones belong to the weights: weights of another point on its own bones would pull it elsewhere.
                along = [n] + ([part["attributes"][f"JOINTS_{name[8:]}"]] if name.startswith("WEIGHTS_") else [])
                for i in sorted(set(range(len(rows))) - set(whole)):
                    at = bisect.bisect(whole, i)
                    near = min(whole[max(0, at - 1):at + 1], key=lambda k: abs(k - i))
                    for which in along:
                        b = doc["accessors"][which]
                        view, size = doc["bufferViews"][b["bufferView"]], struct.calcsize(f"<{_WIDE[b['type']]}{_KIND[b['componentType']]}")
                        start, apart = view.get("byteOffset", 0) + b.get("byteOffset", 0), view.get("byteStride") or size
                        out[start + i * apart:start + i * apart + size] = out[start + near * apart:start + near * apart + size]
                if name == "POSITION" and not all(map(math.isfinite, a.get("min", []) + a.get("max", []))):
                    good = [rows[i] for i in whole]
                    a["min"], a["max"] = [min(p[k] for p in good) for k in range(3)], [max(p[k] for p in good) for k in range(3)]
        if out is None:
            return data
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        return struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(out)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(out), 0x004E4942) + bytes(out)
    except (AssetError, KeyError, IndexError, TypeError, ValueError, struct.error):
        return data


def _places(doc, own):
    """{node: where it is, seen from the pivot of the file}. own: {node: the matrix a clip gives it}."""
    nodes, places = doc.get("nodes", []), {}
    todo = [(n, None) for n in doc.get("scenes", [{}])[doc.get("scene", 0)].get("nodes", [])]
    while todo:
        n, above = todo.pop()
        mine = own.get(n) or _own(nodes[n])
        places[n] = _times(above, mine) if above else list(map(float, mine))
        todo += [(c, places[n]) for c in nodes[n].get("children", []) if c not in places]
    return places


def _apart(node):
    """Where a node rests as {translation, rotation, scale}, so a clip can change one of them. Some files give the bones they move a matrix instead."""
    if "matrix" not in node:
        return {k: v for k, v in node.items() if k in ("translation", "rotation", "scale")}
    m = node["matrix"]
    scale = [math.hypot(*m[c * 4:c * 4 + 3]) or 1 for c in range(3)]
    if m[0] * (m[5] * m[10] - m[6] * m[9]) - m[4] * (m[1] * m[10] - m[2] * m[9]) + m[8] * (m[1] * m[6] - m[2] * m[5]) < 0:  # mirrored
        scale[0] = -scale[0]
    r = [[m[c * 4 + row] / scale[c] for c in range(3)] for row in range(3)]
    # The largest of the four is worked out first, so nothing is divided by almost zero.
    four = [1 + r[0][0] - r[1][1] - r[2][2], 1 - r[0][0] + r[1][1] - r[2][2], 1 - r[0][0] - r[1][1] + r[2][2], 1 + r[0][0] + r[1][1] + r[2][2]]
    most = four.index(max(four))
    x, y, z = r[2][1] - r[1][2], r[0][2] - r[2][0], r[1][0] - r[0][1]
    xy, xz, yz = r[0][1] + r[1][0], r[0][2] + r[2][0], r[1][2] + r[2][1]
    turn = [(four[0], xy, xz, x), (xy, four[1], yz, y), (xz, yz, four[2], z), (x, y, z, four[3])][most]
    long = math.hypot(*turn)
    return {"translation": m[12:15], "rotation": [v / long for v in turn], "scale": scale}


def _first_frame(doc, blob, wanted=r"idle|stand"):
    """{node: its matrix at the start of a clip}: the one that stands, or else the first."""
    clips = doc.get("animations", [])
    if not clips:
        return {}
    clip, nodes = next((c for c in clips if re.search(wanted, c.get("name", ""), re.I)), clips[0]), {}
    for c in clip["channels"]:
        n, path, sampler = c["target"].get("node"), c["target"]["path"], clip["samplers"][c["sampler"]]
        if n is None or path not in ("translation", "rotation", "scale"):
            continue
        first = _values(doc, blob, sampler["output"], most=2)
        if first:  # a cubic one starts with a slope
            nodes.setdefault(n, _apart(doc["nodes"][n]))[path] = first[-1 if sampler.get("interpolation") == "CUBICSPLINE" else 0]
    return {n: _own(moved) for n, moved in nodes.items()}


POINTS = 1500  # of each part: enough for its size


def _skinned(doc, blob, part, skin, places, every=False):
    """Some of the points of a part that bones move, where the bones put them. None when they can't be read."""
    names = part["attributes"]
    if not {"JOINTS_0", "WEIGHTS_0"} <= set(names) or "extensions" in part and "KHR_draco_mesh_compression" in part["extensions"]:
        return None
    step = 1 if every else max(1, doc["accessors"][names["POSITION"]]["count"] // POINTS)
    points, joints, weights = (_values(doc, blob, names[k], step) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0"))
    bind = _values(doc, blob, skin["inverseBindMatrices"]) if "inverseBindMatrices" in skin else [_own({})] * len(skin["joints"])
    if None in (points, joints, weights, bind):
        return None
    moves = [_times(places[j], bind[i]) if j in places else bind[i] for i, j in enumerate(skin["joints"])]
    out = []
    for p, which, much in zip(points, joints, weights, strict=True):
        whole = sum(much) or 1
        out.append([sum(w / whole * (sum(moves[j][c * 4 + k] * p[c] for c in range(3)) + moves[j][12 + k]) for j, w in zip(which, much, strict=True) if w) for k in range(3)])
    return out


def bounds(data, moving=False):
    """How far a .glb reaches as it stands, seen from its pivot: ((lowest x, y, z), (highest x, y, z)), y up. None without a body.
    From the corners of each part, so a turned part can come out a little too big. moving: at the start of a clip, the one that stands if it has one."""
    doc, blob = split(data)
    nodes, accessors, low, high = doc.get("nodes", []), doc.get("accessors", []), [float("inf")] * 3, [float("-inf")] * 3
    places = _places(doc, _first_frame(doc, blob) if moving else {})
    for n, place in places.items():
        node = nodes[n]
        if "mesh" not in node:
            continue
        if "skin" in node:  # its bones say where it is, not its own place
            skin = doc["skins"][node["skin"]]
            place = places.get(skin["joints"][0], place)
            if "inverseBindMatrices" in skin:
                a = accessors[skin["inverseBindMatrices"]]
                view = doc["bufferViews"][a["bufferView"]]
                place = _times(place, struct.unpack_from("<16f", blob, view.get("byteOffset", 0) + a.get("byteOffset", 0)))
        for part in doc["meshes"][node["mesh"]]["primitives"]:
            if "skin" in node and (points := _skinned(doc, blob, part, doc["skins"][node["skin"]], places)):
                low, high = [min(low[k], *(p[k] for p in points)) for k in range(3)], [max(high[k], *(p[k] for p in points)) for k in range(3)]
                continue
            a = accessors[part["attributes"]["POSITION"]]
            full = _FULL.get(a["componentType"], 1) if a.get("normalized") else 1
            for corner in range(8):
                p = [a[("min", "max")[corner >> k & 1]][k] / full for k in range(3)]
                for k in range(3):
                    v = sum(place[c * 4 + k] * p[c] for c in range(3)) + place[12 + k]
                    low[k], high[k] = min(low[k], v), max(high[k], v)
    return None if low[0] > high[0] else (tuple(low), tuple(high))


_SIDE = re.compile(r"(left|right)|(?:^|[^a-z])([lr])(?=$|[^a-z])", re.I)


def facing(data):
    """'+z', '-z', '+x' or '-x': where a character with left and right bones looks. None when its bones don't tell."""
    doc, _ = split(data)
    places, sides = _places(doc, {}), {}
    for skin in doc.get("skins", []):
        for j in skin.get("joints", []):
            bone = re.sub(r"([a-z])([A-Z])", r"\1 \2", doc["nodes"][j].get("name", ""))
            if j in places and re.search(r"leg|thigh|foot|hip|arm|shoulder|hand", bone, re.I) and (m := _SIDE.search(bone)):
                sides.setdefault((m[1] or m[2])[0].lower(), []).append(places[j][12:15])
    if len(sides) < 2:
        return None
    left, right = ([sum(p[k] for p in sides[s]) / len(sides[s]) for k in (0, 2)] for s in "lr")
    x, z = left[0] - right[0], left[1] - right[1]  # to its own left; its front is a quarter turn from there
    front = {"+x": -z, "-x": z, "+z": x, "-z": -x}
    best = max(front, key=front.get)
    return best if front[best] > 1.5 * sorted(front.values())[-2] and front[best] > 0 else None


def hand(data):
    """The name of the bone of its right hand, "" when there is none that is called so."""
    doc, found = document(data), []
    for skin in doc.get("skins", []):
        for j in skin.get("joints", []):
            name = doc["nodes"][j].get("name", "")
            spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
            if re.search(r"hand|wrist", spaced, re.I) and not re.search(r"thumb|index|middle|ring|pinky|finger|ik", spaced, re.I) and (m := _SIDE.search(spaced)) and (m[1] or m[2])[0].lower() == "r":
                found.append(name)
    return min(found, key=len, default="")


def thin_end(data):
    """'+x', '-x', '+z' or '-z': where the thinner end of a long thing lies that has no bones, like the barrel of a gun; '+y' or '-y' for one that stands. None when it is not long, or both ends are alike."""
    points = [p for face in solid(data) for p in face]
    if not points or document(data).get("skins"):
        return None
    low, high = ([pick(p[k] for p in points) for k in range(3)] for pick in (min, max))
    size = [b - a for a, b in zip(low, high, strict=True)]
    long = max(range(3), key=size.__getitem__)
    others = [k for k in range(3) if k != long]
    if size[long] < 2 * max(size[k] for k in others):
        return None

    def thick(end):
        part = [p for p in points if (p[long] - low[long] if end == "-" else high[long] - p[long]) <= size[long] * 0.12]
        across = [max(p[k] for p in part) - min(p[k] for p in part) for k in others]
        return max(across[0], size[long] / 1000) * max(across[1], size[long] / 1000)
    minus, plus = thick("-"), thick("+")
    return None if max(minus, plus) < 1.8 * min(minus, plus) else ("-" if minus < plus else "+") + "xyz"[long]


def drawn_apart(data):
    """How many pieces an engine draws one by one: each part of a mesh, as often as it stands in the scene."""
    doc = document(data)
    return sum(len(doc["meshes"][n["mesh"]]["primitives"]) for n in doc.get("nodes", []) if "mesh" in n)


def materials(data):
    return list(dict.fromkeys(m["name"] for m in document(data).get("materials", []) if m.get("name")))


def weighs(data):
    """How many bytes of a .glb are pictures."""
    doc = document(data)
    return sum(doc["bufferViews"][i["bufferView"]]["byteLength"] for i in doc.get("images", []) if "bufferView" in i)


def packed_pictures(data):
    """Whether its pictures are KTX2 files, which can't be opened here."""
    return "KHR_texture_basisu" in document(data).get("extensionsUsed", [])


MANY = 15  # pieces drawn one by one


def pieces(many):
    return f"It is {many} separate pieces, each drawn by itself: fine once, slow in numbers. Merge them in code (in three.js: BufferGeometryUtils.mergeGeometries), or pick one made of fewer."


def costs(data):
    """What makes it slow to draw or hard to play, one line for each."""
    said, clips = [], motion(data)["clips"]
    if (many := drawn_apart(data)) > MANY:
        said.append(pieces(many))
    if len(clips) == 1 and clips[0][1] >= 12:
        said.append(f"All it has is one clip of {clips[0][1]:g} s, which often holds several moves one after another: watch it, then play parts of it by their time.")
    return said


MOST_DRAWN = 40000  # triangles in one drawing


def solid(data, most=None):
    """The triangles of a .glb where they stand, as [((x, y, z), (x, y, z), (x, y, z)), ...], with its first clip begun. [] when they can't be read, or there are too many."""
    doc, blob = split(data)
    places, out = _places(doc, _first_frame(doc, blob)), []
    if sum(triangles(data)) > (most or MOST_DRAWN):
        return []
    for n, place in places.items():
        node = doc["nodes"][n]
        for part in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
            if part.get("mode", 4) != 4 or "KHR_draco_mesh_compression" in part.get("extensions", {}):
                continue
            points = _skinned(doc, blob, part, doc["skins"][node["skin"]], places, True) if "skin" in node else None
            if not points and (raw := _values(doc, blob, part["attributes"]["POSITION"])):
                points = [[sum(place[c * 4 + k] * p[c] for c in range(3)) + place[12 + k] for k in range(3)] for p in raw]
            order = _values(doc, blob, part["indices"]) if "indices" in part else [(i,) for i in range(len(points or ()))]
            if points and order:
                out += [(points[order[i][0]], points[order[i + 1][0]], points[order[i + 2][0]]) for i in range(0, len(order) - 2, 3)]
    return out


def needs(data):
    """What three.js can't show of this file without more code, one line for each."""
    doc = document(data)
    used = {*doc.get("extensionsUsed", []), *(e for m in doc.get("materials", []) for e in m.get("extensions", {}))}
    said = []
    if "KHR_materials_pbrSpecularGlossiness" in used:  # materials.mended could not change it
        said.append("Its materials are of an old kind (KHR_materials_pbrSpecularGlossiness) that three.js no longer reads: it loads without its colors and pictures, unless the game puts them on in code. Another model is less work.")
    metal = [m.get("name") or f"material {n}" for n, m in enumerate(doc.get("materials", []), 1) if "KHR_materials_unlit" not in m.get("extensions", {})
             and "metallicRoughnessTexture" not in (have := m.get("pbrMetallicRoughness", {})) and have.get("metallicFactor", 1) >= 0.5 and "KHR_materials_pbrSpecularGlossiness" not in m.get("extensions", {})]
    if metal:
        said.append(f"It has metal ({', '.join(metal[:4])}{', ...' if len(metal) > 4 else ''}), which three.js draws nearly black when it has nothing to mirror: give the scene an environment "
                    "(RoomEnvironment with PMREMGenerator is enough), or set metalness = 0 where it shouldn't be metal.")
    if "KHR_materials_transmission" in used:
        said.append("It has real glass (KHR_materials_transmission): while it is in view, three.js draws the whole scene twice. For a game, set transmission = 0, transparent = true and opacity = 0.3 on that material.")
    for name, tool in {"KHR_draco_mesh_compression": "DRACOLoader", "EXT_meshopt_compression": "MeshoptDecoder", "KHR_texture_basisu": "KTX2Loader"}.items():
        if name in used:
            said.append(f"It is packed with {name}: in three.js, give GLTFLoader its {tool}.")
    return said
