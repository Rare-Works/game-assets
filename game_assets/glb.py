"""Packs a .gltf and the files it points at into one .glb, so a model is always one file at one path."""
import base64
import json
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


def triangles(data):
    """How many triangles each part of a .glb has, one number for every mesh and material in it."""
    doc = document(data)
    counts = []
    for mesh in doc.get("meshes", []):
        for part in mesh["primitives"]:
            corners = part.get("indices", part["attributes"].get("POSITION"))
            n = doc["accessors"][corners]["count"] if corners is not None else 0
            counts.append({4: n // 3, 5: max(n - 2, 0), 6: max(n - 2, 0)}.get(part.get("mode", 4), 0))  # strips and fans; points and lines have none
    return counts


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


def bounds(data):
    """How far a .glb reaches as it stands, seen from its pivot: ((lowest x, y, z), (highest x, y, z)), y up. None without a body.
    From the corners of each part, so a turned part can come out a little too big."""
    doc, blob = split(data)
    nodes, accessors, low, high = doc.get("nodes", []), doc.get("accessors", []), [float("inf")] * 3, [float("-inf")] * 3
    places, todo = {}, [(n, None) for n in doc.get("scenes", [{}])[doc.get("scene", 0)].get("nodes", [])]
    while todo:
        n, above = todo.pop()
        places[n] = _times(above, _own(nodes[n])) if above else list(map(float, _own(nodes[n])))
        todo += [(c, places[n]) for c in nodes[n].get("children", []) if c not in places]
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
            a = accessors[part["attributes"]["POSITION"]]
            full = _FULL.get(a["componentType"], 1) if a.get("normalized") else 1
            for corner in range(8):
                p = [a[("min", "max")[corner >> k & 1]][k] / full for k in range(3)]
                for k in range(3):
                    v = sum(place[c * 4 + k] * p[c] for c in range(3)) + place[12 + k]
                    low[k], high[k] = min(low[k], v), max(high[k], v)
    return None if low[0] > high[0] else (tuple(low), tuple(high))
