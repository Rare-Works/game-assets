"""Unity's side of a placed surface: a material that joins its maps, for the renderer the project uses."""
import io
import re
import uuid
from pathlib import Path

from PIL import Image

MATERIAL = "material.mat"
PACKED = "metallic_smoothness.png"
MAPS = ("color", "normal", "roughness", "metalness", "ao", "emission")
_GUID = re.compile(r"^guid: ([0-9a-f]{32})\s*$", re.M)
# Unity's own ids for its two standard shaders.
_SHADERS = {"urp": "{fileID: 4800000, guid: 933532a4fcc9baf4fa0491de14d08ed7, type: 3}", "built-in": "{fileID: 46, guid: 0000000000000000f000000000000000, type: 0}"}


def renderer(root):
    """'urp', 'built-in', or '' for one there is no material for (HDRP)."""
    try:
        packages = (Path(root) / "Packages" / "manifest.json").read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return "built-in"
    return "" if '"com.unity.render-pipelines.high-definition"' in packages else "urp" if '"com.unity.render-pipelines.universal"' in packages else "built-in"


def packed(files):
    """Unity reads metal and smoothness from one picture: metal in red, smoothness (the opposite of roughness) in alpha. None: nothing to pack."""
    def gray(name):
        data = next((c for f, c in files.items() if f.partition(".")[0] == name), None)
        if data is None:
            return None
        im = Image.open(io.BytesIO(data))
        return im.point(lambda v: v / 257).convert("L") if im.mode.startswith("I") else im.convert("L")  # 16 bits a pixel
    try:
        rough, metal = gray("roughness"), gray("metalness")
    except (OSError, ValueError):  # an .exr, for example
        return None
    if not rough and not metal:
        return None
    size = (rough or metal).size
    rough = rough or Image.new("L", size, 128)
    metal = metal.resize(size) if metal else Image.new("L", size, 0)
    out = io.BytesIO()
    Image.merge("RGBA", (metal, metal, metal, rough.point(lambda v: 255 - v))).save(out, "PNG")
    return out.getvalue()


def guid_in(meta):
    found = _GUID.search(meta.decode("utf-8", "replace"))
    return found[1] if found else None


def meta(name, guid):
    """The file Unity keeps beside each asset: its id, and how to read it."""
    if name == MATERIAL:
        how = ["NativeFormatImporter:", "  mainObjectFileID: 2100000"]
    else:
        stem = name.partition(".")[0]
        how = ["TextureImporter:", "  serializedVersion: 13", "  mipmaps:", f"    sRGBTexture: {int(stem in ('color', 'emission'))}", f"  textureType: {int(stem == 'normal')}"]
    return "\n".join(["fileFormatVersion: 2", f"guid: {guid}", *how, ""]).encode()


def material(name, guids, kind):
    """guids: {map: Unity id of its picture}"""
    urp = kind == "urp"
    slots = {"color": ("_BaseMap", "_MainTex") if urp else ("_MainTex",), "normal": ("_BumpMap",), "metallic_smoothness": ("_MetallicGlossMap",), "ao": ("_OcclusionMap",), "emission": ("_EmissionMap",)}
    words = {"normal": "_NORMALMAP", "metallic_smoothness": "_METALLICSPECGLOSSMAP" if urp else "_METALLICGLOSSMAP", "emission": "_EMISSION"} | ({"ao": "_OCCLUSIONMAP"} if urp else {})
    used = [m for m in slots if m in guids]
    floats = {"_Smoothness" if urp else "_GlossMapScale": 1, "_BumpScale": 1, "_OcclusionStrength": 1} if "metallic_smoothness" in used else {"_BumpScale": 1, "_OcclusionStrength": 1}
    lines = ["%YAML 1.1", "%TAG !u! tag:unity3d.com,2011:", "--- !u!21 &2100000", "Material:", "  serializedVersion: 8", f"  m_Name: {name}", f"  m_Shader: {_SHADERS[kind]}", "  m_ValidKeywords:"
             + ("" if any(m in words for m in used) else " []"), *(f"  - {words[m]}" for m in used if m in words), "  m_SavedProperties:", "    serializedVersion: 3", "    m_TexEnvs:"]
    for m in used:
        for slot in slots[m]:
            lines += [f"    - {slot}:", f"        m_Texture: {{fileID: 2800000, guid: {guids[m]}, type: 3}}", "        m_Scale: {x: 1, y: 1}", "        m_Offset: {x: 0, y: 0}"]
    white = "{r: 1, g: 1, b: 1, a: 1}"
    lines += ["    m_Floats:", *(f"    - {k}: {v}" for k, v in floats.items()), "    m_Colors:", *([f"    - _BaseColor: {white}"] if urp else []), f"    - _Color: {white}",
              *([f"    - _EmissionColor: {white}"] if "emission" in used else []), ""]
    return "\n".join(lines).encode()


def dress(root, folder, files, old_files, kept):
    """What a surface needs in Unity. folder: where it goes; files: {name: bytes}; old_files: names there now; kept: the user's or Unity's changed material, or None.
    -> ({name: bytes} to place with it, {name: bytes} of the .meta files beside them)"""
    kind = renderer(root)
    if not kind or MATERIAL in files:
        return {}, {}
    more = {PACKED: mask} if PACKED not in files and (mask := packed(files)) else {}
    names = [f for f in (*files, *more) if f.partition(".")[0] in (*MAPS, PACKED.partition(".")[0]) and not f.endswith(".meta")] + [MATERIAL]
    ids, metas = {}, {}
    for name in names:
        stem = name.partition(".")[0]
        # The id stays when the picture is swapped, also for a .png after a .jpg: scenes and materials point at it.
        before = [folder / f"{f}.meta" for f in (name, *(o for o in old_files if o.partition(".")[0] == stem))]
        here = files.get(f"{name}.meta") or next((p.read_bytes() for p in before if p.exists()), None)
        ids[stem] = here and guid_in(here) or uuid.uuid4().hex
        if f"{name}.meta" not in files and not (folder / f"{name}.meta").exists():
            metas[f"{name}.meta"] = meta(name, ids[stem])
    return more | {MATERIAL: kept or material(folder.name, ids, kind)}, metas
