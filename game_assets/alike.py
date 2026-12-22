"""How much two pictures look alike, by color and shape. Worked out on this computer, with no AI model."""
from PIL import Image, ImageChops, ImageDraw

from . import AssetError

SIDE = 48


def opened(path):
    try:
        with Image.open(path) as im:
            return im.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise AssetError(f"Can't open the picture {path}: {e}") from e


def _without_background(im):
    """The thing itself: what is see-through goes, and so does a plain backdrop, found from the edges inward."""
    if im.getchannel("A").getextrema()[0] < 128:
        return im
    marked, gone = im.convert("RGB"), (255, 0, 254)
    edge = range(0, SIDE, 6)
    for spot in [p for n in edge for p in ((n, 0), (n, SIDE - 1), (0, n), (SIDE - 1, n))]:
        if marked.getpixel(spot) != gone:
            ImageDraw.floodfill(marked, spot, gone, thresh=36)
    backdrop = ImageChops.difference(marked, Image.new("RGB", marked.size, gone)).convert("L").point(lambda v: 255 if v else 0)
    left = backdrop.histogram()[255] / SIDE ** 2
    if 0.05 < left < 0.95:  # otherwise it was no backdrop: a wall of bricks is all picture
        im = im.copy()
        im.putalpha(backdrop)
    return im


def marks(im, thing=True):
    """What to compare a picture by. thing: it shows one thing, so its outline counts; not so for a texture or a background."""
    im = im.convert("RGBA")
    if thing:
        box = im.getchannel("A").getbbox()
        im = _without_background((im.crop(box) if box else im).resize((SIDE, SIDE), Image.LANCZOS))
        box = im.getchannel("A").point(lambda a: 255 if a > 127 else 0).getbbox()
        im = im.crop(box) if box else im
    im = im.resize((SIDE, SIDE), Image.LANCZOS)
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
