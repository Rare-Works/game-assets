"""Reads out of a binary .fbx what it costs to draw. An old one written as text can't be read here."""
import collections
import struct
import zlib

from . import AssetError

START = b"Kaydara FBX Binary  \x00\x1a\x00"
SIZES = {b"C": 1, b"B": 1, b"Y": 2, b"I": 4, b"F": 4, b"D": 8, b"L": 8}
DEEP = 20


def _value(data, at):
    """-> (what one property says, where the next one starts). Lists only of whole numbers: the others aren't needed here."""
    kind, at = data[at:at + 1], at + 1
    if kind in SIZES:
        return (struct.unpack_from({b"I": "<i", b"L": "<q"}[kind], data, at)[0] if kind in b"IL" else None), at + SIZES[kind]
    if kind in (b"S", b"R"):
        end = at + 4 + struct.unpack_from("<I", data, at)[0]
        return data[at + 4:end], end
    if kind not in b"fdlibc" or not kind:
        raise AssetError("this fbx can't be read here")
    many, packed, size = struct.unpack_from("<III", data, at)
    at, end = at + 12, at + 12 + size
    if kind != b"i":
        return None, end
    raw = zlib.decompressobj().decompress(data[at:end], many * 4) if packed else data[at:end]  # never more than it says
    return struct.unpack(f"<{many}i", raw), end


def _nodes(data, at, end, wide, wanted, deep=0):
    """The nodes from at to end with a name in wanted, and what is in them: (name, properties, children)."""
    head, form = (25, "<QQQB") if wide else (13, "<IIIB")
    while at + head <= end and deep < DEEP:
        stop, many, size, length = struct.unpack_from(form, data, at)
        if not stop:
            return
        inside = at + head + length
        if not inside + size <= stop <= end:
            raise AssetError("this fbx can't be read here")
        name = data[at + head:inside]
        if name in wanted:
            values, p = [], inside
            for _ in range(many):
                value, p = _value(data, p)
                values.append(value)
            yield name, values, list(_nodes(data, inside + size, stop, wide, wanted, deep + 1))
        at = stop


def cost(data):
    """-> (how many pieces an engine draws one by one, how many triangles that is), a mesh used twice counting twice"""
    if not data.startswith(START):
        raise AssetError("this fbx can't be read here")
    try:
        wide = struct.unpack_from("<I", data, len(START))[0] >= 7500
        found = list(_nodes(data, len(START) + 4, len(data), wide, {b"Objects", b"Geometry", b"PolygonVertexIndex", b"LayerElementMaterial", b"Materials", b"Connections", b"C"}))
        shapes = {}
        for _, values, inside in (g for name, _, some in found if name == b"Objects" for g in some if g[0] == b"Geometry"):
            corners = next((v[0] for name, v, _ in inside if name == b"PolygonVertexIndex"), ())
            slots = next((v[0] for name, _, some in inside if name == b"LayerElementMaterial" for key, v, _ in some if key == b"Materials"), ())
            if corners:  # the last corner of each face is stored below zero
                shapes[values[0]] = (len(set(slots)) or 1, len(corners) - 2 * sum(c < 0 for c in corners))
        used = collections.Counter(c[1] for name, _, some in found if name == b"Connections" for _, c, _ in some if c[:1] == [b"OO"] and c[1] in shapes)
    except (struct.error, zlib.error, IndexError, TypeError, KeyError) as e:
        raise AssetError("this fbx can't be read here") from e
    return sum(shapes[s][0] * n for s, n in used.items()), sum(shapes[s][1] * n for s, n in used.items())
