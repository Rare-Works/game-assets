"""Six square pictures out of one wide sky, one for each side of a box around the game. Roblox takes a sky no other way. The wide file holds real light, and these don't, so it stays the default."""
import io
import math
import struct
import zlib
from array import array

from PIL import Image, ImageMath

from . import AssetError, exr

CUBE = "cube"  # the word in asset_place. With the engine behind it, it is kept with the slot, so asset_restore makes the same files
BIGGEST = 1024  # pixels along a side: Roblox takes no more, and six of them are 5 to 10 MB

# For each side: where the right, the lower edge and the middle of its picture point, with x to the right, y up and z to the viewer. The middle of the wide picture is the front, -z.
SIDES = {"front": ((1, 0, 0), (0, -1, 0), (0, 0, -1)), "right": ((0, 0, 1), (0, -1, 0), (1, 0, 0)), "back": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
         "left": ((0, 0, -1), (0, -1, 0), (-1, 0, 0)), "up": ((1, 0, 0), (0, 0, -1), (0, 1, 0)), "down": ((1, 0, 0), (0, 0, 1), (0, -1, 0))}


# The name of each side's file, and how far that picture is turned to the left. Tried out in each engine: Unity and three.js drew them, and Roblox's own sky has its edges like this.
NAMES = {
    "roblox": {"front": ("SkyboxFt", 0), "right": ("SkyboxLf", 0), "back": ("SkyboxBk", 0), "left": ("SkyboxRt", 0), "up": ("SkyboxUp", 90), "down": ("SkyboxDn", 270)},
    "unity": {"front": ("front", 0), "right": ("left", 0), "back": ("back", 0), "left": ("right", 0), "up": ("up", 0), "down": ("down", 0)},  # what Unity calls left is on the right
    "web": {"front": ("nx", 0), "right": ("pz", 0), "back": ("px", 0), "left": ("nz", 0), "up": ("py", 270), "down": ("ny", 90)},
    "other": {side: (side, 0) for side in SIDES}}
HOW = {
    "roblox": "Import the six in Studio, make a Sky object in Lighting, and give each of its properties the picture with that name: SkyboxFt, SkyboxLf and so on.",
    "unity": "Make a material with the shader Skybox/6 Sided and put each picture in the field of that name: left.png in Left, although it is the view to the right. Set Wrap Mode of all six to Clamp, or thin lines show at the edges. Then choose it in Window > Rendering > Lighting > Environment.",
    "web": "In three.js: scene.background = new THREE.CubeTextureLoader().setPath(folder).load(['px.png', 'nx.png', 'py.png', 'ny.png', 'pz.png', 'nz.png']), and its colorSpace = THREE.SRGBColorSpace.",
    "other": "They are named by where you look. The lower edge of up and the upper edge of down meet front."}


def width(data):
    return struct.unpack(">I", data[16:20])[0]


def form_for(engine):
    if engine in ("godot", "unreal"):
        raise AssetError(f"{engine.capitalize()} shows the wide sky as it is, with its real light, so leave format out: {'a PanoramaSkyMaterial takes it' if engine == 'godot' else 'imported, it becomes a cube by itself'}.")
    return f"{CUBE}-{engine if engine in NAMES else 'other'}"


def planes(data):
    """-> four grey pictures: red, green, blue and the shift the three share"""
    at = data.index(b"\n\n") + 2
    end = data.index(b"\n", at)
    said = data[at:end].split()
    if data[:2] != b"#?" or len(said) != 4 or said[0] != b"-Y" or said[2] != b"+X":
        raise ValueError("an hdr of another kind")
    high, wide, at = int(said[1]), int(said[3]), end + 1
    if not 0 < wide * high <= 8192 * 4096:
        raise ValueError("an hdr of a strange size")
    out = [bytearray() for _ in range(4)]
    for _ in range(high):
        if not (8 <= wide < 32768 and data[at:at + 2] == b"\2\2" and data[at + 2] << 8 | data[at + 3] == wide):  # not packed
            line = data[at:at + wide * 4]
            for part in range(4):
                out[part] += line[part::4]
            at += wide * 4
            continue
        at += 4
        for part in out:
            until = len(part) + wide
            while len(part) < until:
                n = data[at]
                if n > 128:
                    part += data[at + 1:at + 2] * (n - 128)
                    at += 2
                elif n:
                    part += data[at + 1:at + 1 + n]
                    at += 1 + n
                else:
                    raise ValueError("an hdr with a damaged line")
            if len(part) > until:
                raise ValueError("an hdr with a damaged line")
    if any(len(part) != wide * high for part in out):
        raise ValueError("an hdr that stops too early")
    return [Image.frombytes("L", (wide, high), bytes(part)) for part in out]


def seen(data, middle=.25, white=6.0):
    """The sky as a normal picture: its middle tone becomes a middle tone, and what is far brighter, like the sun, goes softly to white."""
    *colors, shift = planes(data)
    size = ImageMath.lambda_eval(lambda _: 2.0 ** (_["float"](_["e"]) - 136.0), e=shift)
    light = [ImageMath.lambda_eval(lambda _: _["float"](_["c"]) * _["s"], c=c, s=size) for c in colors]
    small = [c.resize((256, 128), Image.Resampling.BOX) for c in light]
    logs = [math.log(max(.2126 * r + .7152 * g + .0722 * b, 1e-6)) for r, g, b in zip(*(array("f", c.tobytes()) for c in small), strict=True)]
    rows = [math.cos((y + .5) / 128 * math.pi - math.pi / 2) for y in range(128)]  # the top and bottom rows are stretched, so they count less
    usual = math.exp(sum(v * rows[i // 256] for i, v in enumerate(logs)) / (256 * sum(rows)))
    gain = middle / usual

    def tone(_, c):
        v = _["c"] * gain
        v = v * (1 + v / white ** 2) / (1 + v)
        return _["convert"](_["min"](v, 1.0) ** (1 / 2.2) * 255 + .5, "L")
    return Image.merge("RGB", [ImageMath.lambda_eval(lambda _: tone(_, c), c=c) for c in light])


NET = 32  # squares along an edge; inside each the lines are taken as straight


def side(sky, name, size):
    across, down, middle = SIDES[name]
    wide, high = sky.size
    pad = wide // 4  # the picture goes on around the edge
    round_ = Image.new("RGB", (wide + 2 * pad, high))
    round_.paste(sky, (pad, 0))
    round_.paste(sky.crop((wide - pad, 0, wide, high)), (0, 0))
    round_.paste(sky.crop((0, 0, pad, high)), (wide + pad, 0))

    def where(a, b, near):
        x, y, z = (r * a + d * b + m for r, d, m in zip(across, down, middle, strict=True))
        u = (math.atan2(x, -z) / math.tau + .5) * wide
        if near is not None:
            u += round((near - u) / wide) * wide
        return u, (.5 - math.atan2(y, math.hypot(x, z)) / math.pi) * high
    net, cells = NET * (4 if name in ("up", "down") else 1), []
    step = size / net
    for j in range(net):
        for i in range(net):
            box = tuple(round(v * step) for v in (i, j, i + 1, j + 1))
            if box[0] == box[2] or box[1] == box[3]:
                continue
            a0, b0, a1, b1 = (2 * v / size - 1 for v in box)
            near = where((a0 + a1) / 2 + 1e-9, (b0 + b1) / 2 + 1e-9, None)[0]
            quad = [where(a, b, near) for a, b in ((a0, b0), (a0, b1), (a1, b1), (a1, b0))]
            cells.append((box, tuple(v for u, w in quad for v in (u + pad, w))))
    return round_.transform((size, size), Image.Transform.MESH, cells, Image.Resampling.BICUBIC)


def made(files, form, longest=0):
    """files with one wide sky in it -> {name: png}, named and turned the way the engine of form wants them"""
    if longest and not 16 <= longest <= 8192:
        raise AssetError("max_px goes from 16 to 8192.")
    (name, data), *more = files.items()
    if more:
        raise AssetError("A sky of several files can't become six pictures.")
    try:
        if name.lower().endswith((".hdr", ".exr")):
            if name.lower().endswith(".exr") and not exr.convertible(data):
                raise ValueError("an exr of a kind this tool can't read")
            sky = seen(exr.to_hdr(data) if name.lower().endswith(".exr") else data)
        else:
            sky = Image.open(io.BytesIO(data)).convert("RGB")
    except (ValueError, KeyError, IndexError, struct.error, zlib.error, OSError) as e:
        raise AssetError(f"This sky could not be made into six pictures: {e if isinstance(e, ValueError) else 'its file is damaged'}. Place it without format.") from e
    if sky.width != 2 * sky.height:
        raise AssetError(f"This sky is {sky.width} x {sky.height} pixels, and only one twice as wide as high goes all the way around. Place it without format.")
    size = min(sky.width // 4, longest or BIGGEST, BIGGEST)
    out = {}
    for where, (called, turn) in NAMES[form.removeprefix(f"{CUBE}-")].items():
        held = io.BytesIO()
        side(sky, where, size).rotate(turn).save(held, "PNG")
        out[f"{called}.png"] = held.getvalue()
    return out
