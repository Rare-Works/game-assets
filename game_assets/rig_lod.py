"""Use only the simplifier's geometry. Keep the original rig, clips and materials together."""

import math
import struct

from . import AssetError, glb, primitives


def _at(items, i):
    if type(i) is not int or not 0 <= i < len(items):
        raise ValueError
    return items[i]


def _accessor(doc, blob, i, shape=None):
    a = _at(doc["accessors"], i)
    if "sparse" in a or "bufferView" not in a:
        raise AssetError("Animated LODs need dense accessors with embedded data.")
    view = _at(doc["bufferViews"], a["bufferView"])
    if view["buffer"] != 0 or (shape and a["type"] != shape) or "extensions" in view:
        raise ValueError
    size = glb._WIDE[a["type"]] * primitives._COMPONENT[a["componentType"]]
    # Check bounds (including stride) before reading any rows.
    next(primitives._rows(doc, blob, a, size))
    return a


def _rig(doc, blob):
    nodes = doc["nodes"]
    skins = doc.get("skins", [])
    limits = {}
    for node in nodes:
        if "skin" in node:
            joints = _at(skins, node["skin"])["joints"]
            mesh = node["mesh"]
            _at(doc["meshes"], mesh)
            limits[mesh] = min(len(joints), limits.get(mesh, len(joints)))
    for skin in skins:
        joints = skin["joints"]
        if not joints or len(set(joints)) != len(joints):
            raise ValueError
        for j in joints:
            _at(nodes, j)
        if "skeleton" in skin:
            todo, seen = [skin["skeleton"]], set()
            while todo:
                j = todo.pop()
                if j in seen:
                    raise ValueError
                seen.add(j)
                todo.extend(_at(nodes, j).get("children", []))
            if not seen.issuperset(joints):
                raise AssetError("The skeleton root does not contain all skin joints. Repair the rig before making an LOD.")
        if "inverseBindMatrices" in skin:
            a = _accessor(doc, blob, skin["inverseBindMatrices"], "MAT4")
            if a["componentType"] != 5126 or a["count"] < len(joints):
                raise ValueError
    if skins and not limits:
        raise AssetError("The rig has no skinned mesh. Bind the skin before making an LOD.")
    for clip in doc.get("animations", []):
        if not clip["channels"]:
            raise ValueError
        for channel in clip["channels"]:
            target = channel["target"]
            _at(nodes, target["node"])
            shape = {"translation": "VEC3", "rotation": "VEC4", "scale": "VEC3"}[target["path"]]
            sampler = _at(clip["samplers"], channel["sampler"])
            times = _accessor(doc, blob, sampler["input"], "SCALAR")
            poses = _accessor(doc, blob, sampler["output"], shape)
            factor = {"LINEAR": 1, "STEP": 1, "CUBICSPLINE": 3}[sampler.get("interpolation", "LINEAR")]
            if times["componentType"] != 5126 or poses["count"] != times["count"] * factor:
                raise ValueError
    return limits


def _vertices(doc, blob, part, limit):
    attrs = part["attributes"]
    columns = {k: _accessor(doc, blob, attrs[k]) for k in sorted(attrs)}
    position = columns["POSITION"]
    if position["type"] != "VEC3" or position["componentType"] != 5126:
        raise ValueError
    count = position["count"]
    if any(a["count"] != count for a in columns.values()):
        raise ValueError
    if "indices" in part:
        a = _accessor(doc, blob, part["indices"], "SCALAR")
        if a["componentType"] not in (5121, 5123, 5125) or a.get("normalized"):
            raise ValueError
        used = {i for i, in glb._values(doc, blob, part["indices"])}
        if max(used) >= count:
            raise AssetError("An animated mesh has an out-of-range triangle index.")
    else:
        used = range(count)
    bones = set()
    if limit is not None:
        if {k for k in attrs if k.startswith(("JOINTS_", "WEIGHTS_"))} != {"JOINTS_0", "WEIGHTS_0"}:
            raise AssetError("Skinned LODs need one set of joints and weights per vertex.")
        j, w = columns["JOINTS_0"], columns["WEIGHTS_0"]
        if (j["type"] != "VEC4" or w["type"] != "VEC4" or j.get("normalized")
                or j["componentType"] not in (5121, 5123)
                or not (w["componentType"] == 5126 or w["componentType"] in (5121, 5123) and w.get("normalized"))):
            raise ValueError
        joints, weights = (glb._values(doc, blob, attrs[k]) for k in ("JOINTS_0", "WEIGHTS_0"))
        # Exporters round weights, and engines normalize them. Real characters are off by up to 0.0002.
        for i, (js, ws) in enumerate(zip(joints, weights, strict=True)):
            if max(js) >= limit or min(ws) < 0 or not math.isclose(sum(ws), 1, abs_tol=1e-3):
                raise AssetError("A skinned mesh has invalid joints or weights. Repair the rig before making an LOD.")
            if i in used:
                bones.update(j for j, w in zip(js, ws) if w)
    # Compare complete rows. Matching positions alone can hide a changed weight or a UV seam.
    layout = [(k, a["type"], a["componentType"], a.get("normalized", False)) for k, a in columns.items()]
    rows = zip(*(primitives._rows(doc, blob, a, glb._WIDE[a["type"]] * primitives._COMPONENT[a["componentType"]])
                 for a in columns.values()), strict=True)
    return layout, bones, {b"".join(row) for i, row in enumerate(rows) if i in used}


def inspect(doc, blob):
    if not (doc.get("skins") or doc.get("animations") or any("skin" in n for n in doc.get("nodes", []))):
        return None
    try:
        limits = _rig(doc, blob)
        return {(m, p): _vertices(doc, blob, part, limits.get(m))
                for m, mesh in enumerate(doc["meshes"]) for p, part in enumerate(mesh["primitives"])}
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError, struct.error) as error:
        raise AssetError("Cannot verify the skin or animation data for this GLB. No LOD was saved.") from error


def preserve(source, result, before, after):
    """Only take verified vertex and index streams from the temporary export."""
    if before is None and after is None:
        return result
    if not before or not after or before.keys() != after.keys():
        raise AssetError("Simplification changed the animated mesh layout. No LOD was saved.")
    doc, blob = glb.split(source)
    low, data = glb.split(result)
    for key in ("skins", "animations"):
        if [x.get("name") for x in doc.get(key, [])] != [x.get("name") for x in low.get(key, [])]:
            raise AssetError(f"Simplification changed the model's {key}. No LOD was saved.")

    # Copy only the referenced streams. Several attributes may share an interleaved buffer.
    views, accessors = {}, {}

    def copy(i):
        if i not in accessors:
            a = low["accessors"][i]
            v = a["bufferView"]
            if v not in views:
                view = low["bufferViews"][v]
                views[v] = len(doc["bufferViews"])
                doc["bufferViews"].append(view | {"byteOffset": len(blob) + view.get("byteOffset", 0)})
            accessors[i] = len(doc["accessors"])
            doc["accessors"].append(a | {"bufferView": views[v]})
        return accessors[i]

    for (m, p), (layout, bones, vertices) in before.items():
        new_layout, new_bones, kept = after[m, p]
        if layout != new_layout or bones != new_bones or not kept <= vertices:
            raise AssetError("Simplification changed vertex attributes, weights or joint coverage. No LOD was saved.")
        part = doc["meshes"][m]["primitives"][p]
        new = low["meshes"][m]["primitives"][p]
        part["attributes"] = {k: copy(i) for k, i in new["attributes"].items()}
        part.pop("indices", None)
        if "indices" in new:
            part["indices"] = copy(new["indices"])
    return glb.rebuilt(doc, blob + data)
