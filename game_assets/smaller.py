"""Smaller pictures for a game that has to load over the web: no longer than so many pixels, as jpg or webp, also the pictures inside a .glb."""
import io
import re

from PIL import Image, ImageOps

from . import AssetError, glb
from .sources import DATA_EXT

KINDS = {"jpg": ("JPEG", "image/jpeg"), "jpeg": ("JPEG", "image/jpeg"), "png": ("PNG", "image/png"), "webp": ("WEBP", "image/webp")}
FORMATS = ("jpg", "webp")  # what a picture can be turned into
CLEAR = "clear"  # and an svg icon: without the solid square behind it


def cleared(files, title):
    """An svg icon without the shape that fills its whole canvas, like the black square of game-icons.net. Only when that is the first thing it draws:
    the same rectangle further on, or in a clip path, is part of the drawing."""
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
        new = first[1] + text[first.end():] if first else text
        if not first or not re.search(r"<(?:path|circle|rect|polygon|ellipse|g|use)\b", new):
            raise AssetError(f"{title} has no solid square behind it that can be taken out. Nothing was placed.")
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


def _model(data, longest, name):
    doc, blob = glb.split(data)
    new = {}
    for n, image in enumerate(doc.get("images", [])):
        kind = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(image.get("mimeType"))
        if not kind or "bufferView" not in image:
            continue
        view = doc["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        old = bytes(blob[start:start + view["byteLength"]])
        if (small := _shrunk(old, longest, kind, f"a picture in {name}", True)) is not old:
            new[n] = (small, image["mimeType"])
    return glb.rebuilt(doc, blob, new) if new else data


def made(files, longest=0, form=""):
    """files as {name: bytes}, with its pictures no longer than longest and turned into form."""
    if longest and not 16 <= longest <= 8192:
        raise AssetError("max_px goes from 16 to 8192.")
    if beside := [f for f in files if f.lower().endswith(tuple(f".{e}" for e in DATA_EXT))]:
        raise AssetError(f"This picture comes with {', '.join(beside)}, which says where its frames are, so another size or format would break them. Place it as it is.")
    out = {}
    for name, data in files.items():
        stem, _, end = name.rpartition(".")
        if end.lower() == "glb":
            out[name] = _model(data, longest, name) if longest else data
        elif end.lower() in KINDS:
            to = form or end.lower()
            out[f"{stem}.{to}" if form else name] = _shrunk(data, longest, to, name)
        else:
            out[name] = data
    return out
