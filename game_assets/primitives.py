"""Combine compatible triangle primitives after their materials share an atlas."""
import math
import struct
from collections import Counter
from itertools import batched

from . import AssetError, glb

_COMPONENT = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def draws(doc):
    """One draw per primitive per mesh instance in the default (or first) scene, before engine batching or extra passes."""
    counts = [len(mesh["primitives"]) for mesh in doc["meshes"]]
    if not doc.get("scenes"):
        return sum(counts)
    todo = list(doc["scenes"][doc.get("scene", 0)].get("nodes", []))
    seen, total = set(), 0
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        node = doc["nodes"][n]
        if "mesh" in node:
            total += counts[node["mesh"]]
        todo.extend(node.get("children", []))
    return total


def _appearance(material):
    """Treat omitted glTF defaults like explicit ones, without changing the material kept in the file."""
    key = {"alphaMode": "OPAQUE", "doubleSided": False, "emissiveFactor": [0, 0, 0]} | material
    key.pop("name", None)
    if "normalTexture" in key:
        key["normalTexture"] = {"scale": 1} | key["normalTexture"]
    if "occlusionTexture" in key:
        key["occlusionTexture"] = {"strength": 1} | key["occlusionTexture"]
    if key["alphaMode"] == "MASK":
        key.setdefault("alphaCutoff", 0.5)
    key["pbrMetallicRoughness"] = {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 1, "roughnessFactor": 1} | key["pbrMetallicRoughness"]
    return key


def _materials(doc, packed):
    """Only atlas materials can become duplicates. Keep the first name and compare all rendering properties."""
    materials, same, remap = [], [], {}
    for i, material in enumerate(doc["materials"]):
        if i in packed:
            key = _appearance(material)
            try:
                remap[i] = same.index(key)
                continue
            except ValueError:
                pass
        else:
            key = None
        remap[i] = len(materials)
        materials.append(material)
        same.append(key)
    doc["materials"] = materials
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            if "material" in part:
                part["material"] = remap[part["material"]]
    return {remap[i] for i in packed}


def _layout(doc, part, packed):
    """Do not reorder blended surfaces, join strips or drop primitive-specific metadata."""
    material = part.get("material")
    if material not in packed or part.get("mode", 4) != 4 or "extras" in part or "extensions" in part:
        return None
    if doc["materials"][material].get("alphaMode") == "BLEND":
        return None
    fields = []
    for name, number in sorted(part["attributes"].items()):
        a = doc["accessors"][number]
        if "bufferView" not in a or any(k in a for k in ("sparse", "extras", "extensions")) or a["type"] not in _WIDTH:
            return None
        fields.append((name, a["type"], a["componentType"], a.get("normalized", False)))
    corners = doc["accessors"][part["attributes"]["POSITION"]]["count"]
    if "indices" in part:
        a = doc["accessors"][part["indices"]]
        if "bufferView" not in a or any(k in a for k in ("sparse", "extras", "extensions")):
            return None
        if a["type"] != "SCALAR" or a["componentType"] not in (5121, 5123, 5125):
            raise AssetError("The model needs unsigned triangle indices.")
        corners = a["count"]
    if corners <= 0 or corners % 3:
        raise AssetError("The model contains an incomplete triangle.")
    return material, tuple(fields)


def _rows(doc, data, a, size):
    """Read only this attribute's bytes, including when several attributes share a vertex buffer."""
    view = doc["bufferViews"][a["bufferView"]]
    step = view.get("byteStride", size)
    offset = a.get("byteOffset", 0)
    start = view.get("byteOffset", 0)
    end = offset + (a["count"] - 1) * step + size
    if min(start, offset) < 0 or step < size or a["count"] < 1 or end > view["byteLength"] or start + end > len(data):
        raise AssetError("A model attribute lies outside its buffer view.")
    for i in range(start + offset, start + end, step):
        yield data[i:i + size]


def _append(doc, data, raw, spec, stride=None):
    data.extend(b"\0" * (-len(data) % 4))
    view = {"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": 34962 if stride else 34963}
    if stride and stride != _WIDTH[spec["type"]] * _COMPONENT[spec["componentType"]]:
        view["byteStride"] = stride
    data.extend(raw)
    doc["accessors"].append(spec | {"bufferView": len(doc["bufferViews"])})
    doc["bufferViews"].append(view)
    return len(doc["accessors"]) - 1


def _cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


class _Transform:
    """Bake a column-major world matrix into positions and tangent frames."""
    def __init__(self, matrix):
        self.offset = matrix[12:15]
        a, b, c = self.axes = matrix[:3], matrix[4:7], matrix[8:11]
        self.cofactors = _cross(b, c), _cross(c, a), _cross(a, b)
        self.det = sum(x*y for x, y in zip(a, self.cofactors[0], strict=True))
        self.mirrored = self.det < 0

    def apply(self, name, row):
        x, y, z = struct.unpack_from("<3f", row)
        a, b, c = self.cofactors if name == "NORMAL" else self.axes
        v = [x*a[i] + y*b[i] + z*c[i] for i in range(3)]
        if name == "POSITION":
            return struct.pack("<3f", *(v[i] + self.offset[i] for i in range(3)))
        length = math.hypot(*v)
        if not length or not math.isfinite(length):
            raise AssetError("A normal or tangent cannot be transformed safely.")
        if name == "NORMAL":
            # The inverse transpose is the cofactor matrix divided by the determinant.
            # Normalization cancels its magnitude, but a reflection still needs its sign.
            length = math.copysign(length, self.det)
            return struct.pack("<3f", *(n / length for n in v))
        w, = struct.unpack_from("<f", row, 12)
        return struct.pack("<4f", *(n / length for n in v), -w if self.mirrored else w)


def _join(doc, data, parts, transforms=None):
    """Concatenate vertex streams and offset indices. Only cross-mesh joins change vertex space."""
    attrs = [p["attributes"] for p in parts]
    counts = [doc["accessors"][a["POSITION"]]["count"] for a in attrs]
    joined = {"material": parts[0]["material"], "attributes": {}}
    indexed = any("indices" in p for p in parts) or (transforms and any(t.mirrored for t in transforms))
    for name in attrs[0]:
        sources = [doc["accessors"][a[name]] for a in attrs]
        first = sources[0]
        size = _WIDTH[first["type"]] * _COMPONENT[first["componentType"]]
        stride = (size + 3) & ~3
        padding = bytes(stride - size)
        raw = bytearray()
        bake = transforms and name in ("POSITION", "NORMAL", "TANGENT")
        for index, (a, count) in enumerate(zip(sources, counts, strict=True)):
            if a["count"] != count:
                raise AssetError("The vertex attributes have different counts.")
            for row in _rows(doc, data, a, size):
                raw.extend(transforms[index].apply(name, row) if bake else row)
                raw.extend(padding)
        spec = {k: first[k] for k in ("componentType", "type", "normalized") if k in first}
        spec["count"] = sum(counts)
        if name == "POSITION" and bake:
            # Bounds must match the rounded float32 vertices, including after rotations.
            low, high = [math.inf] * 3, [-math.inf] * 3
            for point in struct.iter_unpack("<3f", raw):
                for i, value in enumerate(point):
                    if not math.isfinite(value):
                        raise AssetError("A transformed vertex is outside the supported range.")
                    low[i], high[i] = min(low[i], value), max(high[i], value)
            spec.update(min=low, max=high)
        elif name == "POSITION":
            for key, op in (("min", min), ("max", max)):
                spec[key] = [op(a[key][axis] for a in sources) for axis in range(3)]
        joined["attributes"][name] = _append(doc, data, raw, spec, stride)

    if indexed:
        # The largest unsigned value of each index type is reserved for primitive restart.
        kind, form = (5123, "<H") if sum(counts) <= 65535 else (5125, "<I")
        pack = struct.Struct(form)
        raw, base = bytearray(), 0
        for index, (part, count) in enumerate(zip(parts, counts, strict=True)):
            if "indices" in part:
                a = doc["accessors"][part["indices"]]
                size = _COMPONENT[a["componentType"]]
                indices = (int.from_bytes(row, "little") for row in _rows(doc, data, a, size))
            else:
                indices = range(count)
            if transforms and transforms[index].mirrored:
                # The new root has a positive determinant, so reverse each reflected triangle.
                indices = (i for a, b, c in batched(indices, 3) for i in (a, c, b))
            for i in indices:
                if i >= count:
                    raise AssetError("A triangle refers to a vertex outside its primitive.")
                raw.extend(pack.pack(base + i))
            base += count
        joined["indices"] = _append(doc, data, raw, {"type": "SCALAR", "componentType": kind, "count": len(raw) // pack.size})
    return joined


def _groups(doc, packed):
    """Find matching primitives on independent meshes in one scene, without copying vertices."""
    if len(doc["meshes"]) < 2 or len(doc.get("scenes", [])) != 1:
        return []
    uses = Counter(node["mesh"] for node in doc.get("nodes", []) if "mesh" in node)
    groups = {}
    for n, matrix in sorted(glb._places(doc, {}).items()):
        node = doc["nodes"][n]
        index = node.get("mesh")
        if index is None or uses[index] != 1 or "extras" in node or "extensions" in node:
            continue
        mesh = doc["meshes"][index]
        if "extras" in mesh or "extensions" in mesh or "weights" in mesh:
            continue
        frame = _Transform(matrix)
        if not frame.det or not math.isfinite(frame.det) or not all(map(math.isfinite, matrix)):
            continue
        # Keep a mixed mesh intact if it contains a draw-order barrier or custom vertex data.
        parts = mesh["primitives"]
        keys = [_layout(doc, p, packed) for p in parts]
        if None in keys or any(not _can_bake(p, doc) for p in parts):
            continue
        for key, part in zip(keys, parts, strict=True):
            groups.setdefault(key, []).append((part, frame))
    return [group for group in groups.values() if len(group) > 1]


def _can_bake(part, doc):
    for name, number in part["attributes"].items():
        if name.startswith(("TEXCOORD_", "COLOR_")):
            continue
        a = doc["accessors"][number]
        if name not in ("POSITION", "NORMAL", "TANGENT") or a["componentType"] != 5126:
            return False
        if a["type"] != ("VEC4" if name == "TANGENT" else "VEC3"):
            return False
    return True


def _across(doc, data, groups):
    """Move only matched triangles to an identity root. Keep the node tree for children and cameras."""
    joined, moved = [], set()
    for group in groups:
        parts, transforms = zip(*group, strict=True)
        joined.append(_join(doc, data, parts, transforms))
        moved.update(id(part) for part in parts)
    remaining, remap = [], {}
    for i, mesh in enumerate(doc["meshes"]):
        mesh["primitives"] = [p for p in mesh["primitives"] if id(p) not in moved]
        if mesh["primitives"]:
            remap[i] = len(remaining)
            remaining.append(mesh)
    # Drop only newly empty, unnamed leaves. Retain anchors, cameras and parents.
    nodes, kept = [], {}
    for i, node in enumerate(doc["nodes"]):
        if "mesh" in node:
            old = node.pop("mesh")
            if old in remap:
                node["mesh"] = remap[old]
            elif node.keys() <= {"matrix", "translation", "rotation", "scale"}:
                continue
        kept[i] = len(nodes)
        nodes.append(node)
    for node in nodes:
        if "children" in node:
            children = [kept[i] for i in node.pop("children") if i in kept]
            if children:
                node["children"] = children
    scene = doc["scenes"][0]
    scene["nodes"] = [kept[i] for i in scene["nodes"] if i in kept] + [len(nodes)]
    doc["nodes"] = nodes + [{"mesh": len(remaining)}]
    doc["meshes"] = remaining + [{"primitives": joined}]


def merge(doc, data, packed, join_meshes=False):
    """Join within meshes first. Estimate the additional saving before optionally baking transforms."""
    packed = _materials(doc, packed)
    for mesh in doc["meshes"]:
        groups, section = {}, 0
        for i, part in enumerate(mesh["primitives"]):
            key = _layout(doc, part, packed)
            if key is None:
                # A blended or otherwise unmergeable primitive stays between its original neighbors.
                groups[i] = [part]
                section += 1
            else:
                groups.setdefault((section, key), []).append(part)
        mesh["primitives"] = [parts[0] if len(parts) == 1 else _join(doc, data, parts) for parts in groups.values()]
    candidates = _groups(doc, packed)
    if join_meshes and candidates:
        _across(doc, data, candidates)
    return sum(len(group) - 1 for group in candidates)
