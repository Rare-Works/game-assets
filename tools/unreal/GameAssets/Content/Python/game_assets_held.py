"""Makes a glb over for Unreal, which reads some characters in another way than other engines do.
What a character holds or wears often hangs on a bone as a mesh of its own. Unreal leaves such a mesh out of the character.
Here it becomes part of the skin, moved by that one bone, so it comes in with the character and follows its moves."""
import collections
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
    """The glb with everything held made part of the skin, all skins made at one size, and no bone resting squashed.
    The same bytes when there is nothing to do, or when it is packed in a way this can't read."""
    if data[:4] != b"glTF":
        return data
    size = struct.unpack_from("<I", data, 12)[0]
    scene, body = json.loads(data[20:20 + size]), bytearray(data[28 + size:28 + size + struct.unpack_from("<I", data, 20 + size)[0]] if len(data) > 28 + size else b"")
    done = False
    for step in (_true_size, _one_size, _at_rest, _hold):
        before = json.dumps(scene), bytes(body)
        try:
            done = step(scene, body) or done
        except (KeyError, IndexError, TypeError, AttributeError, ValueError, ZeroDivisionError, struct.error):
            scene, body = json.loads(before[0]), bytearray(before[1])  # what this one can't read, the others may
    return _join(scene, body) if done else data


def _moved(scene, body, piece, there):
    """Puts one piece of a mesh somewhere else for good."""
    if any("compression" in e for e in piece.get("extensions", {})):
        raise ValueError("packed")
    flat, has = back(there), piece["attributes"]  # the rows of flat turn normals
    spots = [tuple(there[r] * x + there[4 + r] * y + there[8 + r] * z + there[12 + r] for r in range(3)) for x, y, z in _numbers(scene, body, has["POSITION"], 3)]
    has["POSITION"] = _keep(scene, body, spots, "<3f", "VEC3", 5126, min=[min(p[a] for p in spots) for a in range(3)], max=[max(p[a] for p in spots) for a in range(3)])
    if "NORMAL" in has:
        turned = [tuple(flat[r * 4] * x + flat[r * 4 + 1] * y + flat[r * 4 + 2] * z for r in range(3)) for x, y, z in _numbers(scene, body, has["NORMAL"], 3)]
        has["NORMAL"] = _keep(scene, body, [tuple(v / (math.hypot(*row) or 1) for v in row) for row in turned], "<3f", "VEC3", 5126)
    for shape in piece.get("targets", []):  # a smile, a blink: how far each corner moves
        shape.pop("TANGENT", None)
        ways = [tuple(there[r] * x + there[4 + r] * y + there[8 + r] * z for r in range(3)) for x, y, z in _numbers(scene, body, shape["POSITION"], 3)] if "POSITION" in shape else []
        if ways:
            shape["POSITION"] = _keep(scene, body, ways, "<3f", "VEC3", 5126, min=[min(p[a] for p in ways) for a in range(3)], max=[max(p[a] for p in ways) for a in range(3)])
        if "NORMAL" in shape and "NORMAL" in has:
            much = [1 / (math.hypot(*row) or 1) for row in turned]
            shape["NORMAL"] = _keep(scene, body, [tuple((flat[r * 4] * x + flat[r * 4 + 1] * y + flat[r * 4 + 2] * z) * m for r in range(3)) for (x, y, z), m in zip(_numbers(scene, body, shape["NORMAL"], 3), much)], "<3f", "VEC3", 5126)
    has.pop("TANGENT", None)  # made anew from the normals
    return spots


def _binds(scene, body, skin):
    """{bone: where it was when the skin was made, undone}"""
    joints = skin["joints"]
    return dict(zip(joints, _numbers(scene, body, skin["inverseBindMatrices"], 16) if "inverseBindMatrices" in skin else [ONE] * len(joints)))


def _true_size(scene, body):
    """A skin can be made at another size than its bones have. Unreal goes by the bones, and the character comes in many times too big or too small."""
    nodes, done = scene["nodes"], False
    parent = {child: n for n, node in enumerate(nodes) for child in node.get("children", [])}
    for s, skin in enumerate(scene.get("skins", [])):
        binds, stands = _binds(scene, body, skin), {}

        def stand(bone):
            """Where a bone rests, seen from what the skeleton hangs on."""
            if bone not in stands:
                stands[bone] = times(stand(parent[bone]), local(nodes[bone])) if parent.get(bone) in binds else local(nodes[bone])
            return stands[bone]

        def above(bone):
            return 1 + above(parent[bone]) if parent.get(bone) in binds else 0

        def own(bone):
            m = local(nodes[bone])
            return max(abs(math.log(max(math.hypot(*m[k * 4:k * 4 + 3]), 1e-9))) for k in range(3))
        each = {bone: [math.hypot(*m[k * 4:k * 4 + 3]) for k in range(3)] for bone in binds for m in [times(stand(bone), binds[bone])]}
        moves = _in_use(scene, body, s)
        if not moves:
            continue  # nothing wears this skin
        # The size most of the skin has: a small character can have more squashed bones than others.
        sizes, seen, middle = sorted((v, much) for bone, much in moves.items() for v in each[bone]), 0, []
        half = sum(moves.values()) * 3 / 2
        for v, much in sizes:
            if seen <= half <= seen + much:
                middle.append(v)
            seen += much
        # As much of two sizes: the bone nearest the top decides, then a size that is right already, then the bone that isn't squashed or stretched itself.
        size = min(middle, key=lambda v: min((above(bone), not 0.98 < v < 1.02, own(bone)) for bone in moves if any(abs(w - v) <= v * 0.02 for w in each[bone])))
        if 0.98 < size < 1.02 or size < 1e-6:
            continue
        grow, shrink = ([v, 0, 0, 0, 0, v, 0, 0, 0, 0, v, 0, 0, 0, 0, 1] for v in (size, 1 / size))
        for node in nodes:
            if node.get("skin") == s and "mesh" in node:
                mesh = json.loads(json.dumps(scene["meshes"][node["mesh"]]))
                for piece in mesh["primitives"]:
                    _moved(scene, body, piece, grow)
                scene["meshes"].append(mesh)
                node["mesh"] = len(scene["meshes"]) - 1
        # A bone that moves no part of the skin, like the extra one some files have on top, can have its real size already.
        fits = {bone for bone in each if bone not in moves and all(0.98 < v < 1.02 for v in each[bone])}
        skin["inverseBindMatrices"], done = _keep(scene, body, [binds[bone] if bone in fits else times(binds[bone], shrink) for bone in skin["joints"]], "<16f", "MAT4", 5126), True
    return done


def _in_use(scene, body, skin):
    """{bone: how many corners of this skin it moves}, without those that move none"""
    found = collections.Counter()
    for node in scene["nodes"]:
        if node.get("skin") == skin and "mesh" in node:
            for piece in scene["meshes"][node["mesh"]]["primitives"]:
                for n in range(2):
                    if f"JOINTS_{n}" in piece["attributes"]:
                        weights = piece["attributes"][f"WEIGHTS_{n}"]
                        weights = _numbers(scene, body, weights, 4) if scene["accessors"][weights]["componentType"] == 5126 else _joints(scene, body, weights)
                        found.update(j for row, much in zip(_joints(scene, body, piece["attributes"][f"JOINTS_{n}"]), weights) for j, w in zip(row, much) if w)
    return {scene["skins"][skin]["joints"][j]: much for j, much in found.items()}


def _one_size(scene, body):
    """Two skins on the same bones can be made at different sizes. Unreal goes by the first, so the others are made over to fit it."""
    skins, done = scene.get("skins", []), False
    worn = sorted({node["skin"] for node in scene["nodes"] if "skin" in node and "mesh" in node})
    if len(worn) < 2:
        return False
    first = _binds(scene, body, skins[worn[0]])
    for s in worn[1:]:
        skin = skins[s]
        mine = _binds(scene, body, skin)
        if not set(mine) <= set(first):
            continue
        ways = [times(back(first[bone]), mine[bone]) for bone in mine]
        size = max(map(abs, ways[0][:12]))
        if any(abs(a - b) > 0.01 * (size if i < 12 else max(size, *map(abs, ways[0][12:15]))) for way in ways for i, (a, b) in enumerate(zip(way, ways[0]))) or all(abs(a - b) < 1e-3 for a, b in zip(ways[0], ONE)):
            continue  # not one move for all of it, or already the same
        number = [skins[worn[0]]["joints"].index(bone) for bone in skin["joints"]]
        for node in scene["nodes"]:
            if node.get("skin") != s or "mesh" not in node:
                continue
            mesh = json.loads(json.dumps(scene["meshes"][node["mesh"]]))
            for piece in mesh["primitives"]:
                has = piece["attributes"]
                if "JOINTS_1" in has:
                    raise ValueError("packed")
                _moved(scene, body, piece, ways[0])
                if number != list(range(len(number))):
                    has["JOINTS_0"] = _keep(scene, body, [tuple(number[j] for j in row) for row in _joints(scene, body, has["JOINTS_0"])], "<4H", "VEC4", 5123)
            scene["meshes"].append(mesh)
            node["mesh"], node["skin"], done = len(scene["meshes"]) - 1, worn[0], True
    return done


def _joints(scene, body, accessor):
    a = scene["accessors"][accessor]
    view = scene["bufferViews"][a["bufferView"]]
    code = {5121: "<4B", 5123: "<4H"}[a["componentType"]]
    if view.get("buffer", 0) or "extensions" in view or "sparse" in a:
        raise ValueError("packed")
    start, step = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or struct.calcsize(code)
    return [struct.unpack_from(code, body, start + i * step) for i in range(a["count"])]


def _at_rest(scene, body):
    """A bone can rest squashed, like an eye saved in the middle of a blink. Unreal takes how it rests for how the skin was made, and stretches it many times over.
    It gets the size it was made with, and the clips that say nothing about its size keep the squashed one."""
    nodes, done = scene.get("nodes", []), False
    parent = {child: n for n, node in enumerate(nodes) for child in node.get("children", [])}
    for skin in scene.get("skins", []):
        binds = _binds(scene, body, skin)
        for bone in binds:
            node, over = nodes[bone], parent.get(bone)
            if over not in binds or "matrix" in node:
                continue
            made = times(binds[over], back(binds[bone]))
            made = [math.hypot(*made[k * 4:k * 4 + 3]) for k in range(3)]
            rests = node.get("scale", [1, 1, 1])
            if all(2 / 3 < abs(r) / m < 1.5 for r, m in zip(rests, made)) or any(r < 0 for r in rests):
                continue
            for clip in scene.get("animations", []):
                if not any(ch["target"].get("node") == bone and ch["target"]["path"] == "scale" for ch in clip["channels"]):
                    clip["samplers"].append({"input": _keep(scene, body, [(0,)], "<f", "SCALAR", 5126, min=[0], max=[0]), "output": _keep(scene, body, [rests], "<3f", "VEC3", 5126)})
                    clip["channels"].append({"sampler": len(clip["samplers"]) - 1, "target": {"node": bone, "path": "scale"}})
            node["scale"], done = made, True
    return done


def _numbers(scene, body, accessor, parts):
    a = scene["accessors"][accessor]
    if a["componentType"] != 5126:
        raise ValueError("packed")

    def read(part, code, count):
        view = scene["bufferViews"][part["bufferView"]]
        if view.get("buffer", 0) or "extensions" in view:
            raise ValueError("packed")
        start, step = view.get("byteOffset", 0) + part.get("byteOffset", 0), view.get("byteStride") or struct.calcsize(code)
        return [struct.unpack_from(code, body, start + i * step) for i in range(count)]
    code = f"<{parts}f"
    rows = read(a, code, a["count"]) if "bufferView" in a else [(0.0,) * parts] * a["count"]
    if few := a.get("sparse"):  # only the rows that differ are written down, as is usual for a smile or a blink
        spots = read(few["indices"], {5121: "<B", 5123: "<H", 5125: "<I"}[few["indices"]["componentType"]], few["count"])
        for (spot,), row in zip(spots, read(few["values"], code, few["count"])):
            rows[spot] = row
    return rows


def _keep(scene, body, rows, code, kind, part, **more):
    while len(body) % 4:
        body.append(0)
    start = len(body)
    for row in rows:
        body.extend(struct.pack(code, *row))
    scene["bufferViews"].append({"buffer": 0, "byteOffset": start, "byteLength": len(body) - start})
    scene["accessors"].append({"bufferView": len(scene["bufferViews"]) - 1, "componentType": part, "count": len(rows), "type": kind, **more})
    return len(scene["accessors"]) - 1


def _hold(scene, body):
    nodes, skins = scene.get("nodes", []), scene.get("skins", [])
    parent = {child: n for n, node in enumerate(nodes) for child in node.get("children", [])}
    bones = {joint: (s, n) for s, skin in reversed(list(enumerate(skins))) for n, joint in enumerate(skin["joints"])}
    worn = {}  # skin: a node that shows a mesh with it
    for n, node in enumerate(nodes):
        if "mesh" in node and "skin" in node:
            worn.setdefault(node["skin"], n)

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
        rest = _numbers(scene, body, skins[s]["inverseBindMatrices"], 16)[joint] if "inverseBindMatrices" in skins[s] else ONE
        there = times(back(rest), way)
        mesh = json.loads(json.dumps(scene["meshes"][node["mesh"]]))
        for piece in mesh["primitives"]:
            piece.pop("targets", None)
            spots, has = _moved(scene, body, piece, there), piece["attributes"]
            has["JOINTS_0"] = _keep(scene, body, [(joint, 0, 0, 0)] * len(spots), "<4H", "VEC4", 5123)
            has["WEIGHTS_0"] = _keep(scene, body, [(1, 0, 0, 0)] * len(spots), "<4f", "VEC4", 5126)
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
