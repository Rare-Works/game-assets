"""Combine compatible triangle primitives after their materials share an atlas."""
import struct

from . import AssetError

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


def _join(doc, data, parts):
    """Concatenate each vertex stream and offset indices into the new stream. No welding or rounding."""
    attrs = [p["attributes"] for p in parts]
    counts = [doc["accessors"][a["POSITION"]]["count"] for a in attrs]
    joined = {"material": parts[0]["material"], "attributes": {}}
    indexed = any("indices" in p for p in parts)
    for name in attrs[0]:
        sources = [doc["accessors"][a[name]] for a in attrs]
        first = sources[0]
        size = _WIDTH[first["type"]] * _COMPONENT[first["componentType"]]
        stride = (size + 3) & ~3
        padding = bytes(stride - size)
        raw = bytearray()
        for a, count in zip(sources, counts, strict=True):
            if a["count"] != count:
                raise AssetError("The vertex attributes have different counts.")
            for row in _rows(doc, data, a, size):
                raw.extend(row)
                raw.extend(padding)
        spec = {k: first[k] for k in ("componentType", "type", "normalized") if k in first}
        spec["count"] = sum(counts)
        if name == "POSITION":
            for key, op in (("min", min), ("max", max)):
                spec[key] = [op(a[key][axis] for a in sources) for axis in range(3)]
        joined["attributes"][name] = _append(doc, data, raw, spec, stride)

    if indexed:
        # The largest unsigned value of each index type is reserved for primitive restart.
        kind, form = (5123, "<H") if sum(counts) <= 65535 else (5125, "<I")
        pack = struct.Struct(form)
        raw, base = bytearray(), 0
        for part, count in zip(parts, counts, strict=True):
            if "indices" in part:
                a = doc["accessors"][part["indices"]]
                size = _COMPONENT[a["componentType"]]
                indices = (int.from_bytes(row, "little") for row in _rows(doc, data, a, size))
            else:
                indices = range(count)
            for i in indices:
                if i >= count:
                    raise AssetError("A triangle refers to a vertex outside its primitive.")
                raw.extend(pack.pack(base + i))
            base += count
        joined["indices"] = _append(doc, data, raw, {"type": "SCALAR", "componentType": kind, "count": len(raw) // pack.size})
    return joined


def merge(doc, data, packed):
    """Stay within each mesh so that node transforms and instances remain independent."""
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
