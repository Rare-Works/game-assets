"""Works out the frames of a sprite sheet that comes without frame data: from the see-through gaps between them, or as a row of squares.
Also cuts a sheet into its pieces, on a grid or drawing by drawing."""
import io
import json
import re
from array import array

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from . import AssetError

SMALLEST, MOST = 8, 64
PARTS = "parts.json"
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


def on_tiles(im, guess, tile):
    """The guess, or frames as big as the tiles of its pack when no square was seen: a small character fills its square badly, so gaps lie."""
    if not 8 <= tile <= 128 or guess and guess[0] == guess[1] or im.width % tile or im.height % tile or im.size == (tile, tile):
        return guess
    across, down = im.width // tile, im.height // tile
    solid = im.getchannel("A")
    if across * down > MOST or solid.getextrema()[0] > 0:
        return guess
    held = [bool(solid.crop((x * tile, y * tile, (x + 1) * tile, (y + 1) * tile)).getextrema()[1]) for y in range(down) for x in range(across)]
    return (tile, tile, across, down) if sum(held) >= len(held) * 0.6 else guess


def listed(files):
    """The frames in the list beside a sheet, a .json as many packers write it: [(x, y, width, height, name, whether it lies on its side)], [] when there is none that can be read."""
    for name, data in files.items():
        if not name.lower().endswith(".json"):
            continue
        try:
            whole = json.loads(data)
            some = whole["frames" if "frames" in whole else "parts"]  # the parts of an interface kit
            some = [{"name": k} | v for k, v in some.items()] if isinstance(some, dict) else some
            found = []
            for f in some:
                r = f.get("rectangle") or f.get("frame") or f  # some write the numbers straight into it
                w, h = int(r.get("width", r.get("w"))), int(r.get("height", r.get("h")))
                found.append((int(r["x"]), int(r["y"]), *((h, w) if f.get("rotated") is True else (w, h)), str(f.get("name", f.get("filename", ""))), f.get("rotated") is True))
        except (ValueError, LookupError, TypeError, AttributeError):
            continue
        if found:
            return found
    return []


def stated(files):
    """What that list says when all frames are one size on one grid: ((frame width, frame height), [(x, y, name)]), else None"""
    found = listed(files)
    sizes = {f[2:4] for f in found}
    if len(sizes) == 1 and not any(f[5] for f in found) and min(size := sizes.pop()) > 0 and all(x % size[0] == 0 and y % size[1] == 0 for x, y, *_ in found):
        return size, [(x, y, name) for x, y, _, _, name, _ in found]
    return None


def by_list(files, size):
    """For a sheet whose frames are listed but not all of one size on one grid. size: of the picture.
    -> (the cut that takes each of them out, their names, how many lie outside the picture), or None"""
    found = listed(files)
    if not found or stated(files):
        return None
    if turned := sum(f[5] for f in found):  # packers turn them different ways, so turning them back would be a guess
        raise AssetError(f"{turned} of the {len(found)} frames in the list of this sheet lie on their side to save room, so pieces would come out sideways. Place it without cut: the list comes along, and an engine that reads it turns them upright.")
    there = [f for f in found if min(f[:2]) >= 0 and min(f[2:4]) > 0 and f[0] + f[2] <= size[0] and f[1] + f[3] <= size[1]]
    return "box " + " ".join(",".join(map(str, f[:4])) for f in there) if there else "", [f[4] for f in there], len(found) - len(there)


def _grid(words):
    """"16x16 gap 1 margin 2" -> (width, height, gap across, gap down, margin across, margin down). "gap 1x0": another one across than down. None for a cut that is no grid."""
    m = re.fullmatch(r"(\d{1,4}) ?x ?(\d{1,4})(?: gap (\d{1,3})(?:x(\d{1,3}))?)?(?: margin (\d{1,3})(?:x(\d{1,3}))?)?", words)
    if not m:
        return None
    w, h, across, down, left, top = m.groups()
    return int(w), int(h), int(across or 0), int(down or across or 0), int(left or 0), int(top or left or 0)


def enlarged(im):
    """How many times bigger pixel art was saved than it was drawn: 3 when every pixel is a block of 3x3. 1 for anything else."""
    if im.width * im.height > 4_000_000 or len(im.getcolors(300) or range(300)) >= 300:  # not pixel art
        return 1
    for k in (8, 6, 5, 4, 3, 2):
        if im.width % k == 0 and im.height % k == 0 and min(im.size) // k >= 8:
            small = im.resize((im.width // k, im.height // k), Image.NEAREST)
            if small.getcolors(3) is None and small.resize(im.size, Image.NEAREST).tobytes() == im.tobytes():
                return k
    return 1


def strips(im):
    """{side: how many pixels} of plain white along one side of a picture, left there by mistake. White on both sides is part of the drawing."""
    if im.getchannel("A").getextrema()[0] < 255 or min(im.size) < 32:
        return {}
    grey, out = im.convert("RGB").convert("L"), {}
    box = grey.point(lambda v: 0 if v > 250 else 255).getbbox()
    if not box:
        return {}
    for (one, near), (other, far) in ((("left", box[0]), ("right", im.width - box[2])), (("top", box[1]), ("bottom", im.height - box[3]))):
        if max(near, far) >= 4 and not min(near, far):
            out[one if near else other] = max(near, far)
    return out


def hint(asset):
    """What is known about the frames of an asset's sheet: the size its source states, else how big the tiles of its pack are, else 0."""
    return asset.ref.get("frame") or asset.pack_tile_px or asset.tile_px


def frame_of(im, known=None):
    """(frame width, frame height, columns, rows) or None: the one answer for looking at a sheet, cutting it and making animations of it. known: see hint."""
    if known and not isinstance(known, int):
        return *known[:2], im.width // known[0], im.height // known[1]
    return on_tiles(im, frames(im), known or 0)


def columns_of(im, cut, known=None):
    """How many places a grid has in a row, 0 for a cut that is no grid."""
    words = " ".join(cut.lower().split())
    size = (frame_of(im, known) or ())[:2] if words == "frames" else ()
    if grid := _grid(words):
        w, _, gap, _, margin, _ = grid
        return (im.width - 2 * margin + gap) // (w + gap)
    return im.width // size[0] if size else 0


def _shadow(solid, axis):
    """For every column (axis 0) or row (axis 1): whether anything is drawn in it."""
    size, data = solid.size, solid.tobytes()
    if axis:
        return [any(data[y * size[0]:(y + 1) * size[0]]) for y in range(size[1])]
    return [any(data[x::size[0]]) for x in range(size[0])]


def _parts(im, most=MOST_PIECES * 2):
    """Everything drawn that stands free of the rest. -> ({part: box}, every run of drawn pixels as y, start, end, part, what each part belongs to, a function that looks that up)"""
    solid = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).tobytes()
    width, boxes, above = im.width, [], []  # above: the runs of the row before, as (start, end, number of its box)
    joined, drawn, runs = [], array("i"), 0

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
            drawn.extend((y, start, end, n))
        above, runs = row, runs + len(row)
        if runs > MOST_RUNS:
            raise AssetError(TOO_FINE)
    parts = [n for n in range(len(boxes)) if joined[n] == n]
    if most and len(parts) > most:
        raise AssetError(TOO_FINE)
    return {n: boxes[n] for n in parts}, drawn, joined, top


def _drawings(im, apart=False):
    """The box around every drawing, in reading order. Parts whose boxes overlap by a tenth or more are one drawing: a sword and its shine.
    apart: every loose part is one, except a speck in the box of a part a hundred times its size.
    -> ([(box, number of the drawing)], the runs and the function of _parts)"""
    alone, drawn, joined, top = _parts(im)
    specks = {}
    open_ = []  # those that reach as far right as the one looked at
    for n in sorted(alone, key=alone.get):
        b = alone[n]
        open_ = [k for k in open_ if alone[k][2] > b[0]]
        for k in open_:
            a = alone[k]
            wide, high = min(a[2], b[2]) - b[0], min(a[3], b[3]) - max(a[1], b[1])
            (small, one), (big, other) = sorted((((a[2] - a[0]) * (a[3] - a[1]), k), ((b[2] - b[0]) * (b[3] - b[1]), n)))
            if high <= 0 or wide * high * 10 < small:
                continue
            if not apart:
                joined[top(n)] = top(k)
            elif small * 100 <= big:
                found = (-wide * high, big, other)
                specks[one] = min(specks.get(one, found), found)  # of the part it lies in most, then the smallest, not of all of them
        open_.append(n)
    for one, (_, _, other) in specks.items():
        joined[top(one)] = top(other)
    whole = {}
    for n in alone:
        a, b = whole.get(top(n), alone[n]), alone[n]
        whole[top(n)] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
    lines = []
    for b, n in sorted(((tuple(b), n) for n, b in whole.items()), key=lambda d: (d[0][1], d[0][0])):
        if lines and (b[1] + b[3]) / 2 < lines[-1][0][0][3]:  # its middle is beside the first of this line
            lines[-1].append((b, n))
        else:
            lines.append([(b, n)])
    return [d for line in lines for d in sorted(line)], drawn, top


def _around(im, points):
    """The drawing someone drew a rough line around. Parts mostly inside come whole and the others stay out, unless the drawing itself goes on across the line: then it is cut there.
    points: corners of the line, or two for a box. -> (the picture with only that in it, its box)"""
    if len(points) == 2:
        (a, b), (c, d) = points
        points = [(a, b), (c, b), (c, d), (a, d)]
    area = Image.new("L", im.size)
    ImageDraw.Draw(area).polygon(points, fill=255, outline=255)
    if im.info.get(SCAN):  # the paper goes on under everything, so the line itself is where the drawing ends
        out = Image.new("RGBA", im.size)
        out.paste(off_paper(im, area), mask=area)
        return out, out.getchannel("A").getbbox()
    _, drawn, _, top = _parts(im)
    inside, size, within = area.tobytes(), {}, {}
    runs = [(drawn[i] * im.width + drawn[i + 1], drawn[i] * im.width + drawn[i + 2], top(drawn[i + 3])) for i in range(0, len(drawn), 4)]
    for start, end, n in runs:
        size[n] = size.get(n, 0) + end - start
        within[n] = within.get(n, 0) + inside.count(255, start, end)
    everything, keep = sum(within.values()), bytearray(len(inside))
    for start, end, n in runs:
        main = within[n] * 2 >= everything  # most of what is inside the line: the drawing that is meant, grown together with others
        if within[n] and within[n] >= size[n] * (0.75 if main else 0.5):
            keep[start:end] = b"\xff" * (end - start)
        elif main:
            keep[start:end] = inside[start:end]
    keep = Image.frombytes("L", im.size, bytes(keep))
    out = Image.new("RGBA", im.size)
    out.paste(im, mask=keep)
    return out, keep.getbbox()


SCAN = "scan"  # a photo or a scanned print: never see-through, and its paper is no one color


def off_paper(im, inside=None):
    """A drawing on a scanned page without the paper around it: what is about the color of the paper and joined to the edge goes, and paper inside the drawing stays.
    inside: a mask of the part that counts, all of it by itself. The same picture when that edge isn't nearly all one plain color."""
    inside = inside or Image.new("L", im.size, 255)
    if min(im.size) < 8 or not inside.getbbox():
        return im
    soft = im.convert("RGB").filter(ImageFilter.BoxBlur(1))  # jpg leaves specks around every line
    few = (max(8, im.width * 600 // max(600, *im.size)), max(8, im.height * 600 // max(600, *im.size)))  # enough to see what lies along the edge
    small, within = soft.resize(few), inside.resize(few, Image.NEAREST)
    if not within.getbbox():  # what counts is smaller than the steps this looks in
        small, within = (some.crop(inside.getbbox()) for some in (soft, inside))
        few = small.size
    rim = ImageChops.subtract(within, ImageOps.expand(within, 1).filter(ImageFilter.MinFilter(3)).crop((1, 1, few[0] + 1, few[1] + 1)))
    rim = rim if rim.getbbox() else within
    edge = [c for c, on in zip(small.get_flattened_data(), rim.get_flattened_data(), strict=True) if on]
    paper = tuple(sorted(c[k] for c in edge)[len(edge) // 2] for k in range(3))
    if sum(max(abs(a - b) for a, b in zip(c, paper, strict=True)) < NEAR_PAPER for c in edge) < 0.85 * len(edge):
        return im
    away = ImageChops.difference(soft, Image.new("RGB", im.size, paper)).split()
    same = ImageChops.lighter(ImageChops.lighter(away[0], away[1]), away[2]).point(lambda d: 255 if d < NEAR_PAPER else 0)
    same.paste(255, mask=ImageChops.invert(inside))
    room = ImageOps.expand(same, 1, 255)  # a frame around it joins all of the edge
    _, runs, _, top = _parts(Image.merge("RGBA", [room] * 4), most=0)  # much faster than a flood fill on a big scan
    gone, outside = bytearray(room.width * room.height), top(runs[3])
    for i in range(0, len(runs), 4):
        if top(runs[i + 3]) == outside:
            start, end = runs[i] * room.width + runs[i + 1], runs[i] * room.width + runs[i + 2]
            gone[start:end] = b"\xff" * (end - start)
    gone = Image.frombytes("L", room.size, bytes(gone)).crop((1, 1, im.width + 1, im.height + 1)).filter(ImageFilter.MedianFilter(5))  # and no specks of the paper
    if gone.getextrema()[0]:
        return im  # nothing but paper
    out = im.copy()
    out.paste((0, 0, 0, 0), mask=gone)
    return out


NEAR_PAPER = 45


def keyed(im):
    """The picture with its plain background color taken out, as old sheets have one, cyan or white, in place of see-through. The same picture when it has none.
    The color must be in at least three corners and along most of the border, and only what is joined to the border goes: a white eye stays."""
    if im.info.get(SCAN):
        return off_paper(im)
    if im.getchannel("A").getextrema()[0] <= 8 or min(im.size) < 3:
        return im
    w, h = im.size
    plain = im.convert("RGB")
    corners = [plain.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    color = max(corners, key=corners.count)
    edge = [*plain.crop((0, 0, w, 1)).get_flattened_data(), *plain.crop((0, h - 1, w, h)).get_flattened_data(), *plain.crop((0, 0, 1, h)).get_flattened_data(), *plain.crop((w - 1, 0, w, h)).get_flattened_data()]
    if corners.count(color) < 3 or edge.count(color) < 0.7 * len(edge):
        return im
    same = ImageChops.difference(plain, Image.new("RGB", im.size, color)).convert("RGB").split()
    same = ImageChops.lighter(ImageChops.lighter(same[0], same[1]), same[2]).point(lambda d: 255 if d < 9 else 0)
    if max(color) - min(color) < 150:  # white, black or gray is also in drawings: only what the border reaches
        room = Image.new("L", (w + 2, h + 2), 255)  # a frame around it joins all of the border
        room.paste(same, (1, 1))
        ImageDraw.floodfill(room, (0, 0), 128)
        same = room.crop((1, 1, w + 1, h + 1)).point(lambda v: 255 if v == 128 else 0)
    if same.getextrema()[0]:
        return im  # nothing but that color
    out = im.copy()
    out.paste((0, 0, 0, 0), mask=same)
    return out


HOW = "cut is frames, drawings, or a frame size like 32x32, with the space between frames and around the sheet if it has any: 16x16 gap 1 margin 2, or gap 1x0 margin 4x2 when it is another one across than down. Or box x,y,width,height for exactly that, more of them after a space. Or around and rough points, like around 10,20 90,140: the drawing inside that box, or inside a line with more points. Or parts, or parts around and points: every loose part by itself, to move them one by one."


def boxes(im, cut, known=None):
    return cut_up(im, cut, known)[0]


def cut_up(im, cut, known=None):
    """-> (where the pieces are, take(numbers): the picture of those pieces together, every pixel as it was).
    Where the pieces of an RGBA sheet are, numbered from 1 in reading order: {number: (left, top, right, bottom)}. Empty places keep their number and are left out.
    cut: see HOW. known: see hint."""
    words, others = " ".join(cut.lower().split()), None
    if line := re.fullmatch(r"(?:parts )?around((?: \d{1,4},\d{1,4}){2,200})", words):
        im, box = _around(im, [tuple(map(int, p.split(","))) for p in line[1].split()])
        found = {1: box} if box else {}
    apart = words.startswith("parts") and (line or words == "parts")
    if line and not (apart and found):
        pass
    elif words.startswith("box "):
        found = {}
        for n, one in enumerate(words.split()[1:], 1):
            if not (m := re.fullmatch(r"(\d{1,5}),(\d{1,5}),(\d{1,5}),(\d{1,5})", one)):
                raise AssetError("box takes x,y,width,height without spaces, like box 10,20,64,48, and more of them after a space.")
            x, y, w, h = map(int, m.groups())
            if min(w, h) < 1 or x + w > im.width or y + h > im.height:
                raise AssetError(f"box {one} is not all inside the picture, which is {im.width}x{im.height}px. It says x,y,width,height.")
            if im.crop((x, y, x + w, y + h)).getchannel("A").getextrema()[1]:
                found[n] = (x, y, x + w, y + h)
    elif words == "drawings" or apart:
        im = keyed(im)
        if im.getchannel("A").getextrema()[0] > 8 and im.info.get(SCAN):
            raise AssetError("What is around the drawings here isn't one plain color, so they can't be told apart. Say where the one you want is: cut='around 120,40 300,60 310,400 100,380', a line around it with as many points as it needs.")
        if im.getchannel("A").getextrema()[0] > 8:
            raise AssetError("Nothing in this picture is see-through and it has no plain background color, so its drawings can't be told apart. Give the frame size, like 32x32.")
        drawings, drawn, top = _drawings(im, apart)
        found = {n: box for n, (box, _) in enumerate(drawings, 1)}
        numbers = {drawing: n for n, (_, drawing) in enumerate(drawings, 1)}
        runs = {}  # piece: its runs, only looked up when boxes overlap

        def others(n, box):
            """The runs of the other drawings that reach into this box."""
            near = [k for k, b in found.items() if k != n and b[0] < box[2] and box[0] < b[2] and b[1] < box[3] and box[1] < b[3]]
            if near and not runs:
                for i in range(0, len(drawn), 4):
                    runs.setdefault(numbers[top(drawn[i + 3])], array("i")).extend(drawn[i:i + 3])
            return [runs[k][i:i + 3] for k in near for i in range(0, len(runs[k]), 3)]
    else:
        gap, margin = (0, 0), (0, 0)
        if words == "frames":
            size = (frame_of(im, known) or ())[:2]
            if not size:
                raise AssetError("Can't tell the frame size of this sheet. Look at it and give the size, like 32x32, or cut it by its drawings.")
            w, h = size
        elif grid := _grid(words):
            w, h, *gap = grid[:4]
            margin = grid[4:]
        else:
            raise AssetError(HOW)
        if min(w, h) < 1:
            raise AssetError(HOW)
        columns, rows = ((length - 2 * edge + between) // (step + between) for length, step, between, edge in zip(im.size, (w, h), gap, margin, strict=True))
        if columns < 1 or rows < 1:
            raise AssetError(f"The sheet is only {im.width}x{im.height}px: no frame of {w}x{h}px fits.")
        if columns * rows > MOST_PIECES:
            raise AssetError(f"That makes {columns * rows} pieces, more than {MOST_PIECES}. Is the frame size right?")
        places = [(margin[0] + x * (w + gap[0]), margin[1] + y * (h + gap[1])) for y in range(rows) for x in range(columns)]
        found = {n: (x, y, x + w, y + h) for n, (x, y) in enumerate(places, 1) if im.crop((x, y, x + w, y + h)).getchannel("A").getextrema()[1]}
    if not found:
        raise AssetError("There is nothing drawn there." if line else "There is nothing drawn in this picture.")
    if len(found) > MOST_PIECES:
        raise AssetError(f"That makes {len(found)} pieces, more than {MOST_PIECES}. Cut it on a grid: give the frame size, like 32x32.")

    def piece(n):
        box = found[n]
        out = im.crop(box)
        for y, start, end in others(n, box) if others else ():
            if box[1] <= y < box[3] and start < box[2] and end > box[0]:
                out.paste((0, 0, 0, 0), (max(start, box[0]) - box[0], y - box[1], min(end, box[2]) - box[0], y - box[1] + 1))
        return out

    def take(numbers):
        if len(numbers) == 1:
            return piece(numbers[0])
        left, first, right, last = (pick(found[n][side] for n in numbers) for side, pick in enumerate((min, min, max, max)))
        out = Image.new("RGBA", (right - left, last - first))
        for n in numbers:
            part = piece(n)
            out.paste(part, (found[n][0] - left, found[n][1] - first), part.getchannel("A").point(lambda a: 255 if a else 0))
        return out
    return found, take


def specks(found):
    """Which drawings are so small beside the others that they are probably loose bits of one: {speck: the drawing next to it}."""
    def area(b):
        return (b[2] - b[0]) * (b[3] - b[1])
    if len(found) < 3:
        return {}
    usual, out = sorted(map(area, found.values()))[len(found) // 2], {}
    small = {n for n, b in found.items() if area(b) * 40 < usual}
    for n in small:
        b = found[n]
        far = {k: max(o[0] - b[2], b[0] - o[2], 0) + max(o[1] - b[3], b[1] - o[3], 0) for k, o in found.items() if k not in small}
        near = min(far, key=far.get)
        if far[near] * 4 <= max(found[near][2] - found[near][0], found[near][3] - found[near][1]):  # else it is a thing of its own, like a coin
            out[n] = near
    return dict(sorted(out.items()))


def feet_of(files):
    """Where each cut out drawing stands: {name: (x of the middle of its lowest part, its height)}."""
    out = {}
    for name, data in files.items():
        if name.endswith(".png"):
            im = Image.open(io.BytesIO(data)).convert("RGBA").getchannel("A").point(lambda a: 255 if a > 8 else 0)
            if box := im.getbbox():
                low = im.crop((0, max(box[1], box[3] - max(1, (box[3] - box[1]) // 10)), im.width, box[3])).getbbox()
                out[name] = ((low[0] + low[2]) // 2, box[3])
    return out


def chosen(found, pieces):
    """The pieces the user named, like '1-4, 9'. Empty: all. A range skips the empty places in it. 3+9-10 is one picture of all of those.
    -> {number of its first piece: the numbers of its pieces}"""
    if not pieces.strip():
        return {n: [n] for n in found}
    out = {}
    for part in pieces.split(","):
        together = []
        for some in part.split("+"):
            m = re.fullmatch(r"\s*(\d{1,5})(?:\s*-\s*(\d{1,5}))?\s*", some)
            if not m or int(m[2] or m[1]) < int(m[1]):
                raise AssetError("pieces are numbers and ranges, like '1-4, 9', or 3+9 for one picture of both. asset_preview with the same cut shows the numbers.")
            there = [n for n in range(int(m[1]), min(int(m[2] or m[1]), max(found)) + 1) if n in found]
            if not there:
                raise AssetError(f"There is no piece {some.strip()}: the numbers go up to {max(found)}, and empty places are left out.")
            together += there
        for one in [list(dict.fromkeys(together))] if "+" in part else [[n] for n in together]:
            if out.setdefault(one[0], one) != one:
                raise AssetError(f"Piece {one[0]} is asked for twice, in different ways.")
    return out


def picture_in(files):
    """The one picture among an asset's files that can be cut, as RGBA."""
    names = [f for f in files if f.lower().endswith((".png", ".webp", ".gif", ".bmp", ".tga", ".jpg", ".jpeg"))]
    if len(names) != 1:
        raise AssetError("Only a single picture can be cut, like a sprite sheet or a tileset.")
    try:
        im = Image.open(io.BytesIO(files[names[0]]))
        if im.width * im.height > 8192 * 8192:
            raise AssetError("This picture is too big to cut.")
        out = im.convert("RGBA")
        out.info[SCAN] = im.format == "JPEG"
        return out
    except (OSError, ValueError) as e:
        raise AssetError(f"Can't read {names[0]}: {e}") from e


def pieces_of(files, cut, pieces="", known=None):
    """The pieces as their own pictures, {"001.png": bytes}, every pixel as it was. Loose parts also get PARTS: where each one goes."""
    im = picture_in(files)
    found, take = cut_up(im, cut, known)
    width, out, places = max(3, len(str(max(found)))), {}, []
    for n, numbers in chosen(found, pieces).items():
        take(numbers).save(data := io.BytesIO(), "PNG")
        out[name := f"{n:0{width}}.png"] = data.getvalue()
        left, first, right, last = (pick(found[k][side] for k in numbers) for side, pick in enumerate((min, min, max, max)))
        places.append({"picture": name, "x": left, "y": first, "width": right - left, "height": last - first})
    if cut.lower().split()[:1] == ["parts"] and len(places) > 1:
        x, y = (min(p[side] for p in places) for side in "xy")
        whole = {"width": max(p["x"] + p["width"] for p in places) - x, "height": max(p["y"] + p["height"] for p in places) - y}
        out[PARTS] = json.dumps(whole | {"parts": [p | {"x": p["x"] - x, "y": p["y"] - y} for p in places]}, indent=1).encode()
    return out
