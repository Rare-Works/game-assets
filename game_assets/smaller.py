"""Smaller files for a game that has to load over the web: pictures no longer than so many pixels, as jpg or webp, also the pictures inside a .glb, and sounds as mp3."""
import base64
import io
import math
import operator
import re
import wave
from array import array

import miniaudio
from PIL import Image, ImageOps

from . import AssetError, glb
from .sources import DATA_EXT

KINDS = {"jpg": ("JPEG", "image/jpeg"), "jpeg": ("JPEG", "image/jpeg"), "png": ("PNG", "image/png"), "webp": ("WEBP", "image/webp")}
FORMATS = ("jpg", "webp")  # what a picture can be turned into
MP3 = "mp3"  # what a sound can be turned into
EVEN, TRIM, WAV = "even", "trim", "wav"  # what else can be done to one
RATE, LOUD = 44100, 0.1  # LOUD: where even brings them all, 20 dB under the loudest a file can be, so most have room for their peaks
CLEAR = "clear"  # and an svg icon: without the solid square behind it


def _mp3(both, channels=None, rate=RATE):
    try:
        import lameenc  # only here: everything else works without it
    except ImportError as e:
        raise AssetError("format=mp3 needs lameenc, which is not installed. On Linux the user adds it to the command that starts this tool: uvx --with lameenc game-assets@latest. Until then, place the sound as it is.") from e
    if channels is None:
        both, channels = _channels(both)
    if channels > 2:
        raise AssetError("An mp3 can have only one or two channels. Leave format out to keep them all in a wav.")
    coder = lameenc.Encoder()
    coder.set_channels(channels)
    coder.set_in_sample_rate(rate)
    coder.set_bit_rate(80 if channels == 1 else 128)
    coder.set_quality(2)
    coder.silence()  # it must not write to the output an MCP client reads
    return bytes(coder.encode(both.tobytes()) + coder.flush())


def _channels(both):
    """Undo the generic decoder's duplication of mono samples."""
    left = both[::2]
    return (left, 1) if left == both[1::2] else (both, 2)


def _wav(both, channels=None, rate=RATE):
    if channels is None:
        both, channels = _channels(both)
    with wave.open(out := io.BytesIO(), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(both.tobytes())
    return out.getvalue()


def _decoded(data, title):
    """Left and right by turns, RATE of each a second."""
    try:
        return miniaudio.decode(data, sample_rate=RATE).samples
    except miniaudio.MiniaudioError as e:
        raise AssetError(f"{title} can't be read here, so it can't be changed. Place it as it is.") from e


def _flac(data, title):
    """Keep the channels and sample rate the generic decoder would change to stereo at 44.1 kHz."""
    try:
        expected = miniaudio.flac_get_info(data).num_frames
        decoded = miniaudio.flac_read_s16(data)
    except miniaudio.MiniaudioError as e:
        raise AssetError(f"{title} can't be read as FLAC.") from e
    # The decoder can return just the complete blocks of a truncated file. Zero in the header means unknown.
    if not decoded.num_frames or expected and decoded.num_frames != expected:
        raise AssetError(f"{title} can't be read in full. Try another FLAC file.")
    return decoded.samples, decoded.nchannels, decoded.sample_rate


def seconds(data):
    """How long a sound is, None when it can't be read here."""
    for read in (miniaudio.wav_get_info, miniaudio.flac_get_info, miniaudio.vorbis_get_info, miniaudio.mp3_get_info):
        try:
            return read(data).duration
        except miniaudio.MiniaudioError:
            continue
    return None


def _loudness(both, per_second=2 * RATE):
    """How loud the parts are in which something sounds, 0 to 1. Each tenth of a second counts, but not the silence between."""
    step = max(1, per_second // 10)
    held = [sum(map(operator.mul, part, part)) / len(part) for part in (both[i:i + step] for i in range(0, len(both), step))]
    held = [h for h in held if h > max(held) / 100]
    return math.sqrt(sum(held) / len(held)) / 32768


def sound(files, title, how, form=""):
    """The sounds as loud as each other (EVEN), without the silence before and after (TRIM). WAV and FLAC become WAV by default.
    -> (files, what was changed, in words)"""
    words, out, said = how.split(", "), {}, []
    for name, data in files.items():
        ext, before = name.rpartition(".")[2].lower(), len(said)
        both, channels, rate = _flac(data, title) if ext == "flac" else (_decoded(data, title), None, RATE)
        per_second = rate * (channels or 2)
        peak = max(max(both, default=0), -min(both, default=0)) if TRIM in words or EVEN in words else None
        if peak is not None and peak < 33:  # a thousandth of what fits
            raise AssetError(f"{title} is silent, so there is nothing to change. Choose another one.")
        if TRIM in words:
            step = max(1, rate // 100) * (channels or 2)  # a hundredth of a second, in whole frames
            heard = [i for i in range(0, len(both), step) if max(max(part := both[i:i + step]), -min(part)) > peak * 0.01]
            start, end = max(heard[0] - step, 0), min(heard[-1] + 5 * step, len(both))  # a little room, so nothing clicks
            if (cut := start / per_second) >= 0.05 or (len(both) - end) / per_second >= 0.05:
                said.append(f"{cut:.1f} s of silence cut from its start and {(len(both) - end) / per_second:.1f} s from its end")
                both = both[start:end]
        if EVEN in words:
            much = min(LOUD / _loudness(both, per_second), 0.97 * 32768 / peak)  # never so loud that it cracks
            if abs(much - 1) > 0.05:
                said.append(f"made {much:.1f} times louder" if much > 1 else f"made {1 / much:.1f} times quieter")
                # Every value it can have, negative ones from the end, as Python counts.
                each = [round(v * much) for v in range(peak + 1)] + [0] * (65536 - 2 * peak - 1) + [round(v * much) for v in range(-peak, 0)]
                both = array("h", map(each.__getitem__, both))
        if ext != "flac" and len(said) == before and (ext == "wav" or WAV not in words):
            out[name] = data
        elif form == MP3 or ext not in ("wav", "flac") and WAV not in words:
            out[f"{name.rpartition('.')[0]}.mp3"] = _mp3(both, channels, rate)
        else:
            out[f"{name.rpartition('.')[0]}.wav"] = _wav(both, channels, rate)
    return out, said


def as_mp3(files, title):
    """The sounds as mp3, 128 kbit a second in stereo and 80 in mono. One that would not get much smaller stays as it is."""
    out = {}
    for name, data in files.items():
        made = _mp3(_decoded(data, title))
        if len(made) > len(data) * 0.7:  # an ogg loses quality each time, so not for a little
            out[name] = data
        else:
            out[f"{name.rpartition('.')[0]}.mp3"] = made
    return out


def cleared(files, title):
    """An svg icon without the shape that fills its whole canvas, like the black square of game-icons.net. Only when that is the first thing it draws:
    the same rectangle further on, or in a clip path, is part of the drawing. One without such a square stays as it is."""
    out = {}
    for name, data in files.items():
        text = data.decode("utf-8", "replace") if name.endswith(".svg") else ""
        box = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text)
        w, h = map(re.escape, box.groups()) if box else ("", "")
        square = rf'<path\b[^>]*\bd="M0,? ?0h{w}v{h}H0z?"[^>]*?(?:/>|></path>)|<rect\b(?=[^>]*\bwidth="(?:{w}|100%)")(?=[^>]*\bheight="(?:{h}|100%)")[^>]*?(?:/>|></rect>)'
        # What can stand before it draws nothing by itself. A second <svg> or a <g> could move the shape, so those are not looked into.
        before = r"\A(?:\s|<\?.*?\?>|<!--.*?-->|<!DOCTYPE[^>]*>)*<svg\b[^>]*>(?:\s|<!--.*?-->|<title\b[^>]*>.*?</title>|<desc\b[^>]*>.*?</desc>|<metadata\b[^>]*>.*?</metadata>|<defs\b[^>]*/>|<defs\b[^>]*>.*?</defs>)*"
        first = re.match(rf"({before})({square})", text, re.I | re.S) if box else None
        # One that is moved, see-through or only an outline is not a square behind the drawing.
        if first and re.search(r"""\b(?:transform|opacity|fill-opacity|style|class|mask|clip-path)=|\bfill=["'](?:none|transparent)|\s[xy]=["'](?!0["'])""", first[2], re.I):
            first = None
        if not first:
            out[name] = data
            continue
        new = first[1] + text[first.end():]
        if not re.search(r"<(?:path|circle|rect|polygon|ellipse|g|use)\b", new):
            raise AssetError(f"{title} is nothing but a solid square, so there would be nothing left. Nothing was placed.")
        out[name] = new.encode()
    return out


def _shrunk(data, longest, kind, name, on_model=False):
    """on_model: its fourth channel can hold anything, like how shiny it is. -> the picture's bytes, the same ones when nothing had to change"""
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except (OSError, ValueError) as e:
        raise AssetError(f"Can't read {name}: {e}") from e
    same = KINDS[kind][0] == im.format
    if same and (not longest or max(im.size) <= longest):
        return data
    if getattr(im, "n_frames", 1) > 1:
        raise AssetError(f"{name} moves: it has {im.n_frames} frames, and only one would be left. Place it as it is.")
    if im.mode.startswith("I") or im.mode == "F":
        raise AssetError(f"{name} has 16 bits for each color, which would be lost. Place it as it is.")
    keep = {"icc_profile": im.info["icc_profile"]} if im.info.get("icc_profile") and im.mode != "CMYK" else {}
    im = ImageOps.exif_transpose(im)  # a photo can be stored on its side, with a note to turn it that is not kept
    if im.mode in ("P", "LA") or "transparency" in im.info:
        see = im.mode == "LA" or "transparency" in im.info
        im = im.convert("RGBA" if see else "RGB")
    see_through = "A" in im.mode and im.getchannel("A").getextrema()[0] < 255
    if kind in ("jpg", "jpeg"):
        if see_through:
            raise AssetError(f"{name} is see-through in places, and a jpg can't be. Use webp.")
        im = im.convert("RGB")
    if longest and max(im.size) > longest:
        scale = longest / max(im.size)
        size = [max(1, round(side * scale)) for side in im.size]
        # Pillow leaves the colors under see-through places out, which is right for a drawing: they must not bleed into its edges.
        im = Image.merge("RGBA", [c.resize(size, Image.LANCZOS) for c in im.split()]) if im.mode == "RGBA" and on_model else im.resize(size, Image.LANCZOS)
    im.save(out := io.BytesIO(), KINDS[kind][0], **keep, **({} if kind == "png" else {"quality": 88}))
    return out.getvalue()


def _colors(doc):
    """The numbers of the pictures that hold only colors. The others hold directions or how rough a surface is, which a jpg would change."""
    of = {n: t.get("source") for n, t in enumerate(doc.get("textures", []))}
    colors, others = set(), set()

    def look(some, name=""):
        if isinstance(some, dict):
            if name.endswith("Texture") and "index" in some:
                (colors if name in ("baseColorTexture", "emissiveTexture", "diffuseTexture") else others).add(of.get(some["index"]))
            for k, v in some.items():
                look(v, k)
        elif isinstance(some, list):
            for v in some:
                look(v)
    look(doc.get("materials", []))
    return colors - others


def _model(data, longest, name, form=""):
    doc, blob = glb.split(data)
    new, colors = {}, _colors(doc) if form == "jpg" else ()
    for n, image in enumerate(doc.get("images", [])):
        kind = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(image.get("mimeType"))
        if not kind or "bufferView" not in image:
            continue
        view = doc["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        old = bytes(blob[start:start + view["byteLength"]])
        small = _shrunk(old, longest, kind, f"a picture in {name}", True)
        if n in colors and kind == "png" and _full(small):  # its fourth channel would be lost, and a small flat one is smaller as png
            small = min(small, _shrunk(small, 0, "jpg", f"a picture in {name}", True), key=len)
        if small is not old:
            new[n] = (small, "image/jpeg" if small[:2] == b"\xff\xd8" else image["mimeType"])
    return glb.rebuilt(doc, blob, new) if new else data


def without_webp(data):
    """A .glb with its WebP pictures as PNG, for engines that don't read EXT_texture_webp in a model: Unity's importer leaves them out. The same bytes when it has none,
    or when it can't be written again: packed data (EXT_meshopt_compression), EXT_structural_metadata, or a picture that is a file of its own."""
    name, new = "EXT_texture_webp", {}
    if name.encode() not in data:
        return data
    doc, blob = glb.split(data)
    if any("extensions" in v for v in doc.get("bufferViews", [])) or len(doc.get("buffers", [])) > 1 or "EXT_structural_metadata" in doc.get("extensionsUsed", []):
        return data
    for n in {t["extensions"][name]["source"] for t in doc.get("textures", []) if name in t.get("extensions", {})}:
        image = doc["images"][n]
        if "bufferView" in image:
            view = doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            old = blob[start:start + view["byteLength"]]
        elif image.get("uri", "").startswith("data:"):
            old = base64.b64decode(image["uri"].partition(",")[2])
        else:
            return data
        with Image.open(io.BytesIO(old)) as im:
            im.save(out := io.BytesIO(), "PNG")
        if "bufferView" in image:
            new[n] = (out.getvalue(), "image/png")
        else:
            image |= {"uri": "data:image/png;base64," + base64.b64encode(out.getvalue()).decode(), "mimeType": "image/png"}
    for texture in doc.get("textures", []):
        if own := texture.get("extensions", {}).pop(name, None):
            texture["source"] = own["source"]
            if not texture["extensions"]:
                del texture["extensions"]
    for listed in ("extensionsUsed", "extensionsRequired"):
        if left := [e for e in doc.pop(listed, []) if e != name]:
            doc[listed] = left
    return glb.rebuilt(doc, blob, new)


def _full(data):
    """Whether a png has nothing see-through and 8 bits a color, so a jpg can hold it."""
    im = Image.open(io.BytesIO(data))
    return im.mode in ("RGB", "L") or im.mode == "P" and "transparency" not in im.info or im.mode == "RGBA" and im.getchannel("A").getextrema()[0] == 255


def _deep(data):
    """Whether a png has 16 bits for each point."""
    return data[:4] == b"\x89PNG" and len(data) > 24 and data[24] == 16 and data[25:26] == b"\0"


def made(files, longest=0, form=""):
    """files as {name: bytes}, with its pictures no longer than longest and turned into form."""
    if longest and not 16 <= longest <= 8192:
        raise AssetError("max_px goes from 16 to 8192.")
    if beside := [f for f in files if f.lower().endswith(tuple(f".{e}" for e in DATA_EXT))]:
        raise AssetError(f"This picture comes with {', '.join(beside)}, which says where its frames are, so another size or format would break them. Place it as it is.")
    out = {}
    several = sum(name.rpartition(".")[2].lower() in KINDS for name in files) > 1
    for name, data in files.items():
        stem, _, end = name.rpartition(".")
        if several and end.lower() == "png" and _deep(data):
            out[name] = data  # the height map of a surface: the maps beside it can still be made smaller
        elif end.lower() == "glb":
            out[name] = _model(data, longest, name, form) if longest or form else data
        elif end.lower() in KINDS:
            to = form or end.lower()
            out[f"{stem}.{to}" if form else name] = _shrunk(data, longest, to, name)
        else:
            out[name] = data
    return out
