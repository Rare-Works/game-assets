"""Optional mesh simplification for already-placed GLBs."""
import math
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import AssetError, glb, rig_lod


_TRANSFORM = "KHR_texture_transform"
_KEPT = {"KHR_materials_unlit", "KHR_materials_specular", "EXT_texture_webp", _TRANSFORM}  # glTF Transform passes these on as they were
LIGHT = 5000


def _placement(doc, part, info):
    """Check both the fallback UV set and the one selected by the extension."""
    texture = info.get("index")
    if type(texture) is not int or not 0 <= texture < len(doc.get("textures", [])):
        raise AssetError("KHR_texture_transform needs a valid texture.")
    transform = info["extensions"][_TRANSFORM]
    offset = transform.get("offset", [0, 0])
    scale = transform.get("scale", [1, 1])
    rotation = transform.get("rotation", 0)
    if not all(isinstance(v, list) and len(v) == 2 for v in (offset, scale)) or not all(
            type(n) in (int, float) and math.isfinite(n) for n in (*offset, *scale, rotation)):
        raise AssetError("Invalid KHR_texture_transform offset, scale or rotation.")
    base = info.get("texCoord", 0)
    selected = transform.get("texCoord", base)
    accessors = doc["accessors"]
    attributes = part["attributes"]
    position = attributes["POSITION"]
    if type(position) is not int or not 0 <= position < len(accessors):
        raise ValueError
    for uv in (base, selected):
        if type(uv) is not int or uv < 0:
            raise AssetError("Invalid KHR_texture_transform UV set.")
        index = attributes.get(f"TEXCOORD_{uv}")
        if type(index) is not int or not 0 <= index < len(accessors):
            raise AssetError(f"KHR_texture_transform needs TEXCOORD_{uv} on every part using this material.")
        a = accessors[index]
        valid = a["componentType"] == 5126 or (a["componentType"] in (5121, 5123) and a.get("normalized"))
        if not valid or a["type"] != "VEC2" or a["count"] != accessors[position]["count"]:
            raise AssetError(f"KHR_texture_transform needs a pair of TEXCOORD_{uv} values for every vertex.")
    return offset, scale, rotation, base, selected


def _placements(doc, part):
    if "material" not in part:
        return {}
    index = part["material"]
    if type(index) is not int or not 0 <= index < len(doc["materials"]):
        raise ValueError
    material = doc["materials"][index]
    pbr = material.get("pbrMetallicRoughness", {})
    maps = {}
    for owner, slots in ((pbr, ("baseColorTexture", "metallicRoughnessTexture")),
                         (material, ("normalTexture", "occlusionTexture", "emissiveTexture"))):
        for slot in slots:
            info = owner.get(slot, {})
            if _TRANSFORM in info.get("extensions", {}):
                maps[slot] = _placement(doc, part, info)
    return maps


def _inspect(data):
    """Count triangles and record each texture transform by mesh, primitive and map, independent of material numbering, and what a rig needs."""
    try:
        doc, blob = glb.whole(data)
        used = set(doc.get("extensionsUsed", []))
        required = set(doc.get("extensionsRequired", []))
        if odd := sorted(used - _KEPT | required - {_TRANSFORM, "EXT_texture_webp"} | required - used):
            raise AssetError(f"LOD generation does not support this model's GLB extensions: {', '.join(odd)}.")
        if any(_TRANSFORM in info.get("extensions", {}) for m in doc.get("materials", []) for info in m.get("extensions", {}).get("KHR_materials_specular", {}).values() if isinstance(info, dict)):
            raise AssetError("LOD generation does not support KHR_texture_transform on a KHR_materials_specular map.")
        if any("uri" in resource for key in ("buffers", "images") for resource in doc.get(key, [])):
            raise AssetError("LOD generation needs a self-contained GLB with embedded data.")
        accessors = doc["accessors"]
        counts, placements = [], {}
        for m, mesh in enumerate(doc["meshes"]):
            for p, primitive in enumerate(mesh["primitives"]):
                if primitive.get("mode", 4) != 4 or primitive.get("targets"):
                    raise AssetError("LOD generation needs triangle meshes without morph targets.")
                index = primitive.get("indices", primitive["attributes"]["POSITION"])
                if not 0 <= index < len(accessors):
                    raise ValueError
                count = accessors[index]["count"]
                if not isinstance(count, int) or count <= 0 or count % 3 != 0:
                    raise ValueError
                counts.append(count // 3)
                if maps := _placements(doc, primitive):
                    placements[m, p] = maps
        if not counts:
            raise ValueError
        if placements and _TRANSFORM not in used:
            raise AssetError("KHR_texture_transform must be declared in extensionsUsed.")
        return counts, (_TRANSFORM in used, _TRANSFORM in required, placements), rig_lod.inspect(doc, blob)
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError, struct.error) as error:
        raise AssetError("This is not a readable GLB triangle model.") from error


MISSING = "LOD generation needs the optional glTF Transform CLI. Install @gltf-transform/cli with npm and put gltf-transform on PATH."


def _command():
    executable = shutil.which("gltf-transform")
    if not executable:
        raise AssetError(MISSING)
    if Path(executable).suffix.lower() in {".cmd", ".bat"}:
        # Use the npm installation directly; don't invoke a Windows command shell.
        install = Path(executable).parent
        node = shutil.which("node")
        for folder in (install / "node_modules", install.parent):
            script = folder / "@gltf-transform/cli/bin/cli.js"
            if node and script.is_file():
                return [node, str(script)]
        raise AssetError("Could not find Node.js and the installed glTF Transform CLI behind its npm shim.")
    return [executable]


def check_ratios(ratios):
    if not ratios or any(not isinstance(r, (int, float)) or not 0 < r < 1 for r in ratios):
        raise AssetError("Give at least one ratio, each greater than 0 and less than 1.")
    if any(a <= b for a, b in zip(ratios, ratios[1:])):
        raise AssetError("Give distinct ratios in descending order, for example [0.75, 0.5, 0.25].")


def check_setting(setting):
    if isinstance(setting, list):
        check_ratios(setting)
    elif setting not in (None, "off", "auto"):
        raise AssetError('Give lod="off", lod="auto" or a list of descending ratios.')


def automatic_ratios(data):
    counts, _, _ = _inspect(data)
    triangles = sum(counts)
    if triangles <= LIGHT:
        raise AssetError(f"Already light at {triangles:,} triangles. Auto only runs above {LIGHT:,}.")
    return [0.5]


def report(levels, skipped):
    before = levels[0]["original_triangles"]
    lines = []
    for level in levels:
        after = level["triangles"]
        lines.append(f"Wrote {level['path']}: {before:,} → {after:,} triangles (target {level['ratio']}, saved {before - after:,}), "
                     f"{level['original_bytes']:,} → {level['bytes']:,} bytes.")
    if skipped:
        lines.append(f"Skipped {', '.join(map(str, skipped))} because there were no further triangle savings.")
    return "\n".join(lines)


def advice(triangles):
    """A rule of thumb for one copy, never a limit on simplification."""
    if triangles <= LIGHT:
        return " This model is already light. A separate LOD may help little unless many copies are visible."
    return ""


_DOCS = "https://github.com/Rare-Works/game-assets/blob/main/docs/"
_SWITCH = {
    "web": f"With three.js, copy tools/web/lod.mjs from our repo: it switches by itself and keeps the character's animation. How: {_DOCS}web-lod.md",
    "godot": f"Select the model in the scene and press Set up LODs for selection in the Game Assets dock. How: {_DOCS}godot-lod.md",
    "unity": f"Select the model in the scene, then Tools > Game Assets > Configure or refresh LODs. It needs our Unity package. How: {_DOCS}unity-lods.md",
    "unreal": f"Add our second plugin, GameAssetsLOD, from the repo (it has to be built with C++), select the model in the level and run this in the Python console: import game_assets_lod as lod; print(lod.configure()). A still model that came in with Nanite needs no copies. To use them anyway: lod.configure(disable_nanite_on_copy=True). How: {_DOCS}unreal-lod.md",
}


def switching(engine):
    """How a game goes from one copy to the next without code of its own, where we have a way."""
    return f"\nTo switch between them in the game: {_SWITCH[engine]}" if engine in _SWITCH else ""


def unpacked(data):
    """A .glb without Draco or meshopt compression, so its points can be read here."""
    if not {"KHR_draco_mesh_compression", "EXT_meshopt_compression"} & set(glb.document(data).get("extensionsUsed", [])):
        return data
    try:
        command = _command()
    except AssetError:
        raise AssetError("is compressed, and opening it needs the optional glTF Transform CLI (install @gltf-transform/cli with npm). Or choose one that isn't") from None
    try:
        with TemporaryDirectory(prefix="game-assets-") as work:
            packed, plain = Path(work) / "packed.glb", Path(work) / "plain.glb"
            packed.write_bytes(data)
            subprocess.run([*command, "copy", str(packed), str(plain)], cwd=work, capture_output=True, check=True, timeout=60)
            return plain.read_bytes()
    except (subprocess.SubprocessError, OSError) as error:
        raise AssetError("is compressed, and glTF Transform could not open it") from error


class NoReduction(AssetError):
    """A tighter target may still help, unlike a failed or unsafe export."""


def simplify(data, ratio):
    """Return simplified GLB bytes and achieved triangle counts; do not touch the project."""
    before, original_placement, original_rig = _inspect(data)
    if not 0 < ratio < 1:
        raise AssetError("ratio must be greater than 0 and less than 1.")
    error_limit = "0.015" if original_rig is not None else "0.01"
    command = _command()
    try:
        with TemporaryDirectory(prefix="game-assets-lod-") as work:
            original, low = Path(work) / "original.glb", Path(work) / "lod.glb"
            original.write_bytes(data)
            subprocess.run(
                [*command, "simplify", str(original), str(low), "--ratio", str(ratio), "--error", error_limit],
                cwd=work, capture_output=True, check=True, timeout=60,
            )
            result = low.read_bytes()
    except subprocess.TimeoutExpired as error:
        raise AssetError("LOD generation took more than 60 seconds. Nothing was changed.") from error
    except (subprocess.CalledProcessError, OSError) as error:
        raise AssetError("glTF Transform could not write an LOD for this GLB. Nothing was changed.") from error
    after, placement, rig = _inspect(result)
    if len(before) != len(after):
        raise AssetError("Simplification changed the number of mesh parts. No LOD was saved.")
    if original_placement != placement:
        raise AssetError("Simplification changed KHR_texture_transform or its UV sets. No LOD was saved.")
    if sum(after) >= sum(before):
        raise NoReduction("Simplification did not reduce the triangle count within the error limit. No LOD was saved." + advice(sum(before)))
    return rig_lod.preserve(data, result, original_rig, rig), sum(before), sum(after)
