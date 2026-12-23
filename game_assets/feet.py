"""Keeps a character standing on the same spot when its picture is swapped: finds where the drawing ends below in the old and the new one."""
import io
from functools import wraps
from math import log
from statistics import median

from PIL import Image

from . import AssetError, sheets

KINDS = (".png", ".webp")


def _or_none(fn):
    """A sheet that can't be read as frames, like one with thousands of them, can't be compared. That is no reason to refuse the art."""
    @wraps(fn)
    def tried(*args):
        try:
            return fn(*args)
        except AssetError:
            return None
    return tried


def _picture(files):
    """(name, RGBA picture) when files is one still picture with something see-through, else None"""
    if len(files) != 1 or not next(iter(files)).lower().endswith(KINDS):
        return None
    name, content = next(iter(files.items()))
    try:
        im = Image.open(io.BytesIO(content))
        if getattr(im, "n_frames", 1) > 1 or im.width * im.height > 8192 * 8192:
            return None
        im = im.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    return (name, im) if im.getchannel("A").getextrema()[0] == 0 else None


def _grid(im):
    """The frame size it seems to have, as a cut; empty for a single drawing."""
    return "{}x{}".format(*grid) if (grid := sheets.frames(im)) else ""


def _boxes(size, cut):
    return sheets.boxes(Image.new("RGBA", size, "white"), cut) if cut else {1: (0, 0, *size)}


def _spots(im, boxes):
    """{number: (middle of the feet, the first row under them, height of the drawing)}, in each frame. A soft shadow is not the drawing."""
    solid, out = im.getchannel("A").point(lambda a: 255 if a > 127 else 0), {}
    for n, box in boxes.items():
        one = solid.crop(box)
        if drawn := one.getbbox():
            left, top, right, bottom = drawn
            low = one.crop((0, bottom - max(1, (bottom - top) // 8), one.width, bottom)).getbbox()
            out[n] = ((low[0] + low[2]) / 2, bottom, bottom - top)
    return out


@_or_none
def stand(files, cut=""):
    """Where the drawing of a slot stands, short enough for the manifest; None when that can't be said."""
    if not (got := _picture(files)):
        return None
    im = got[1]
    cut = cut or _grid(im)
    spots = _spots(im, _boxes(im.size, cut))
    return {"size": "{}x{}".format(*im.size), "cut": cut, "feet": " ".join(f"{n}:{x:g},{y},{h}" for n, (x, y, h) in spots.items())} if spots else None


@_or_none
def compare(stood, files, cut=""):
    """cut: how the slot's sheet is cut, when that is known for certain. -> {what is different, and how to put it right}, or None when the two can't be compared"""
    if not stood or not (got := _picture(files)):
        return None
    name, im = got
    size = tuple(int(n) for n in stood["size"].split("x"))
    old = {int(n): tuple(float(v) for v in at.split(",")) for n, _, at in (one.partition(":") for one in stood["feet"].split())}
    wide, high = im.width / size[0], im.height / size[1]
    before = _boxes(size, stood["cut"])
    if any(v * by % 1 for box in before.values() for v, by in zip(box, (wide, high, wide, high), strict=True)):
        return None  # another layout
    if not cut and (len(_boxes(im.size, _grid(im))) != len(before)):
        return None  # one is a sheet of frames and the other isn't
    now = {n: tuple(int(v * by) for v, by in zip(box, (wide, high, wide, high), strict=True)) for n, box in before.items()}
    spots = _spots(im, now)
    both = old.keys() & spots.keys()
    if not both:
        return None
    grown = median(spots[n][2] / old[n][2] for n in both)
    # A larger picture: the same drawing in more detail, or the same drawing with more air around it? Its height tells.
    detailed = wide == high != 1 and abs(log(grown / high)) <= abs(log(grown))
    by = high if detailed else 1
    dx, dy = (round(median(old[n][i] * by - spots[n][i] for n in both)) for i in (0, 1))
    width, height = (now if detailed else before)[min(both)][2:]
    left, top, *_ = (now if detailed else before)[min(both)]
    width, height = width - left, height - top
    # Less than half a pixel of the old picture, or than anyone sees in a large one, is no difference. Sideways, two poses always differ a little.
    if abs(dy) < max(1, by / 2, height / 100):
        dy = 0
    if abs(dx) < max(1, by / 2, width / 20):
        dx = 0
    return {"name": name, "im": im, "was": size, "from": now, "to": now if detailed else before, "size": im.size if detailed else size, "dx": dx, "dy": dy, "grown": grown / by,
            "off": bool(dx or dy) or not detailed and im.size != size}


def cut_off(found):
    """How many pixels of the drawing would fall outside its frame, at the worst side."""
    alpha, most = found["im"].getchannel("A").point(lambda a: 255 if a else 0), 0
    for n, box in found["from"].items():
        if drawn := alpha.crop(box).getbbox():
            left, top, right, bottom = found["to"][n]
            most = max(most, -(drawn[0] + found["dx"]), -(drawn[1] + found["dy"]), drawn[2] + found["dx"] - (right - left), drawn[3] + found["dy"] - (bottom - top))
    return most


def moved(found):
    """The new picture with its feet where the old ones were. Every frame moves by the same amount, so a jump stays a jump. -> {name: bytes}"""
    if (lost := cut_off(found)) > 0:
        raise AssetError(f"The drawing doesn't fit when its feet go to the old spot: {lost} px would be cut off. Nothing was replaced. Draw it smaller, or leave feet out and set the offset in the game.")
    out = found["im"].copy() if found["im"].size == found["size"] else Image.new("RGBA", found["size"])
    for n, box in found["from"].items():
        left, top, right, bottom = found["to"][n]
        frame = Image.new("RGBA", (right - left, bottom - top))
        frame.paste(found["im"].crop(box), (found["dx"], found["dy"]))
        out.paste(frame, (left, top))
    webp = found["name"].lower().endswith(".webp")
    out.save(data := io.BytesIO(), "WEBP" if webp else "PNG", **({"lossless": True, "exact": True} if webp else {}))
    return {found["name"]: data.getvalue()}


def told(found, done):
    """What to tell the user, as lines."""
    out, (w, h) = [], found["im"].size
    away = " and ".join(f"{abs(d)} px {less if d > 0 else more}" for d, less, more in ((-found["dy"], "lower", "higher"), (-found["dx"], "further right", "further left")) if d)
    if found["off"] and done:
        out.append("Its feet are where the old ones were" + (f": every frame moved by {found['dx']}, {found['dy']} px" if len(found["from"]) > 1 else f": the drawing moved by {found['dx']}, {found['dy']} px")
                   + (f", and the picture has its old size of {found['size'][0]}x{found['size'][1]} px again." if (w, h) != found["size"] else ".") + " The user's own file is unchanged.")
    elif found["off"]:
        what = (f"The new picture is {w}x{h} px and the old one was {found['was'][0]}x{found['was'][1]} px, so the drawing can stand somewhere else in the game."
                if (w, h) != found["size"] else f"The feet (or the base) are {away} than in the old picture, so it can float or sink in the game.")
        lost = cut_off(found)
        out.append(what + (f" Moving the drawing would cut {lost} px off, so the offset has to be set in the game." if lost > 0 else
                           " Tell the user, and with their yes call asset_finalize again with the same file and feet=true: the drawing moves inside its picture, and their file stays as it is."))
    if not 0.8 <= found["grown"] <= 1.25:
        out.append(f"It is drawn at about {found['grown']:.2g} times the size of the old one. That was left as it is.")
    return out
