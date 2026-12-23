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
