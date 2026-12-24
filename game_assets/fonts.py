"""Mends fonts that every browser refuses, though editors and other programs open them.
The table that says which character has which drawing must end in the character FFFF without a drawing. Some fonts, like Kenney's pixel fonts,
name one there that doesn't exist, and a browser then throws the whole font away."""
import struct

HEAD, SUM = b"head", 0xB1B0AFBA


def _sum(data):
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def mended(data):
    """The font with that entry put right, every drawing as it was. The same bytes when there is nothing to mend or it is no plain ttf or otf."""
    if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):
        return data
    try:
        out = bytearray(data)
        rows = {data[at:at + 4]: (at, *struct.unpack_from(">II", data, at + 8)) for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
        drawings = struct.unpack_from(">H", data, rows[b"maxp"][1] + 4)[0]
        row, cmap, length = rows[b"cmap"]
        for i in range(struct.unpack_from(">H", data, cmap + 2)[0]):
            at = cmap + struct.unpack_from(">I", data, cmap + 8 + 8 * i)[0]
            if struct.unpack_from(">H", data, at)[0] != 4:
                continue
            double = struct.unpack_from(">H", data, at + 6)[0]  # twice the number of ranges
            last = at + 14 + double - 2  # where the last range ends; then a gap of 2, where it starts, what is added, and an offset
            end, start, add, offset = (struct.unpack_from(">H", data, last + d)[0] for d in (0, double + 2, 2 * double + 2, 3 * double + 2))
            if end == start == 0xFFFF and offset == 0 and drawings <= (0xFFFF + add) & 0xFFFF:
                struct.pack_into(">H", out, last + 2 * double + 2, 1)  # FFFF + 1 = 0, the drawing for "none"
        if out == data:
            return data
        struct.pack_into(">I", out, row + 4, _sum(bytes(out[cmap:cmap + length])))
        total = rows[HEAD][1] + 8
        struct.pack_into(">I", out, total, 0)
        struct.pack_into(">I", out, total, (SUM - _sum(bytes(out))) & 0xFFFFFFFF)
        return bytes(out)
    except (KeyError, struct.error):
        return data  # broken in another way
