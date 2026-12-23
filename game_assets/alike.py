"""How much two pictures look alike, by color and shape. Worked out on this computer, with no AI model."""
import math
import re

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter

from . import AssetError

SIDE = 48
# What people mean by these; the web's own colors of the same name are different, its brown is a red. All other names are the web's.
COLORS = {"red": "#c8281e", "orange": "#e8821e", "yellow": "#f0c828", "green": "#3c9a3c", "turquoise": "#2fb5a8", "blue": "#2f62c8", "purple": "#7d3cb4", "pink": "#ee7db4", "brown": "#7a4a25", "beige": "#d8c49a",
          "gold": "#d2a02d", "white": "#f4f4f4", "gray": "#808080", "grey": "#808080", "black": "#161616"}


def opened(path):
    try:
        with Image.open(path) as im:
            return im.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise AssetError(f"Can't open the picture {path}: {e}") from e


def color_of(said):
    """A name like "red", "dark green" or "teal", or a code like #a0522d. -> (red, green, blue)"""
    name = " ".join(said.lower().split())
    shade, _, rest = name.partition(" ")
    for name, mix in ((name, None), (rest, {"dark": (0, 0.45), "light": (255, 0.5), "pale": (255, 0.6), "bright": (255, 0.1)}.get(shade))):
        code = COLORS.get(name) or (f"#{name}" if re.fullmatch(r"[0-9a-f]{6}", name) else name.replace(" ", ""))
        try:
            rgb = ImageColor.getrgb(code)[:3]
        except ValueError:
            continue
        if mix or name != rest:
            return tuple(round(v + (mix[0] - v) * mix[1]) for v in rgb) if mix else rgb
    raise AssetError(f"No color is called {said}. Use a name like red, dark green or teal, or a code like #a0522d.")


def _seen(rgb):
    """The color the way eyes tell colors apart (OKLab): how light, how red or green, how yellow or blue."""
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255 for c in rgb))
    x, y, z = (v ** (1 / 3) for v in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return 100 * (0.2104542553 * x + 0.7936177850 * y - 0.0040720468 * z), 300 * (1.9779984951 * x - 2.4285922050 * y + 0.4505937099 * z), 300 * (0.0259040371 * x + 0.7827717662 * y - 0.8086757660 * z)


def much_of(im, rgb, thing=True):
    """How much of what a picture shows has this color, 0 to 1. The lit and the dark side of a red barrel are both red."""
    im = _thing(im) if thing else im.convert("RGBA").resize((SIDE, SIDE), Image.LANCZOS)
    light, red, yellow = _seen(rgb)
    strong = math.hypot(red, yellow)
    im.putalpha(im.getchannel("A").point(lambda a: 255 if a > 127 else 0))
    share = all_of_it = 0
    for count, (*color, there) in im.quantize(48, Image.Quantize.FASTOCTREE).convert("RGBA").getcolors(SIDE * SIDE):
        if there > 127:
            l, r, y = _seen(color)
            if strong > 20:  # a red one: which color it is counts most, how light it is much less. Orange is no red, and neither is black.
                other = math.hypot(r, y)
                tint = math.sqrt(max(0, (r - red) ** 2 + (y - yellow) ** 2 - (other - strong) ** 2))
                away = math.hypot(0.35 * (l - light), (0.9 if other < strong else 0.3) * (other - strong), 1.7 * tint)
            else:  # black, gray and white differ in how light they are
                away = math.hypot(l - light, r - red, y - yellow)
            all_of_it += count
            share += count * max(0, 1 - away / 45)
    return share / all_of_it if all_of_it else 0


def _without_background(im):
    """The thing itself: what is see-through goes, and so does a plain backdrop, found from the edges inward."""
    if im.getchannel("A").getextrema()[0] < 128:
        return im
    marked, gone, (right, low) = im.convert("RGB"), (255, 0, 254), (im.width - 1, im.height - 1)
    for spot in [p for x in range(0, im.width, 6) for p in ((x, 0), (x, low))] + [p for y in range(0, im.height, 6) for p in ((0, y), (right, y))]:
        if marked.getpixel(spot) != gone:
            ImageDraw.floodfill(marked, spot, gone, thresh=36)
    thing = ImageChops.difference(marked, Image.new("RGB", marked.size, gone)).convert("L").point(lambda v: 255 if v else 0)
    thing = thing.filter(ImageFilter.MinFilter(3))  # its edge is mixed with the backdrop
    if not 0.05 < thing.histogram()[255] / (im.width * im.height) < 0.95:
        return im  # it was no backdrop: a wall of bricks is all picture
    im = im.copy()
    im.putalpha(thing)
    return im


def _cropped(im):
    box = im.getchannel("A").point(lambda a: 255 if a > 127 else 0).getbbox()
    return im.crop(box) if box else im


def _fitted(im):
    """As large as fits in the square, not stretched: a sword stays long."""
    scale = SIDE / max(im.size)
    return im.resize((max(round(im.width * scale), 1), max(round(im.height * scale), 1)), Image.LANCZOS)


def _thing(im):
    """What a picture shows, without its backdrop, in the middle of a square."""
    im = _fitted(_cropped(_without_background(_fitted(_cropped(im.convert("RGBA"))))))
    square = Image.new("RGBA", (SIDE, SIDE))
    square.paste(im, ((SIDE - im.width) // 2, (SIDE - im.height) // 2))
    return square


def marks(im, thing=True):
    """What to compare a picture by. thing: it shows one thing, so its outline counts; not so for a texture or a background."""
    im = _thing(im) if thing else im.convert("RGBA").resize((SIDE, SIDE), Image.LANCZOS)
    solid = [a > 127 for a in im.getchannel("A").tobytes()]
    hsv, colors, count = im.convert("RGB").convert("HSV").tobytes(), {}, max(sum(solid), 1)
    for n, there in enumerate(solid):
        if there:
            hue, strong, light = hsv[n * 3:n * 3 + 3]
            color = (hue // 22 if strong > 40 and light > 40 else "grey", light // 86)
            colors[color] = colors.get(color, 0) + 1 / count
    outline = [a > 127 for a in im.getchannel("A").resize((16, 16), Image.LANCZOS).tobytes()] if thing else None
    return colors, outline


def far(a, b):
    """0 for the same picture, up to 2."""
    colors = 1 - sum(min(share, b[0].get(color, 0)) for color, share in a[0].items())
    return colors + (sum(x != y for x, y in zip(a[1], b[1], strict=True)) / 256 if a[1] and b[1] else 0)
