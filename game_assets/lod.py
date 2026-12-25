"""Optional mesh simplification for already-placed static GLBs."""
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import AssetError, glb


def _triangles(data):
    """Count the triangles of a self-contained, static glTF 2 model."""
    try:
        if len(data) < 20 or struct.unpack_from("<I", data, 8)[0] != len(data):
            raise ValueError
        doc = glb.document(data)
        if doc.get("animations") or doc.get("skins"):
            raise AssetError("LOD generation only supports static GLB models, not animations or skins.")
        if set(doc.get("extensionsUsed", [])) - {"KHR_materials_unlit"} or doc.get("extensionsRequired"):
            raise AssetError("LOD generation does not support this model's GLB extensions.")
        if any("uri" in resource for key in ("buffers", "images") for resource in doc.get(key, [])):
            raise AssetError("LOD generation needs a self-contained GLB with embedded data.")
        accessors = doc["accessors"]
        counts = []
        for mesh in doc["meshes"]:
            for primitive in mesh["primitives"]:
                if primitive.get("mode", 4) != 4 or primitive.get("targets"):
                    raise AssetError("LOD generation needs triangle meshes without morph targets.")
                index = primitive.get("indices", primitive["attributes"]["POSITION"])
                if not 0 <= index < len(accessors):
                    raise ValueError
                count = accessors[index]["count"]
                if not isinstance(count, int) or count <= 0 or count % 3 != 0:
                    raise ValueError
                counts.append(count // 3)
        if not counts:
            raise ValueError
        return counts
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, struct.error) as error:
        raise AssetError("This is not a readable GLB triangle model.") from error


def _command():
    executable = shutil.which("gltf-transform")
    if not executable:
        raise AssetError("LOD generation needs the optional glTF Transform CLI. Install @gltf-transform/cli with npm and put gltf-transform on PATH.")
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


def simplify(data, ratio):
    """Return simplified GLB bytes and achieved triangle counts; do not touch the project."""
    before = _triangles(data)
    if not 0 < ratio < 1:
        raise AssetError("ratio must be greater than 0 and less than 1.")
    command = _command()
    try:
        with TemporaryDirectory(prefix="game-assets-lod-") as work:
            original, low = Path(work) / "original.glb", Path(work) / "lod.glb"
            original.write_bytes(data)
            subprocess.run(
                [*command, "simplify", str(original), str(low), "--ratio", str(ratio), "--error", "0.01"],
                cwd=work, capture_output=True, check=True, timeout=60,
            )
            result = low.read_bytes()
    except subprocess.TimeoutExpired as error:
        raise AssetError("LOD generation took more than 60 seconds. Nothing was changed.") from error
    except (subprocess.CalledProcessError, OSError) as error:
        raise AssetError("glTF Transform could not write an LOD for this GLB. Nothing was changed.") from error
    after = _triangles(result)
    if len(before) != len(after):
        raise AssetError("Simplification changed the number of mesh parts. No LOD was saved.")
    if sum(after) >= sum(before):
        raise AssetError("Simplification did not reduce the triangle count within the error limit. No LOD was saved.")
    return result, sum(before), sum(after)
