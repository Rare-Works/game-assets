"""Mends fonts that every browser refuses, though editors and other programs open them, and says which common characters a font lacks.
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


SIGNS = ".,!?'\":;-/()%+&"


def _drawn(data):
    """The characters of a ttf or otf that have a drawing. None when that can't be read here."""
    rows = {data[at:at + 4]: struct.unpack_from(">I", data, at + 8)[0] for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
    cmap, found, read = rows[b"cmap"], set(), False
    for i in range(struct.unpack_from(">H", data, cmap + 2)[0]):
        platform, coding, at = struct.unpack_from(">HHI", data, cmap + 4 + 8 * i)
        at += cmap
        form = struct.unpack_from(">H", data, at)[0]
        if platform not in (0, 3) or coding not in ((0, 1, 10) if platform == 3 else (0, 1, 2, 3, 4, 6)):
            continue  # an old Mac table, or one for another alphabet
        moved = 0xF000 if (platform, coding) == (3, 0) else 0  # where a symbol font keeps them; browsers and editors look there too
        if form == 4:
            many = struct.unpack_from(">H", data, at + 6)[0] // 2
            ends, starts, adds, offsets = (struct.unpack_from(f">{many}H", data, at + 14 + skip + 2 * many * n) for n, skip in enumerate((0, 2, 2, 2)))
            for k, (end, start, add, offset) in enumerate(zip(ends, starts, adds, offsets, strict=True)):
                for c in {*range(start, min(end, 126) + 1), *(range(max(start, moved), min(end, moved + 126) + 1) if moved else ())}:
                    glyph = struct.unpack_from(">H", data, at + 16 + 6 * many + 2 * k + offset + 2 * (c - start))[0] if offset else c
                    if (glyph or not offset) and (glyph + add) & 0xFFFF:
                        found.add(c - moved if c > 126 else c)
        elif form == 12:
            for n in range(struct.unpack_from(">I", data, at + 12)[0]):
                start, end, first = struct.unpack_from(">III", data, at + 16 + 12 * n)
                found |= {c for c in range(start, min(end, 126) + 1) if first + c - start}
        elif form == 6:
            start, many = struct.unpack_from(">HH", data, at + 6)
            found |= {start + n for n, glyph in enumerate(struct.unpack_from(f">{many}H", data, at + 10)) if glyph}
        else:
            continue
        read = True
    return {chr(c) for c in found if c < 127} if read else None


def lacks(data):
    """What a font has no drawing for, in words: "the space, digits 0 to 9". "" when it has all of it, or when it can't be read here."""
    if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):
        return ""
    try:
        has = _drawn(data)
    except (KeyError, struct.error):
        return ""
    if has is None:
        return ""
    out = [] if " " in has else ["the space"]
    for name, group in (("capitals", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"), ("small letters", "abcdefghijklmnopqrstuvwxyz"), ("digits", "0123456789"), ("signs", SIGNS)):
        if gone := [c for c in group if c not in has]:
            out.append(f"all {name}" if len(gone) == len(group) else f"the {name} {' '.join(gone)}")
    return ", ".join(out)


def warning(data):
    """That as a line for the agent, "" when nothing is missing."""
    return f"it has no drawing for {gone}. Those show as empty boxes or in another font, on the web above all: don't use them in the game's texts, or pick another font" if (gone := lacks(data)) else ""
