"""Works out the frames of a sprite sheet that comes without frame data: from the see-through gaps between them, or as a row of squares.
Also cuts a sheet into its pieces, on a grid or drawing by drawing."""
import io
import re

from PIL import Image, ImageChops

from . import AssetError

SMALLEST, MOST = 8, 64
MOST_PIECES = 2000
MOST_RUNS = 2_000_000  # stretches of drawn pixels, about 2 seconds of work
TOO_FINE = "This picture falls apart into too many specks. Cut it on a grid: give the frame size, like 32x32."


def _held(filled, step):
    """How much each frame of this width holds."""
    return [sum(filled[x:x + step]) for x in range(0, len(filled), step)]


def _step(filled, crossed):
    """The smallest frame size that cuts no drawing in two and leaves frames about as full as each other; the whole length when there is none."""
    size = len(filled)
    for count in range(min(MOST, size // SMALLEST), 1, -1):
        step = size // count
        if size % count == 0 and not any(crossed[step - 1::step]) and _alike(_held(filled, step)):
            return step
    return size


def _alike(held, least=0.4):
    """Whether at least two frames hold a drawing and all of them about as much. The last places of a sheet are often empty."""
    while held and not held[-1]:
        held.pop()
    return len(held) > 1 and min(held) >= max(held) * least


def _row_of_squares(filled, side):
    """Whether one row of drawings that touch, so there is no gap to see, is a row of square frames. A long one may have some empty frames: an effect starts from nothing."""
    held = _held(filled, side)
    return len(held) >= 5 and sum(map(bool, held)) >= len(held) * 0.6 or _alike(held, 0.1)


def frames(im):
    """(frame width, frame height, columns, rows) of an RGBA picture that looks like a sheet of frames, else None. A guess, to be checked by eye."""
    width, height = im.size
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] > 0 or max(width, height) > 8192:
        return None  # nothing see-through, so there are no gaps to go by
    solid = alpha.point(lambda a: 255 if a > 8 else 0)
    # Where a drawing goes on from one column or row into the next. Drawings of two frames may both reach the border: that is not crossing it.
    beside = ImageChops.darker(solid.crop((0, 0, width - 1, height)), solid.crop((1, 0, width, height))) if width > 1 else solid
    below = ImageChops.darker(solid.crop((0, 0, width, height - 1)), solid.crop((0, 1, width, height))) if height > 1 else solid
    across, down = _shadow(solid, 0), _shadow(solid, 1)
    w, h = _step(across, _shadow(beside, 0)), _step(down, _shadow(below, 1))
    if h == height and w > height and width % height == 0 and _row_of_squares(across, height):
        w = height
    elif h == height and w < width and h >= 3 * w and h % w == 0:
        h = w  # icons with no gap at all in one direction: that tall, a frame is rare
    elif w == width and h < height and w >= 3 * h and w % h == 0:
        w = h
    if (w, h) == (width, height) or max(w, h) > 3 * min(w, h):
        return None
    return w, h, width // w, height // h


def _shadow(solid, axis):
    """For every column (axis 0) or row (axis 1): whether anything is drawn in it."""
    size, data = solid.size, solid.tobytes()
    if axis:
        return [any(data[y * size[0]:(y + 1) * size[0]]) for y in range(size[1])]
    return [any(data[x::size[0]]) for x in range(size[0])]


def _drawings(im):
    """The box around every drawing that stands free of the others, in reading order. Boxes that overlap count as one drawing: a sword and its shine."""
    solid = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).tobytes()
    width, boxes, above = im.width, [], []  # above: the runs of the row before, as (start, end, number of its box)
    joined, runs = [], 0

    def top(n):
        while joined[n] != n:
            joined[n] = joined[joined[n]]
            n = joined[n]
        return n
    for y in range(im.height):
        row, first = [], 0
        for run in re.finditer(rb"\xff+", solid[y * width:(y + 1) * width]):
            start, end = run.span()
            while first < len(above) and above[first][1] < start:  # both rows go from left to right
                first += 1
            touching, i = set(), first
            while i < len(above) and above[i][0] <= end:  # corners touch too
                touching.add(top(above[i][2]))
                i += 1
            n = min(touching, default=len(boxes))
            if not touching:
                boxes.append([start, y, end, y + 1])
                joined.append(n)
            for other in touching | {n}:
                joined[other] = n
                a, b = boxes[n], boxes[other]
                boxes[n] = [min(a[0], b[0], start), min(a[1], b[1]), max(a[2], b[2], end), y + 1]
            row.append((start, end, n))
        above, runs = row, runs + len(row)
        if runs > MOST_RUNS:
            raise AssetError(TOO_FINE)
    boxes = [b for n, b in enumerate(boxes) if joined[n] == n]
    if len(boxes) > MOST_PIECES * 2:
        raise AssetError(TOO_FINE)
    done = False
    while not done:
        done, kept = True, []
        for b in sorted(boxes):
            hit = next((k for k in reversed(kept) if b[0] < k[2] and k[0] < b[2] and b[1] < k[3] and k[1] < b[3]), None)
            if hit:
                hit[:], done = [min(hit[0], b[0]), min(hit[1], b[1]), max(hit[2], b[2]), max(hit[3], b[3])], False
            else:
                kept.append(b)
        boxes = kept
    lines = []
    for b in sorted(boxes, key=lambda b: (b[1], b[0])):
        if lines and (b[1] + b[3]) / 2 < lines[-1][0][3]:  # its middle is beside the first of this line
            lines[-1].append(b)
        else:
            lines.append([b])
    return [tuple(b) for line in lines for b in sorted(line)]


HOW = "cut is frames, drawings, or a frame size like 32x32, with the space between frames and around the sheet if it has any: 16x16 gap 1 margin 2."


def boxes(im, cut, known=None):
    """Where the pieces of an RGBA sheet are, numbered from 1 in reading order: {number: (left, top, right, bottom)}. Empty places keep their number and are left out.
    cut: see HOW. known: the frame size its source states."""
    words = " ".join(cut.lower().split())
    if words == "drawings":
        if im.getchannel("A").getextrema()[0] > 8:
            raise AssetError("Nothing in this picture is see-through, so its drawings can't be told apart. Give the frame size, like 32x32.")
        found = dict(enumerate(_drawings(im), 1))
    else:
        gap = margin = 0
        if words == "frames":
            size = known or (frames(im) or ())[:2]
            if not size:
                raise AssetError("Can't tell the frame size of this sheet. Look at it and give the size, like 32x32, or cut it by its drawings.")
            w, h = size
        elif m := re.fullmatch(r"(\d{1,4}) ?x ?(\d{1,4})(?: gap (\d{1,3}))?(?: margin (\d{1,3}))?", words):
            w, h, gap, margin = (int(v or 0) for v in m.groups())
        else:
            raise AssetError(HOW)
        if min(w, h) < 1:
            raise AssetError(HOW)
        columns, rows = ((length - 2 * margin + gap) // (step + gap) for length, step in zip(im.size, (w, h), strict=True))
        if columns < 1 or rows < 1:
            raise AssetError(f"The sheet is only {im.width}x{im.height}px: no frame of {w}x{h}px fits.")
        if columns * rows > MOST_PIECES:
            raise AssetError(f"That makes {columns * rows} pieces, more than {MOST_PIECES}. Is the frame size right?")
        places = [(margin + x * (w + gap), margin + y * (h + gap)) for y in range(rows) for x in range(columns)]
        found = {n: (x, y, x + w, y + h) for n, (x, y) in enumerate(places, 1) if im.crop((x, y, x + w, y + h)).getchannel("A").getextrema()[1]}
    if not found:
        raise AssetError("There is nothing drawn in this picture.")
    if len(found) > MOST_PIECES:
        raise AssetError(f"That makes {len(found)} pieces, more than {MOST_PIECES}. Cut it on a grid: give the frame size, like 32x32.")
    return found


def chosen(found, pieces):
    """The pieces the user named, like '1-4, 9'. Empty: all. A range skips the empty places in it."""
    if not pieces.strip():
        return found
    numbers = []
    for part in pieces.split(","):
        m = re.fullmatch(r"\s*(\d{1,5})(?:\s*-\s*(\d{1,5}))?\s*", part)
        if not m or int(m[2] or m[1]) < int(m[1]):
            raise AssetError("pieces are numbers and ranges, like '1-4, 9'. asset_preview with the same cut shows the numbers.")
        there = [n for n in range(int(m[1]), min(int(m[2] or m[1]), max(found)) + 1) if n in found]
        if not there:
            raise AssetError(f"There is no piece {part.strip()}: the numbers go up to {max(found)}, and empty places are left out.")
        numbers += there
    return {n: found[n] for n in dict.fromkeys(numbers)}


def picture_in(files):
    """The one picture among an asset's files that can be cut, as RGBA."""
    names = [f for f in files if f.lower().endswith((".png", ".webp", ".gif", ".bmp", ".tga"))]
    if len(names) != 1:
        raise AssetError("Only a single picture can be cut, like a sprite sheet or a tileset.")
    try:
        im = Image.open(io.BytesIO(files[names[0]]))
        if im.width * im.height > 8192 * 8192:
            raise AssetError("This picture is too big to cut.")
        return im.convert("RGBA")
    except (OSError, ValueError) as e:
        raise AssetError(f"Can't read {names[0]}: {e}") from e


def pieces_of(files, cut, pieces="", known=None):
    """The pieces as their own pictures, {"001.png": bytes}, every pixel as it was."""
    im = picture_in(files)
    found = boxes(im, cut, known)
    width, out = max(3, len(str(max(found)))), {}
    for n, box in chosen(found, pieces).items():
        im.crop(box).save(data := io.BytesIO(), "PNG")
        out[f"{n:0{width}}.png"] = data.getvalue()
    return out
