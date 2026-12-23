"""Unity's side of a placed surface: a material that joins its maps, for the renderer the project uses."""
import hashlib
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

_URP_PIPELINE = "bf2edee5c58d82540a51f03df9d42094"  # the script of every URP pipeline file
# What Unity itself adds when it saves a material (6000.6, URP 17.6). It does so by itself as soon as it opens a URP project.
_ADDED = {
    "m_ObjectHideFlags": "0", "m_CorrespondingSourceObject": "{fileID: 0}", "m_PrefabInstance": "{fileID: 0}", "m_PrefabAsset": "{fileID: 0}", "m_Parent": "{fileID: 0}",
    "m_ModifiedSerializedProperties": "0", "m_InvalidKeywords": "[]", "m_LightmapFlags": "4", "m_EnableInstancingVariants": "0", "m_DoubleSidedGI": "0", "m_CustomRenderQueue": "-1",
    "m_LockedProperties": "", "m_Ints": "[]", "m_BuildTextureStacks": "[]", "m_AllowLocking": "1",
    "_AddPrecomputedVelocity": "0", "_AlphaClip": "0", "_AlphaToMask": "0", "_Blend": "0", "_BlendModePreserveSpecular": "1", "_ClearCoatMask": "0",
    "_ClearCoatSmoothness": "0", "_Cull": "2", "_Cutoff": "0.5", "_DetailAlbedoMapScale": "1", "_DetailNormalMapScale": "1", "_DstBlend": "0", "_DstBlendAlpha": "0",
    "_EnvironmentReflections": "1", "_GlossMapScale": "0", "_Glossiness": "0", "_GlossyReflections": "0", "_Metallic": "0", "_Parallax": "0.005", "_QueueOffset": "0",
    "_ReceiveShadows": "1", "_ScreenSpaceReflections": "1", "_ScreenSpaceReflectionsContributeTransparent": "1", "_Smoothness": "0.5", "_SmoothnessTextureChannel": "0",
    "_SpecularHighlights": "1", "_SrcBlend": "1", "_SrcBlendAlpha": "1", "_Surface": "0", "_WorkflowMode": "1", "_XRMotionVectorsPass": "1", "_ZWrite": "1",
    "_EmissionColor": "{r: 0, g: 0, b: 0, a: 1}", "_SpecColor": "{r: 0.2, g: 0.2, b: 0.2, a: 1}"}


def renderer(root):
    """'urp', 'built-in', or '' for one there is no material for (HDRP, or one that can't be told)."""
    root = Path(root)

    def read(path):
        try:
            return (root / path).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return ""
    packages = read("Packages/manifest.json")
    urp, hdrp = ('"com.unity.render-pipelines.universal"' in packages, '"com.unity.render-pipelines.high-definition"' in packages)
    default = re.search(r"m_CustomRenderPipeline: \{fileID: \d+(?:, guid: ([0-9a-f]{32}))?", read("ProjectSettings/GraphicsSettings.asset"))
    if not default:  # a project Unity has not opened yet: a template sets up the renderer it installs
        return "" if hdrp else "urp" if urp else "built-in"
    # Unity uses the pipeline of the quality level that is on, and the graphics settings when that level names none.
    quality = read("ProjectSettings/QualitySettings.asset")
    levels, now = re.findall(r"customRenderPipeline: \{fileID: \d+(?:, guid: ([0-9a-f]{32}))?", quality), re.search(r"m_CurrentQuality: (\d+)", quality)
    used = levels[int(now[1])] if now and int(now[1]) < len(levels) else ""
    used = used or default[1]
    if not used:
        return "built-in"
    if urp != hdrp:
        return "urp" if urp else ""
    # Both are installed, or neither is in the manifest: the pipeline's own file says which it is.
    for meta_file in (root / "Assets").rglob("*.asset.meta"):
        if guid_in(meta_file.read_bytes()) == used:
            return "urp" if _URP_PIPELINE in read(meta_file.with_suffix("")) else ""
    return ""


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


def _slots(kind):
    """-> ({map: its texture slots}, {map: the keyword that turns it on})"""
    urp = kind == "urp"
    return ({"color": ("_BaseMap", "_MainTex") if urp else ("_MainTex",), "normal": ("_BumpMap",), "metallic_smoothness": ("_MetallicGlossMap",), "ao": ("_OcclusionMap",), "emission": ("_EmissionMap",)},
            {"normal": "_NORMALMAP", "metallic_smoothness": "_METALLICSPECGLOSSMAP" if urp else "_METALLICGLOSSMAP", "emission": "_EMISSION"} | ({"ao": "_OCCLUSIONMAP"} if urp else {}))


def _picture(guid):
    return f"{{fileID: 2800000, guid: {guid}, type: 3}}"


def _keywords(words):
    return "\n".join(["  m_ValidKeywords:", *(f"  - {w}" for w in sorted(words))]) if words else "  m_ValidKeywords: []"


def material(name, guids, kind):
    """guids: {map: Unity id of its picture}"""
    urp = kind == "urp"
    slots, words = _slots(kind)
    used = [m for m in slots if m in guids]
    floats = {"_Smoothness" if urp else "_GlossMapScale": 1, "_BumpScale": 1, "_OcclusionStrength": 1} if "metallic_smoothness" in used else {"_BumpScale": 1, "_OcclusionStrength": 1}
    lines = ["%YAML 1.1", "%TAG !u! tag:unity3d.com,2011:", "--- !u!21 &2100000", "Material:", "  serializedVersion: 8", f"  m_Name: {name}", f"  m_Shader: {_SHADERS[kind]}", _keywords([words[m] for m in used if m in words]),
             *(["  m_LightmapFlags: 2"] if "emission" in used else []),  # says it gives light: without this Unity turns the emission off
             "  m_SavedProperties:", "    serializedVersion: 3", "    m_TexEnvs:"]
    for m in used:
        for slot in slots[m]:
            lines += [f"    - {slot}:", f"        m_Texture: {_picture(guids[m])}", "        m_Scale: {x: 1, y: 1}", "        m_Offset: {x: 0, y: 0}"]
    white = "{r: 1, g: 1, b: 1, a: 1}"
    lines += ["    m_Floats:", *(f"    - {k}: {v}" for k, v in floats.items()), "    m_Colors:", *([f"    - _BaseColor: {white}"] if urp else []), f"    - _Color: {white}",
              *([f"    - _EmissionColor: {white}"] if "emission" in used else []), ""]
    return "\n".join(lines).encode()


# These differ per renderer.
_ADDED_EITHER = {"stringTagMap": ("{}", "RenderType: Opaque"), "disabledShaderPasses": ("[]", "- MOTIONVECTORS")}


def _settings(text):
    """{setting: value} of everything in a material, its textures, numbers and colors by their own names."""
    text = "\n".join(text.partition("--- !u!21 ")[2].partition("\n--- ")[0].splitlines())
    out = {k: " ".join(v.split()) for k, v in re.findall(r"^  (\w+):(.*(?:\n(?:  - |    ).*)*)", text, re.M) if k not in ("serializedVersion", "m_ValidKeywords", "m_SavedProperties")}
    out |= dict(re.findall(r"^    (m_Ints): ?(.*)$", text, re.M))
    out["keywords"] = sorted(re.findall(r"^  - (\w+)$", text.partition("m_ValidKeywords:")[2].partition("\n  m_")[0], re.M))
    for name, picture, scale, offset in re.findall(r"^    - (\w+):\n +m_Texture: (.*)\n +m_Scale: (.*)\n +m_Offset: (.*)$", text, re.M):
        out[name] = (picture, scale, offset)
    return out | dict(re.findall(r"^    - (\w+): (.+)$", text, re.M))


def ids_in(made):
    """{map: Unity id of its picture} in a material's bytes, for each map it has."""
    text = made.decode("utf-8", "replace")
    slots, _ = _slots(next((k for k, shader in _SHADERS.items() if f"m_Shader: {shader}" in text), "urp"))
    now = _settings(text)
    return {m: found[1] for m, names in slots.items() for name in names if (found := re.search(r"guid: ([0-9a-f]{32})", now.get(name, ("",))[0]))}


def edited(path, digest):
    """Whether somebody changed the material this tool made. digest: the hash of what it made. Unity saving it again by itself is no edit; what can't be told apart is one."""
    now = path.read_bytes()
    if hashlib.sha256(now).hexdigest() == digest:
        return False
    ids = {p.name.partition(".")[0]: guid_in(p.read_bytes()) for p in path.parent.glob("*.meta")}
    made = next((m for kind in _SHADERS if hashlib.sha256(m := material(path.parent.name, ids, kind)).hexdigest() == digest), None)
    if made is None:
        return True
    ours, theirs = _settings(made.decode()), _settings(now.decode("utf-8", "replace"))
    empty = ("{fileID: 0}", "{x: 1, y: 1}", "{x: 0, y: 0}")
    return not ours.keys() <= theirs.keys() or any(
        v != ours[k] if k in ours else v != empty if isinstance(v, tuple) else v not in _ADDED_EITHER.get(k, (_ADDED.get(k),)) for k, v in theirs.items())


def rejoin(kept, before, after):
    """The user's own material with the new pictures: a map that is gone leaves its slot, a new one takes its slot if that is free. before, after: {map: Unity id}"""
    text = "\n".join(kept.decode("utf-8", "replace").splitlines()) + "\n"
    kind = next((k for k, shader in _SHADERS.items() if f"m_Shader: {shader}" in text), None)
    slots, words = _slots(kind)
    on = set(_settings(text)["keywords"])
    for m, guid in before.items():
        if m not in after and guid:
            text = text.replace(_picture(guid), "{fileID: 0}")
    for m in slots if kind else ():  # in a shader of the user's own, only the user knows what goes where
        for slot in slots[m] if m in after and m not in before else ():
            if f"\n    - {slot}:\n" not in text:
                text = re.sub(r"\n    m_TexEnvs:(?: \[\])?\n", f"\n    m_TexEnvs:\n    - {slot}:\n        m_Texture: {{fileID: 0}}\n        m_Scale: {{x: 1, y: 1}}\n        m_Offset: {{x: 0, y: 0}}\n", text, count=1)
            text = text.replace(f"\n    - {slot}:\n        m_Texture: {{fileID: 0}}\n", f"\n    - {slot}:\n        m_Texture: {_picture(after[m])}\n")
        if m in words and (m in before) != (m in after):
            filled = _settings(text).get(slots[m][0], ("{fileID: 0}",))[0] != "{fileID: 0}"
            on = on | {words[m]} if filled else on - {words[m]}
            if m == "metallic_smoothness":  # full strength suits the picture; without one it would shine like glass
                old, new = ("0.5", "1") if filled else ("1", "0.5")
                text = text.replace(f"\n    - _Smoothness: {old}\n", f"\n    - _Smoothness: {new}\n")
                if filled and kind == "urp" and "\n    - _Smoothness:" not in text:
                    text = text.replace("\n    m_Floats:\n", "\n    m_Floats:\n    - _Smoothness: 1\n")
            if m == "emission" and filled:  # black light is none, and Unity would turn it off
                text = text.replace("\n  m_LightmapFlags: 4\n", "\n  m_LightmapFlags: 2\n").replace(f"\n    - _EmissionColor: {_ADDED['_EmissionColor']}\n", "\n")
                text = text if "\n  m_LightmapFlags:" in text else text.replace("\n  m_SavedProperties:\n", "\n  m_LightmapFlags: 2\n  m_SavedProperties:\n")
                text = text if "\n    - _EmissionColor:" in text else text.replace("\n    m_Colors:\n", "\n    m_Colors:\n    - _EmissionColor: {r: 1, g: 1, b: 1, a: 1}\n")
    if kind:
        text = re.sub(r"^  m_ValidKeywords:.*\n(?:  - .*\n)*", _keywords(on) + "\n", text, count=1, flags=re.M)
    return text.encode()


def dress(root, folder, files, old_files, kept):
    """What a surface needs in Unity. folder: where it goes; files: {name: bytes}; old_files: names there now; kept: the material the user changed, or None.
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
    if kept:
        before = {o.partition(".")[0]: guid_in(p.read_bytes()) for o in old_files if (p := folder / f"{o}.meta").exists()}
        return more | {MATERIAL: rejoin(kept, before, ids)}, metas
    return more | {MATERIAL: material(folder.name, ids, kind)}, metas
