"""Works out the frames of a sprite sheet that comes without frame data: from the see-through gaps between them, or as a row of squares."""

SMALLEST, MOST = 8, 64


def _runs(filled, size, step):
    """How much each frame of this width holds, or None when a drawing crosses a border between two frames."""
    if any(filled[x - 1] and filled[x] for x in range(step, size, step)):
        return None
    return [sum(filled[x:x + step]) for x in range(0, size, step)]


def _step(filled):
    """The smallest frame size that cuts no drawing in two and leaves frames about as full as each other; the whole length when there is none."""
    size = len(filled)
    for count in range(min(MOST, size // SMALLEST), 1, -1):
        if size % count:
            continue
        held = _runs(filled, size, size // count)
        if held and _alike(held):
            return size // count
    return size


def _alike(held, least=0.4):
    """Whether at least two frames hold a drawing and all of them about as much. The last places of a sheet are often empty."""
    while held and not held[-1]:
        held.pop()
    return len(held) > 1 and min(held) >= max(held) * least


def frames(im):
    """(frame width, frame height, columns, rows) of an RGBA picture that looks like a sheet of frames, else None. A guess, to be checked by eye."""
    width, height = im.size
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] > 0 or max(width, height) > 8192:
        return None  # nothing see-through, so there are no gaps to go by
    solid = alpha.point(lambda a: 255 if a > 8 else 0)
    across = [bool(v) for v in _shadow(solid, 0)]
    down = [bool(v) for v in _shadow(solid, 1)]
    w, h = _step(across), _step(down)
    if h == height and w > height and width % height == 0 and width // height > 1 and _alike([sum(across[x:x + height]) for x in range(0, width, height)], 0.1):
        w = height  # one row of square frames whose drawings touch, so there is no gap to see
    if (w, h) == (width, height) or max(w, h) > 4 * min(w, h):
        return None
    return w, h, width // w, height // h


def _shadow(solid, axis):
    """For every column (axis 0) or row (axis 1): whether anything is drawn in it."""
    size, data = solid.size, solid.tobytes()
    if axis:
        return [any(data[y * size[0]:(y + 1) * size[0]]) for y in range(size[1])]
    return [any(data[x::size[0]]) for x in range(size[0])]
