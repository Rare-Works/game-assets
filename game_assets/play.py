"""Makes a sprite sheet move: what an engine plays, from which frame belongs to which animation."""
import hashlib
import io
import json
import math
import re
import uuid

from PIL import Image

from . import AssetError, sheets

SHEET = "sheet.png"
HOW = "play says which frames are which animation, by their numbers in asset_preview with the same cut: 'walk 1-6 at 12, die 7-10 once'. " \
      "at is the pictures a second (10 when left out), once keeps it from starting over, and '1-4 3 2' goes back again."
_ONE = re.compile(r"([A-Za-z][\w-]{0,39})((?: \d{1,5}(?:-\d{1,5})?)+)(?: at (\d{1,3}))?( once)?")
MOST_FRAMES = 1000


def read(said, found):
    """found: {number: box}. -> [(name, [number of each frame], pictures a second, whether it starts over)]"""
    out = []
    for part in said.split(","):
        m = _ONE.fullmatch(" ".join(part.split()))
        if not m or m[3] and not 1 <= int(m[3]) <= 120:
            raise AssetError(HOW)
        numbers = []
        for some in m[2].split():
            first, _, last = some.partition("-")
            first, last = int(first), int(last or first)
            there = [n for n in range(first, last + (1 if last >= first else -1), 1 if last >= first else -1) if n in found]  # empty places are no frames
            if not there:
                raise AssetError(f"{m[1]}: there is no frame {some}. They go from 1 to {max(found)}, and empty places are left out.")
            numbers += there
        if m[1].lower() in (name.lower() for name, *_ in out):  # each can be a file, and those don't differ by capitals everywhere
            raise AssetError(f"Two animations are called {m[1]}.")
        out.append((m[1], numbers, int(m[3] or 10), not m[4]))
    if sum(len(numbers) for _, numbers, *_ in out) > MOST_FRAMES:
        raise AssetError(f"That is more than {MOST_FRAMES} frames.")
    return out


def sheet_of(files, cut, said, known=None):
    """-> ({SHEET: the picture, unchanged when it is a png}, its size, {number: box}, the animations)"""
    if " ".join(cut.lower().split()).split(" ")[0] in ("drawings", "around", "parts"):
        raise AssetError("An animation needs frames of one size, or it jumps around. Give the frame size as cut, like 32x32, or frames.")
    im = sheets.picture_in(files)
    found = sheets.boxes(im, cut, known)
    if len({(b[2] - b[0], b[3] - b[1]) for b in found.values()}) > 1:
        raise AssetError("An animation needs frames of one size, or it jumps around. Give boxes that are all as big.")
    name = next(f for f in files if f.lower().endswith(".png")) if any(f.lower().endswith(".png") for f in files) else ""
    if name:
        data = files[name]
    else:
        im.save(out := io.BytesIO(), "PNG")
        data = out.getvalue()
    return {SHEET: data}, im.size, found, read(said, found)


def for_code(said):
    """How the code of a web game plays them: Phaser and PixiJS don't take from the file which ones play once."""
    once = [m[1] for part in said.split(",") if (m := _ONE.fullmatch(" ".join(part.split()))) and m[4]]
    lines = ['Phaser: this.load.aseprite(key, "sheet.png", "sheet.json"), then this.anims.createFromAseprite(key) and sprite.play({key: "name", repeat: -1}).',
             'PixiJS: Assets.load("sheet.json"), then new AnimatedSprite(sheet.animations.name), with animationSpeed = pictures a second / 60, and play().']
    if once:
        lines.append(f'{", ".join(once)}: play once, so repeat: 0 in Phaser and loop = false in PixiJS ("repeat": "1" in the frameTags of sheet.json).')
    return " ".join(lines)


def size_of(files, cut, known=None):
    """cut with the frame size in it, also when it was left to the tool."""
    if " ".join(cut.lower().split()) != "frames":
        return cut
    left, top, right, bottom = next(iter(sheets.boxes(sheets.picture_in(files), cut, known).values()))
    return f"{right - left}x{bottom - top}"


def from_gif(files):
    """A still GIF as PNG, or its composited frames in reading order with their own delays."""
    if len(files) != 1 or not next(iter(files)).lower().endswith(".gif"):
        return files
    name, data = next(iter(files.items()))
    try:
        with Image.open(io.BytesIO(data), formats=["GIF"]) as gif:
            w, h = gif.size
            count = gif.n_frames
            if count > MOST_FRAMES or w * h * count > 8192 * 8192:
                raise AssetError(f"{name} is too big for a sprite sheet ({count} frames of {w}x{h}).")
            if count == 1:
                gif.convert("RGBA").save(out := io.BytesIO(), "PNG")
                return {name.rpartition(".")[0] + ".png": out.getvalue()}
            # Keep each side within the size the game can read, including the empty end of the last row.
            columns, rows = 8192 // w, 8192 // h
            if columns * rows < count:
                raise AssetError(f"{name} won't fit on an 8192x8192 sprite sheet.")
            across = min(count, columns, max(math.ceil(math.sqrt(count * h / w)), math.ceil(count / rows)))
            sheet = Image.new("RGBA", (across * w, math.ceil(count / across) * h))
            boxes, delays = {}, []
            loop = gif.info.get("loop")
            for n in range(count):
                gif.seek(n)  # Pillow applies the preceding frame's disposal before drawing the next one.
                x, y = n % across * w, n // across * h
                sheet.paste(gif.convert("RGBA"), (x, y))
                boxes[n] = (x, y, x + w, y + h)
                delays.append(gif.info.get("duration", 100))
            sheet.save(out := io.BytesIO(), "PNG")
            return {SHEET: out.getvalue()} | for_web(sheet.size, boxes, [("default", list(boxes), 10, loop is not None)], delays, loop)
    except (OSError, EOFError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise AssetError(f"Can't read {name}: {e}") from e


def for_web(size, found, moves, delays=None, loop=None):
    """The JSON of a packed sheet as PixiJS reads it, with the tags Phaser makes animations of."""
    frames, names, tags = {}, {}, []
    for name, numbers, speed, again in moves:
        names[name] = [str(len(frames) + i) for i in range(len(numbers))]  # Phaser looks frames up by their place
        tags.append({"name": name, "from": len(frames), "to": len(frames) + len(numbers) - 1, "direction": "forward"} | ({} if again else {"repeat": "1"}))  # as Aseprite says it
        if loop:  # GIF counts repeats after the first play. Zero means forever.
            tags[-1]["repeat"] = str(loop + 1)
        for frame, n in zip(names[name], numbers, strict=True):
            x, y, right, bottom = found[n]
            w, h = right - x, bottom - y
            frames[frame] = {"frame": {"x": x, "y": y, "w": w, "h": h}, "rotated": False, "trimmed": False, "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h},
                             "sourceSize": {"w": w, "h": h}, "duration": delays[n] if delays else round(1000 / speed)}
    return {"sheet.json": json.dumps({"frames": frames, "animations": names, "meta": {"image": SHEET, "size": {"w": size[0], "h": size[1]}, "scale": "1", "frameTags": tags}}, indent=1).encode()}


def for_godot(found, moves):
    """A SpriteFrames resource, for AnimatedSprite2D and AnimatedSprite3D. Its paths are relative, so it still works when the folder moves."""
    used = sorted({n for _, numbers, *_ in moves for n in numbers})
    parts = [f'[gd_resource type="SpriteFrames" load_steps={len(used) + 2} format=3]', f'[ext_resource type="Texture2D" path="{SHEET}" id="1"]']
    for n in used:
        x, y, right, bottom = found[n]
        parts.append(f'[sub_resource type="AtlasTexture" id="frame_{n}"]\natlas = ExtResource("1")\nregion = Rect2({x}, {y}, {right - x}, {bottom - y})')
    animations = []
    for name, numbers, speed, again in moves:
        frames = ", ".join(f'{{\n"duration": 1.0,\n"texture": SubResource("frame_{n}")\n}}' for n in numbers)
        animations.append(f'{{\n"frames": [{frames}],\n"loop": {str(again).lower()},\n"name": &"{name}",\n"speed": {speed}.0\n}}')
    return {"animations.tres": "\n\n".join([*parts, f"[resource]\nanimations = [{', '.join(animations)}]"]).encode() + b"\n"}


def _number(text):
    """A steady id for a part of a Unity file: positive, 63 bits."""
    return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") >> 1 | 1


def for_unity(size, found, moves, pixels, per_unit, ids):
    """The sheet cut into sprites, a clip for each animation and a controller that starts with the first. ids: {file: the id it had}
    -> ({name: bytes}, {name: bytes} of the .meta files, {file: its id})"""
    files = [SHEET, *(f"{name}.anim" for name, *_ in moves), "animations.controller"]
    ids = {f: ids.get(f) or uuid.uuid4().hex for f in files}
    used = sorted({n for _, numbers, *_ in moves for n in numbers})
    sprite = {n: _number(f"sprite {n}") for n in used}
    rows, table = [], []
    for n in used:
        x, y, right, bottom = found[n]
        table += ["  - first:", f"      213: {sprite[n]}", f"    second: frame_{n}"]
        rows += ["    - serializedVersion: 2", f"      name: frame_{n}", "      rect:", "        serializedVersion: 2", f"        x: {x}", f"        y: {size[1] - bottom}", f"        width: {right - x}",
                 f"        height: {bottom - y}", "      alignment: 0", "      pivot: {x: 0.5, y: 0.5}", "      border: {x: 0, y: 0, z: 0, w: 0}", "      outline: []", "      physicsShape: []",
                 "      tessellationDetail: 0", "      bones: []", f"      spriteID: {hashlib.md5(f'frame {n}'.encode(), usedforsecurity=False).hexdigest()}", f"      internalID: {sprite[n]}",
                 "      vertices: []", "      indices: ", "      edges: []", "      weights: []"]
    side = max(size)
    metas = {f"{SHEET}.meta": "\n".join([
        "fileFormatVersion: 2", f"guid: {ids[SHEET]}", "TextureImporter:", "  internalIDToNameTable:", *table, "  serializedVersion: 13", "  mipmaps:", "    enableMipMap: 0", "    sRGBTexture: 1",
        f"  maxTextureSize: {next(s for s in (2048, 4096, 8192, 16384) if s >= side or s == 16384)}", "  textureSettings:", "    serializedVersion: 2", f"    filterMode: {0 if pixels else 1}", "    aniso: 1", "    wrapU: 1", "    wrapV: 1", "    wrapW: 1",
        "  spriteMode: 2", "  spriteExtrude: 1", "  spriteMeshType: 0", "  alignment: 0", "  spritePivot: {x: 0.5, y: 0.5}", f"  spritePixelsToUnits: {per_unit}", "  alphaUsage: 1", "  alphaIsTransparency: 1",
        "  textureType: 8", "  textureShape: 1", "  platformSettings:", "  - serializedVersion: 4", "    buildTarget: DefaultTexturePlatform",
        f"    maxTextureSize: {next(s for s in (2048, 4096, 8192, 16384) if s >= side or s == 16384)}", f"    textureCompression: {0 if pixels else 1}",
        "  spriteSheet:", "    serializedVersion: 2", "    sprites:", *rows, "    outline: []", "    physicsShape: []", ""])}
    out, states, machine = {}, [], _number("states")
    head = ["%YAML 1.1", "%TAG !u! tag:unity3d.com,2011:"]
    for i, (name, numbers, speed, again) in enumerate(moves):
        shown = [f"{{fileID: {sprite[n]}, guid: {ids[SHEET]}, type: 3}}" for n in numbers]
        out[f"{name}.anim"] = "\n".join([
            *head, "--- !u!74 &7400000", "AnimationClip:", "  m_ObjectHideFlags: 0", f"  m_Name: {name}", "  serializedVersion: 7", "  m_Legacy: 0", "  m_Compressed: 0", "  m_UseHighQualityCurve: 1",
            "  m_RotationCurves: []", "  m_CompressedRotationCurves: []", "  m_EulerCurves: []", "  m_PositionCurves: []", "  m_ScaleCurves: []", "  m_FloatCurves: []",
            "  m_PPtrCurves:", "  - serializedVersion: 2", "    curve:", *(line for k, one in enumerate(shown) for line in (f"    - time: {k / speed:.7g}", f"      value: {one}")),
            "    attribute: m_Sprite", "    path: ", "    classID: 212", "    script: {fileID: 0}", "    flags: 2", f"  m_SampleRate: {speed}", "  m_WrapMode: 0",
            "  m_Bounds:", "    m_Center: {x: 0, y: 0, z: 0}", "    m_Extent: {x: 0, y: 0, z: 0}",
            "  m_ClipBindingConstant:", "    genericBindings:", "    - serializedVersion: 2", "      path: 0", "      attribute: 0", "      script: {fileID: 0}", "      typeID: 212", "      customType: 23",
            "      isPPtrCurve: 1", "      isIntCurve: 0", "      isSerializeReferenceCurve: 0", "    pptrCurveMapping:", *(f"    - {one}" for one in shown),
            "  m_AnimationClipSettings:", "    serializedVersion: 2", "    m_StartTime: 0", f"    m_StopTime: {len(numbers) / speed:.7g}", f"    m_LoopTime: {int(again)}",
            "  m_EditorCurves: []", "  m_EulerEditorCurves: []", "  m_HasGenericRootTransform: 0", "  m_HasMotionFloatCurves: 0", "  m_Events: []", ""]).encode()
        state = _number(f"state {name}")
        states.append(state)
        out.setdefault("animations.controller", []).extend([
            f"--- !u!1102 &{state}", "AnimatorState:", "  serializedVersion: 6", "  m_ObjectHideFlags: 1", f"  m_Name: {name}", "  m_Speed: 1", "  m_Transitions: []", "  m_StateMachineBehaviours: []",
            f"  m_Position: {{x: 300, y: {i * 60}, z: 0}}", "  m_WriteDefaultValues: 1", f"  m_Motion: {{fileID: 7400000, guid: {ids[f'{name}.anim']}, type: 2}}"])
    out["animations.controller"] = "\n".join([
        *head, "--- !u!91 &9100000", "AnimatorController:", "  m_ObjectHideFlags: 0", "  m_Name: animations", "  serializedVersion: 5", "  m_AnimatorParameters: []", "  m_AnimatorLayers:",
        "  - serializedVersion: 5", "    m_Name: Base Layer", f"    m_StateMachine: {{fileID: {machine}}}", "    m_Mask: {fileID: 0}", "    m_Motions: []", "    m_Behaviours: []", "    m_BlendingMode: 0",
        "    m_SyncedLayerIndex: -1", "    m_DefaultWeight: 0", "    m_IKPass: 0", "    m_SyncedLayerAffectsTiming: 0", "    m_Controller: {fileID: 9100000}",
        f"--- !u!1107 &{machine}", "AnimatorStateMachine:", "  serializedVersion: 6", "  m_ObjectHideFlags: 1", "  m_Name: Base Layer", "  m_ChildStates:",
        *(line for i, s in enumerate(states) for line in ("  - serializedVersion: 1", f"    m_State: {{fileID: {s}}}", f"    m_Position: {{x: 300, y: {i * 60}, z: 0}}")),
        "  m_ChildStateMachines: []", "  m_AnyStateTransitions: []", "  m_EntryTransitions: []", "  m_StateMachineTransitions: {}", "  m_StateMachineBehaviours: []", "  m_AnyStatePosition: {x: 50, y: 20, z: 0}",
        "  m_EntryPosition: {x: 50, y: 120, z: 0}", "  m_ExitPosition: {x: 800, y: 120, z: 0}", "  m_ParentStateMachinePosition: {x: 800, y: 20, z: 0}", f"  m_DefaultState: {{fileID: {states[0]}}}",
        *out["animations.controller"], ""]).encode()
    for f, main in ((f, 9100000 if f.endswith("controller") else 7400000) for f in files[1:]):
        metas[f"{f}.meta"] = "\n".join(["fileFormatVersion: 2", f"guid: {ids[f]}", "NativeFormatImporter:", "  externalObjects: {}", f"  mainObjectFileID: {main}", ""])
    return out, {f: text.encode() for f, text in metas.items()}, ids


def made_for(style, files, cut, said, ids=None):
    """What the game's engine plays. ids: Unity's, from the last time. -> (files, .meta files, ids)"""
    sheet, size, found, moves = sheet_of(files, cut, said)
    engine = style.get("engine")
    if engine == "godot":
        return sheet | for_godot(found, moves), {}, {}
    if engine == "unity":
        made, metas, ids = for_unity(size, found, moves, style.get("look") == "pixel", style.get("tile_px") or 100, ids or {})
        return sheet | made, metas, ids
    return sheet | for_web(size, found, moves), {}, {}
