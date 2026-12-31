"""Read-only RGBA8 estimates for placed images and images inside GLBs."""
import base64
import collections
import hashlib
import io
import struct
from dataclasses import dataclass, field

from PIL import Image

from . import AssetError, glb, project, unity


# Allow a 4K square texture (64 MiB of RGBA pixels) per decode.
_MAX_DECODE_PIXELS = 4096 * 4096


def _half(width, height):
    return max(1, width // 2), max(1, height // 2)


def mip_bytes(width, height):
    """Include the original and every smaller level down to 1 × 1, even on a narrow strip."""
    total = 0
    while True:
        total += width * height * 4
        if width == height == 1:
            return total
        width, height = _half(width, height)


def size(n):
    if n < 1024:
        return f"{n} B"
    return f"{n / 1024:.1f} KiB" if n < 2**20 else f"{n / 2**20:.1f} MiB"


@dataclass
class _Image:
    width: int
    height: int
    encoded: int
    header_only: bool
    names: list[str] = field(default_factory=list)

    @property
    def base(self):
        return self.width * self.height * 4

    @property
    def full(self):
        return mip_bytes(self.width, self.height)

    def lines(self, short):
        w, h = _half(self.width, self.height)
        smaller = mip_bytes(w, h)
        note = " Estimate from header only (file not fully checked)." if self.header_only else ""
        yield f"  {self.names[0]}: {self.width} × {self.height}, {size(self.base)} base, {size(self.full)} with mipmaps, {size(self.encoded)} encoded.{note}"
        if self.full > smaller:
            yield f"    At {w} × {h}: {size(smaller)} with mipmaps, saving {size(self.full - smaller)}."
        if short and len(self.names) > 1:
            yield f"    Possible duplicates: {len(self.names) - 1} (counted once)."
        else:
            for name in self.names[1:]:
                yield f"    Possible duplicate (counted once): {name}"


def _roles(doc):
    """One image can supply several material maps, even through different texture indices."""
    roles = collections.defaultdict(set)
    textures = doc.get("textures", [])
    for name, index in glb.textures_named(doc.get("materials", [])):
        if type(index) is not int or not 0 <= index < len(textures):
            continue
        texture = textures[index]
        if not isinstance(texture, dict) or not isinstance(texture.get("extensions", {}), dict):
            continue
        for source in (texture, *texture.get("extensions", {}).values()):
            if isinstance(source, dict) and type(source.get("source")) is int:
                roles[source["source"]].add(name.removesuffix("Texture"))
    return roles


def _embedded(doc, blob, image):
    if "uri" in image:
        header, _, payload = image["uri"].partition(",")
        if not (header.startswith("data:image/") and header.endswith(";base64")):
            raise ValueError  # Never follow external links or file paths.
        return base64.b64decode(payload, validate=True)
    index = image["bufferView"]
    if type(index) is not int or index < 0:
        raise ValueError
    view = doc["bufferViews"][index]
    offset, length = view.get("byteOffset", 0), view["byteLength"]
    if view["buffer"] != 0 or "uri" in doc["buffers"][0]:
        raise ValueError
    if type(offset) is not int or type(length) is not int or offset < 0 or length <= 0 or offset + length > len(blob):
        raise ValueError
    return blob[offset:offset + length]


def _images(path, slot):
    name = f"{slot} / {path.name}"
    suffix = path.suffix.lower()
    if suffix == ".glb":
        doc, blob = glb.whole(path.read_bytes())
        roles = _roles(doc)
        for i, image in enumerate(doc.get("images", [])):
            label = f"{name} image {i}"
            if isinstance(image, dict) and isinstance(image.get("name"), str) and image["name"]:
                label += " " + " ".join(image["name"].split())[:80]
            if roles[i]:
                label += f" ({', '.join(sorted(roles[i]))})"
            try:
                yield label, _embedded(doc, blob, image)
            except (AttributeError, IndexError, KeyError, TypeError, ValueError):
                yield label, None
    elif suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        if path.stem in unity.MAPS and path.parent.name == slot.rpartition("/")[2]:
            name += f" ({path.stem})"
        yield name, path.read_bytes()
    elif suffix in {".ktx", ".ktx2", ".dds", ".hdr", ".exr", ".gif", ".svg", ".tga", ".bmp", ".tif", ".tiff", ".avif", ".psd", ".basis"}:
        yield name, None


def _unknown(name):
    return f"{name}: unknown (missing, unreadable or unsupported)"


def _add(images, unknown, name, content):
    if not content:
        unknown.append(_unknown(name))
        return
    key = hashlib.sha256(content).digest()
    if key not in images:
        try:
            with Image.open(io.BytesIO(content), formats=("PNG", "JPEG", "WEBP")) as im:
                if getattr(im, "is_animated", False):
                    raise ValueError
                header_only = im.width * im.height > _MAX_DECODE_PIXELS
                if not header_only:
                    # A truncated JPEG can have a perfectly readable size.
                    im.load()
                images[key] = _Image(*im.size, len(content), header_only)
        except (OSError, EOFError, ValueError, KeyError, SyntaxError, Image.DecompressionBombError):
            unknown.append(_unknown(name))
            return
    images[key].names.append(name)


def report(root, data, short=False):
    """Keep the shared slots and each alternative look in separate groups."""
    groups = collections.defaultdict(list)
    for slot, entry in data["assets"].items():
        groups[slot.rpartition("/")[0]].extend((slot, rel) for rel in entry["files"])
    out = []
    for look, files in sorted(groups.items()):
        images, unknown = {}, []
        for slot, rel in files:
            path = project.inside(root, rel)
            try:
                for name, content in _images(path, slot):
                    _add(images, unknown, name, content)
            except (AssetError, OSError, AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError, struct.error):
                unknown.append(_unknown(f"{slot} / {path.name}"))
        if not images and not unknown:
            continue
        ranked = sorted(images.values(), key=lambda image: -image.full)
        label = f"look {look}" if look else "shared slots"
        out.append(f"{label}: {len(ranked)} unique, {size(sum(i.base for i in ranked))} base, "
                   f"{size(sum(i.full for i in ranked))} with mipmaps, {len(unknown)} unknown.")
        for image in ranked[:3] if short else ranked:
            out.extend(image.lines(short))
        if not short:
            out.extend(f"  {line}" for line in unknown)
    if not out:
        return ["GPU texture estimate: no placed images found."]
    return ["GPU texture estimate (RGBA8). Each group assumes all its known images are loaded together, sharing identical encoded bytes.",
            "Unknown images are excluded. Actual usage depends on import settings, GPU compression, sharing and streaming.", *out]
