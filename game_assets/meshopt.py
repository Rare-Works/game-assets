"""Unpacks numbers that a .glb keeps in EXT_meshopt_compression, as its public specification describes them: points and clips (mode ATTRIBUTES).
Packed triangles are left alone, and so is a file that has them."""
import math
import struct

from . import AssetError, glb

NAME = "EXT_meshopt_compression"


def _bytes(data, at, count):
    """One column of a block: count differences, 16 at a time, each group with 0, 2, 4 or 8 bits for one."""
    groups = (count + 15) // 16
    sizes, at, out = data[at:at + (groups + 3) // 4], at + (groups + 3) // 4, bytearray()
    for g in range(groups):
        kind = sizes[g // 4] >> (g % 4 * 2) & 3
        if kind == 0:
            out += bytes(16)
        elif kind == 3:
            out += data[at:at + 16]
            at += 16
        else:
            bits, full = 2 * kind, (1 << 2 * kind) - 1
            packed, at = data[at:at + 2 * bits], at + 2 * bits
            for byte in packed:
                for shift in range(8 - bits, -1, -bits):
                    value = byte >> shift & full
                    if value == full:  # too big for these few bits: it follows whole
                        value, at = data[at], at + 1
                    out.append(value)
    return out[:count], at


def attributes(data, count, stride):
    """The rows of a packed view as they were: count of them, stride bytes each."""
    if data[0] != 0xA0:
        raise AssetError("is packed in a newer way than can be read here")
    out, last, at, most = bytearray(count * stride), data[len(data) - stride:], 1, min(8192 // stride & ~15, 256)
    for start in range(0, count, most):
        size = min(most, count - start)
        for k in range(stride):
            changes, at = _bytes(data, at, size)
            value, column = last[k], bytearray()
            for change in changes:
                value = value + (change >> 1 ^ -(change & 1)) & 255
                column.append(value)
            out[start * stride + k:(start + size) * stride:stride] = column
        last = out[(start + size - 1) * stride:(start + size) * stride]
    return bytes(out)


def _filtered(rows, how, stride):
    if how == "EXPONENTIAL":  # a whole number of 24 bits, and which power of two it is times
        whole = struct.unpack(f"<{len(rows) // 4}i", rows)
        return struct.pack(f"<{len(whole)}f", *(math.ldexp(((n & 0xFFFFFF) ^ 0x800000) - 0x800000, n >> 24) for n in whole))
    if how == "QUATERNION":  # the three smaller parts of a turn, and which one was left out
        out = []
        for *some, last in struct.iter_unpack("<4h", rows):
            some = [n / (last | 3) * math.sqrt(0.5) for n in some]
            turn = [0.0] * 4
            for i, n in enumerate((math.sqrt(max(1 - sum(n * n for n in some), 0.0)), *some)):
                turn[(last & 3) + i & 3] = n
            out += [round(n * 32767) for n in turn]
        return struct.pack(f"<{len(out)}h", *out)
    if how == "OCTAHEDRAL":  # a direction, folded flat
        kind, full = ("b", 127) if stride == 4 else ("h", 32767)
        out = []
        for x, y, one, rest in struct.iter_unpack(f"<4{kind}", rows):
            x, y = x / one, y / one
            z = 1 - abs(x) - abs(y)
            under = max(-z, 0.0)
            x, y = x - math.copysign(under, x), y - math.copysign(under, y)
            size = full / math.sqrt(x * x + y * y + z * z)
            out += [round(x * size), round(y * size), round(z * size), rest]
        return struct.pack(f"<{len(out)}{kind}", *out)
    return rows


def unpacked(data):
    """The .glb without this packing; the same bytes when it has none."""
    doc, blob = glb.split(data)
    if NAME not in doc.get("extensionsUsed", []):
        return data
    out = bytearray()
    for view in doc.get("bufferViews", []):
        how = view.get("extensions", {}).pop(NAME, None)
        if how and how["mode"] != "ATTRIBUTES":
            raise AssetError("has packed triangles, which can't be read here")
        start = (how or view).get("byteOffset", 0)
        rows = blob[start:start + (how or view)["byteLength"]]
        if how:
            rows = _filtered(attributes(rows, how["count"], how["byteStride"]), how.get("filter"), how["byteStride"])
        out += b"\0" * (-len(out) % 4)
        view |= {"buffer": 0, "byteOffset": len(out), "byteLength": len(rows)}
        if not view.get("extensions", True):
            del view["extensions"]
        out += rows
    for key in ("extensionsUsed", "extensionsRequired"):
        if left := [name for name in doc.pop(key, []) if name != NAME]:
            doc[key] = left
    doc["buffers"] = [{"byteLength": len(out)}]
    return glb.rebuilt(doc, out)
