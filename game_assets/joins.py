"""Works out which piece of a tileset goes where: on which sides its wall (or floor, or road) goes on, and on which it ends.
Each piece is read from its border alone: along it lie two materials, and a side with a clear stretch of the wall in it joins the next piece."""
from PIL import Image, ImageDraw, ImageFont

from . import AssetError

SIDES, CORNERS = ("n", "s", "w", "e"), ("nw", "ne", "sw", "se")
SEEN = 16  # every piece is read at this size
DEEP, STRETCH = 2, 3  # pixels of that: how deep the border is, and how long a stretch joins
MOST = 240
EMPTY = (255, 0, 255)  # what see-through counts as
# Rooms cut out of a solid mass, with thin walls and pillars: most of the shapes a set can hold.
SAMPLE = """
################
################
###...#....#####
###...#....#..##
###........#..##
###..###......##
######.#..#...##
###......###..##
###.#.....#...##
###...##......##
################
################""".split()


def _small(piece):
    alpha = piece.getchannel("A").point(lambda a: 255 if a > 127 else 0)
    out = Image.new("RGB", piece.size, EMPTY)
    out.paste(piece.convert("RGB"), (0, 0), alpha)
    return out.resize((SEEN, SEEN), Image.NEAREST if max(piece.size) <= SEEN or piece.width % SEEN else Image.BOX)


def _far(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True))


def see_through(color):
    return _far(color, EMPTY) < 900


def _middle(im, box):
    """The middle color of a spot, so a speck or an outline in it doesn't count."""
    colors = sorted(im.crop(box).get_flattened_data(), key=sum)
    return colors[len(colors) // 2]


def _spots():
    """The border as steps along each side, and the four corners. -> {side or corner: [boxes]}"""
    n, d = SEEN, DEEP
    return {"n": [(i, 0, i + 1, d) for i in range(n)], "s": [(i, n - d, i + 1, n) for i in range(n)],
            "w": [(0, i, d, i + 1) for i in range(n)], "e": [(n - d, i, n, i + 1) for i in range(n)],
            "nw": [(0, 0, d, d)], "ne": [(n - d, 0, n, d)], "sw": [(0, n - d, d, n)], "se": [(n - d, n - d, n, n)]}


def _materials(colors):
    """The two colors all these colors lie around."""
    a = min(colors, key=sum)
    b = max(colors, key=lambda c: _far(c, a))
    for _ in range(12):
        near = [[], []]
        for c in colors:
            near[_far(c, a) > _far(c, b)].append(c)
        if not near[1]:
            break
        a, b = (tuple(sum(v) / len(v) for v in zip(*group, strict=True)) for group in near)
    return a, b


def _open(im, spots, wall, other):
    """The sides and corners where this piece ends."""
    def is_wall(box):
        colors = im.crop(box).get_flattened_data()
        return sum(_far(c, wall) < _far(c, other) for c in colors) * 2 > len(colors)
    ends = {c for c in CORNERS if not is_wall(spots[c][0])}
    for side in SIDES:
        run = longest = 0
        for box in spots[side]:
            run = run + 1 if is_wall(box) else 0
            longest = max(longest, run)
        if longest < STRETCH and all(c in ends for c in CORNERS if side in c):
            ends.add(side)
    return name(ends)


def name(ends):
    """Like 'n+w+se': open above, on the left, and in the corner below right. A corner between two open sides says nothing new, so it is left out."""
    sides = [s for s in SIDES if s in ends]
    return "+".join(sides + [c for c in CORNERS if c in ends and not set(c) & set(sides)])


def read(pieces, swap=False):
    """{number: picture} -> ({which sides are open: [numbers]}, the color that joins, the color it ends in).
    Of the two materials, the one that gives more different shapes is the wall. swap: the other one."""
    if len(pieces) < 4:
        raise AssetError("joins needs the pieces of one set of walls, floors or roads: at least 4. Name them with pieces, like '1-16, 40'.")
    if len(pieces) > MOST:
        raise AssetError(f"That is {len(pieces)} pieces. joins reads one set of walls, floors or roads at a time, {MOST} at most: name its pieces, like '1-47'.")
    if len({p.size for p in pieces.values()}) > 1:
        raise AssetError("joins needs pieces of one size: cut the sheet on its grid, like 16x16.")
    spots, small = _spots(), {n: _small(p) for n, p in pieces.items()}
    a, b = _materials([_middle(im, box) for im in small.values() for box in [
        *(spots[c][0] for c in CORNERS), (5, 0, 11, DEEP), (5, SEEN - DEEP, 11, SEEN), (0, 5, DEEP, 11), (SEEN - DEEP, 5, SEEN, 11)]])
    ways = []
    for wall, other in ((a, b), (b, a)):
        shapes = {}
        for n, im in small.items():
            shapes.setdefault(_open(im, spots, wall, other), []).append(n)
        ways.append((shapes, wall, other))
    ways.sort(key=lambda way: -len(way[0]))
    if len(ways[0][0]) < 4:
        raise AssetError("These pieces don't read as one set of walls, floors or roads: their borders look too much alike, or they are two sets named together, like a floor and a wall. Look at them with cut, and name one set.")
    return ways[swap]


def mixed(pieces, wall, other):
    """Whether these are two sets named as one: much of their borders is a third material."""
    colors = [c for piece in pieces.values() for side in SIDES for c in _edge(_small(piece), side)]
    return sum(min(_far(c, wall), _far(c, other)) > 8000 for c in colors) > 0.15 * len(colors)


def split(pieces):
    """The pieces in groups that share a main color of their borders, the biggest first: a floor and a wall mostly come apart that way."""
    groups = []  # [(main colors, numbers)]
    for n, piece in pieces.items():
        small, seen = _small(piece), []
        colors = [c for side in SIDES for c in _edge(small, side)]
        for c in colors:
            if not see_through(c) and not any(_far(c, s) < 1500 for s in seen) and sum(_far(c, o) < 1500 for o in colors) * 4 >= len(colors):
                seen.append(c)
        same = [g for g in groups if any(_far(a, b) < 1500 for a in g[0] for b in seen)]
        groups = [g for g in groups if g not in same] + [(sum((g[0] for g in same), seen), sum((g[1] for g in same), []) + [n])]
    return sorted((sorted(numbers) for _, numbers in groups), key=lambda g: (-len(g), g))


def fitting(shapes, wanted):
    """The piece for a place: that shape, else the nearest one with the same open sides and no other corner open, as that would leave a hole. None: no such piece."""
    if wanted in shapes:
        return shapes[wanted][0]
    want = set(wanted.split("+")) - {""}
    near = [(len(want - has), numbers[0]) for key, numbers in shapes.items() if (has := set(key.split("+")) - {""}) <= want and has & set(SIDES) == want & set(SIDES)]
    return min(near)[1] if near else None


def _edge(small, side):
    """The colors along one side of a piece read by _small."""
    n = SEEN
    return small.crop({"n": (0, 0, n, 1), "s": (0, n - 1, n, n), "w": (0, 0, 1, n), "e": (n - 1, 0, n, n)}[side]).get_flattened_data()


def _clash(one, other, down):
    """How much of the line between two neighbors changes color where it is crossed: 0 to 1. A step to the side counts as the same line."""
    a, b = _edge(one, "s" if down else "e"), _edge(other, "n" if down else "w")
    return sum(min(_far(a[i], b[j]) for j in range(max(0, i - 1), min(SEEN, i + 2))) > 5000 for i in range(SEEN)) / SEEN


def seams(pieces, rows):
    """[(row, column, 's' or 'e', how much clashes)] for each two neighbors in rows of numbers, both from 0. None or 0: nothing there."""
    small = {n: _small(pieces[n]) for n in {n for row in rows for n in row if n}}
    out = []
    for y, row in enumerate(rows):
        for x, n in enumerate(row):
            for side, (dx, dy) in {"e": (1, 0), "s": (0, 1)}.items():
                m = rows[y + dy][x + dx] if y + dy < len(rows) and x + dx < len(rows[y + dy]) else None
                if n and m:
                    out.append((y, x, side, _clash(small[n], small[m], side == "s")))
    return out


def plan(shapes):
    """The rows of SAMPLE as (is it wall, the shape wanted there, the piece for it or None)."""
    def there(x, y):
        return not (0 <= y < len(SAMPLE) and 0 <= x < len(SAMPLE[0])) or SAMPLE[y][x] == "#"

    def place(x, y):
        wanted = name({s for s, (dx, dy) in {"n": (0, -1), "s": (0, 1), "w": (-1, 0), "e": (1, 0), "nw": (-1, -1), "ne": (1, -1), "sw": (-1, 1), "se": (1, 1)}.items() if not there(x + dx, y + dy)})
        return wanted, fitting(shapes, wanted)
    return [[(True, *place(x, y)) if what == "#" else (False, "", None) for x, what in enumerate(row)] for y, row in enumerate(SAMPLE)]


def sample(pieces, shapes, wall, most=(960, 720)):
    """A few small rooms built from the pieces, to see whether they fit. most: how big the picture may get; small pieces are made whole times larger. wall: the color for a solid place no piece is there for.
    -> (picture, shapes it needed that no piece has: '' for the solid one)"""
    w, h = next(iter(pieces.values())).size
    scale = min(most[0] / (len(SAMPLE[0]) * w), most[1] / (len(SAMPLE) * h))
    scale = int(scale) if scale >= 1 else scale  # big pieces shrink before anything is drawn: at full size the rooms can take gigabytes
    w, h = max(1, int(w * scale)), max(1, int(h * scale))
    out, missing = Image.new("RGB", (len(SAMPLE[0]) * w, len(SAMPLE) * h), "#3a3d42"), []
    draw = ImageDraw.Draw(out)
    for y, row in enumerate(plan(shapes)):
        for x, (solid, wanted, n) in enumerate(row):
            if not solid:
                continue
            if n is None:
                missing.append(wanted)
            if n is None and not wanted:
                draw.rectangle((x * w, y * h, (x + 1) * w - 1, (y + 1) * h - 1), fill=tuple(map(round, wall)))
            elif n is None:
                draw.rectangle((x * w, y * h, (x + 1) * w - 1, (y + 1) * h - 1), outline="#ff4d5e")
                draw.text((x * w + 2, y * h + 1), wanted, fill="#ff9aa4", font=ImageFont.load_default(max(8, w // 5)))
            else:
                piece = pieces[n].resize((w, h), Image.NEAREST if scale >= 1 else Image.BOX)
                out.paste(piece, (x * w, y * h), piece)
    return out, list(dict.fromkeys(missing))
