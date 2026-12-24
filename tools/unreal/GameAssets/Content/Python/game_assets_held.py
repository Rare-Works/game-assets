"""What a character holds or wears often hangs on a bone as a mesh of its own. Unreal leaves such a mesh out of the character.
Here it becomes part of the skin, moved by that one bone, so it comes in with the character and follows its moves."""
import json
import math
import struct

ONE = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]  # matrices are column by column, as in glTF


def times(a, b):
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def back(m):
    """The matrix that undoes this one, for turns, sizes and moves."""
    a, b, c, d, e, f, g, h, i = m[0], m[4], m[8], m[1], m[5], m[9], m[2], m[6], m[10]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if not det:
        raise ValueError("flat")
    n = [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det, (f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det, (d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]
    x, y, z = m[12:15]
    return [n[0], n[3], n[6], 0, n[1], n[4], n[7], 0, n[2], n[5], n[8], 0, *(-(n[r * 3] * x + n[r * 3 + 1] * y + n[r * 3 + 2] * z) for r in range(3)), 1]


def local(node):
    if "matrix" in node:
        return node["matrix"]
    (x, y, z, w), s, t = node.get("rotation", (0, 0, 0, 1)), node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    turn = ((1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)), (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)), (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)))
    return [*(v * s[0] for v in turn[0]), 0, *(v * s[1] for v in turn[1]), 0, *(v * s[2] for v in turn[2]), 0, *t, 1]


def held(data):
    """The glb with everything held made part of the skin. The same bytes when there is nothing to do, or when it is packed in a way this can't read."""
    if data[:4] != b"glTF":
        return data
    size = struct.unpack_from("<I", data, 12)[0]
    scene, body = json.loads(data[20:20 + size]), bytearray(data[28 + size:28 + size + struct.unpack_from("<I", data, 20 + size)[0]] if len(data) > 28 + size else b"")
    try:
        return _join(scene, body) if _hold(scene, body) else data
    except (KeyError, IndexError, TypeError, AttributeError, ValueError, struct.error):
        return data


def _hold(scene, body):
    nodes, skins = scene.get("nodes", []), scene.get("skins", [])
    parent = {child: n for n, node in enumerate(nodes) for child in node.get("children", [])}
    bones = {joint: (s, n) for s, skin in reversed(list(enumerate(skins))) for n, joint in enumerate(skin["joints"])}
    worn = {}  # skin: a node that shows a mesh with it
    for n, node in enumerate(nodes):
        if "mesh" in node and "skin" in node:
            worn.setdefault(node["skin"], n)

    def numbers(accessor, parts):
        a = scene["accessors"][accessor]
        if a["componentType"] != 5126 or "sparse" in a:
            raise ValueError("packed")
        view = scene["bufferViews"][a["bufferView"]]
        if view.get("buffer", 0) or "extensions" in view:
            raise ValueError("packed")
        start, step = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or parts * 4
        return [struct.unpack_from(f"<{parts}f", body, start + i * step) for i in range(a["count"])]

    def keep(rows, code, kind, part, **more):
        while len(body) % 4:
            body.append(0)
        start = len(body)
        for row in rows:
            body.extend(struct.pack(code, *row))
        scene["bufferViews"].append({"buffer": 0, "byteOffset": start, "byteLength": len(body) - start})
        scene["accessors"].append({"bufferView": len(scene["bufferViews"]) - 1, "componentType": part, "count": len(rows), "type": kind, **more})
        return len(scene["accessors"]) - 1

    new = []
    for n, node in enumerate(nodes):
        if "mesh" not in node or "skin" in node:
            continue
        way, bone, seen = ONE, n, set()
        while bone is not None and bone not in bones:
            if bone in seen:
                raise ValueError("a ring")  # a broken file: it would go round for ever
            seen.add(bone)
            way, bone = times(local(nodes[bone]), way), parent.get(bone)
        if bone is None or bones[bone][0] not in worn:
            continue
        s, joint = bones[bone]
        rest = numbers(skins[s]["inverseBindMatrices"], 16)[joint] if "inverseBindMatrices" in skins[s] else ONE
        there = times(back(rest), way)
        flat = back(there)  # its rows turn normals
        mesh = json.loads(json.dumps(scene["meshes"][node["mesh"]]))
        for piece in mesh["primitives"]:
            if "extensions" in piece and any("compression" in e for e in piece["extensions"]):
                raise ValueError("packed")
            has = piece["attributes"]
            spots = [tuple(there[r] * x + there[4 + r] * y + there[8 + r] * z + there[12 + r] for r in range(3)) for x, y, z in numbers(has["POSITION"], 3)]
            has["POSITION"] = keep(spots, "<3f", "VEC3", 5126, min=[min(p[a] for p in spots) for a in range(3)], max=[max(p[a] for p in spots) for a in range(3)])
            if "NORMAL" in has:
                turned = [tuple(flat[r * 4] * x + flat[r * 4 + 1] * y + flat[r * 4 + 2] * z for r in range(3)) for x, y, z in numbers(has["NORMAL"], 3)]
                has["NORMAL"] = keep([tuple(v / (math.hypot(*row) or 1) for v in row) for row in turned], "<3f", "VEC3", 5126)
            has.pop("TANGENT", None)  # made anew from the normals
            piece.pop("targets", None)
            has["JOINTS_0"] = keep([(joint, 0, 0, 0)] * len(spots), "<4H", "VEC4", 5123)
            has["WEIGHTS_0"] = keep([(1, 0, 0, 0)] * len(spots), "<4f", "VEC4", 5126)
        mesh.pop("weights", None)
        new.append((n, s, mesh))
    for n, s, mesh in new:
        scene["meshes"].append(mesh)
        nodes.append({"name": nodes[n].get("name", "held"), "mesh": len(scene["meshes"]) - 1, "skin": s})
        del nodes[n]["mesh"]
        beside = parent.get(worn[s])
        (nodes[beside]["children"] if beside is not None else scene["scenes"][scene.get("scene", 0)]["nodes"]).append(len(nodes) - 1)
    return bool(new)


def _join(scene, body):
    while len(body) % 4:
        body.append(0)
    scene["buffers"][0]["byteLength"] = len(body)
    text = json.dumps(scene, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(body), len(text), 0x4E4F534A) + text + struct.pack("<II", len(body), 0x004E4942) + bytes(body)
