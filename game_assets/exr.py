"""Turns an .exr light map into an .hdr, which every engine reads as a sky: Unreal takes nothing else."""
import math
import struct
import zlib
from array import array
from itertools import accumulate

ZIP = {2: 1, 3: 16}  # compression in the file -> how many lines are packed together


def header(data):
    """-> ({name: value}, where the table of lines starts)"""
    if data[:4] != b"\x76\x2f\x31\x01":
        raise ValueError("not an exr file")
    at, said = 8, {}
    while data[at]:
        name, kind = data.index(0, at), 0
        kind = data.index(0, name + 1)
        size, = struct.unpack_from("<i", data, kind + 1)
        said[data[at:name].decode("latin-1")] = data[kind + 5:kind + 5 + size]
        at = kind + 5 + size
    return said, at + 1


def convertible(data):
    said, _ = header(data)
    return said["compression"][0] in ZIP and "tiles" not in said and not data[5] & 0b11010


def _channels(value):
    """[(name, "e" for half or "f" for float)], in the order the file has them"""
    at, out = 0, []
    while value[at]:
        end = value.index(0, at)
        kind, _, across, down = struct.unpack_from("<iiii", value, end + 1)
        if kind not in (1, 2) or (across, down) != (1, 1):
            raise ValueError("an exr with channels of another kind")
        out.append((value[at:end].decode("latin-1"), "e" if kind == 1 else "f"))
        at = end + 17
    return out


def _unpacked(packed, size):
    if len(packed) == size:  # it would not get smaller, so it was left as it is
        return packed
    raw = zlib.decompressobj().decompress(packed, size + 1)
    if len(raw) != size:
        raise ValueError("an exr with damaged lines")
    raw = bytes((v - 128 * i) & 255 for i, v in enumerate(accumulate(raw)))
    out, half = bytearray(size), (size + 1) // 2
    out[::2], out[1::2] = raw[:half], raw[half:]
    return bytes(out)


def to_hdr(data):
    """The .hdr of a picture that convertible() says yes to."""
    said, table = header(data)
    left, top, right, bottom = struct.unpack("<4i", said["dataWindow"])
    wide, high, together = right - left + 1, bottom - top + 1, ZIP[said["compression"][0]]
    if not 0 < wide * high <= 8192 * 4096:
        raise ValueError("an exr of a strange size")
    channels = _channels(said["channels"])
    if not {"R", "G", "B"} <= {name for name, _ in channels}:
        raise ValueError("an exr without red, green and blue")
    line = wide * sum(2 if kind == "e" else 4 for _, kind in channels)
    rows = [b""] * high
    for start in struct.unpack_from(f"<{-(-high // together)}Q", data, table):
        first, size = struct.unpack_from("<ii", data, start)
        first -= top
        count = min(together, high - first)
        raw = _unpacked(data[start + 8:start + 8 + size], line * count)
        for n in range(count):
            at, colors = n * line, {}
            for name, kind in channels:
                colors[name] = struct.unpack_from(f"<{wide}{kind}", raw, at)
                at += wide * (2 if kind == "e" else 4)
            rows[first + n] = _rgbe(colors["R"], colors["G"], colors["B"])
    return b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (high, wide) + b"".join(rows)


def _rgbe(reds, greens, blues):
    """One line: a byte for each color, and one for how far to shift all three. A color below nothing or that is no number counts as black."""
    out = array("B")
    for color in zip(reds, greens, blues, strict=True):
        r, g, b = (min(v, 1e30) if v > 0 else 0.0 for v in color)
        most = max(r, g, b)
        if most < 1e-32:
            out.extend((0, 0, 0, 0))
            continue
        share, power = math.frexp(most)
        by = share * 256 / most
        out.extend((int(r * by), int(g * by), int(b * by), power + 128))
    return out.tobytes()
