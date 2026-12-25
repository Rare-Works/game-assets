"""Pack a static GLB's base colors into one embedded picture and move their UVs with them."""
import io
import struct

from PIL import Image

from . import AssetError, glb, primitives

LIMIT = 4096
REPEAT, CLAMP = 10497, 33071
NEAREST, LINEAR = 9728, 9729
DEFAULTS = {"wrapS": REPEAT, "wrapT": REPEAT, "magFilter": LINEAR, "minFilter": LINEAR}


def _layout(images, block):
    """Tallest first, in rows. Try several row widths and crop the empty space on the right."""
    order = sorted(images, key=lambda n: images[n].height, reverse=True)
    best = None
    # Keep JPEG tiles on separate 8x8 compression blocks, including the filtering border.
    def span(n):
        return ((n + 2 + block - 1) // block) * block

    width = max(span(im.width) for im in images.values())
    while width <= LIMIT:
        x = y = right = bottom = 0
        boxes = {}
        for n in order:
            w, h = images[n].size
            if x + span(w) > width:
                x, y = 0, bottom
            boxes[n] = (x + 1, y + 1, w, h)
            x += span(w)
            right, bottom = max(right, x), max(bottom, y + span(h))
        if bottom <= LIMIT and (not best or (right * bottom, max(right, bottom)) < (best[0] * best[1], max(best[:2]))):
            best = right, bottom, boxes
        if width == LIMIT:
            break
        width = min(width * 2, LIMIT)
    if not best:
        raise AssetError(f"The textures don't fit a {LIMIT} by {LIMIT} atlas without shrinking them.")
    return best


def _picture(doc, blob, sources, sampler):
    images, area, jpeg = {}, 0, True
    for n in sorted(sources):
        if not 0 <= n < len(doc["images"]):
            raise ValueError
        view = doc["bufferViews"][doc["images"][n]["bufferView"]]
        start = view.get("byteOffset", 0)
        if start < 0 or view["byteLength"] <= 0 or start + view["byteLength"] > len(blob):
            raise ValueError
        data = blob[start:start + view["byteLength"]]
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as im:
            area += (im.width + 2) * (im.height + 2)
            if area > LIMIT ** 2 or max(im.size) + 2 > LIMIT:
                raise AssetError(f"The textures are too large for a {LIMIT} by {LIMIT} atlas.")
            if getattr(im, "n_frames", 1) != 1 or (im.format == "PNG" and data[24] == 16):
                raise AssetError("An atlas needs still pictures with at most 8 bits per channel.")
            jpeg = jpeg and im.format == "JPEG"
            images[n] = im.convert("RGBA")
    width, height, boxes = _layout(images, 8 if jpeg else 1)
    sheet = Image.new("RGBA", (width, height))
    for n, (x, y, w, h) in boxes.items():
        im = images[n]
        sheet.paste(im, (x, y))
        # One texel on all sides for bilinear filtering. At a repeating edge use the opposite side.
        left, right = (w - 1, 0) if sampler["wrapS"] == REPEAT else (0, w - 1)
        top, bottom = (h - 1, 0) if sampler["wrapT"] == REPEAT else (0, h - 1)
        for src, dst in ((left, x - 1), (right, x + w)):
            sheet.paste(im.crop((src, 0, src + 1, h)), (dst, y))
        for src, dst in ((y + top, y - 1), (y + bottom, y + h)):
            sheet.paste(sheet.crop((x - 1, src, x + w + 1, src + 1)), (x - 1, dst))
    out = io.BytesIO()
    if jpeg:
        # No chroma subsampling across the borders between pictures.
        sheet.convert("RGB").save(out, "JPEG", quality=90, subsampling=0, optimize=True)
    else:
        sheet.save(out, "PNG", optimize=True)
    return out.getvalue(), "image/jpeg" if jpeg else "image/png", boxes, width, height


def _remap(doc, blob, plans, boxes, width, height):
    """A shared accessor can mean a different region in each material. Never change it in place."""
    data, made = bytearray(blob), {}
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            if part.get("targets"):
                raise AssetError("An atlas doesn't support morph targets.")
            if part.get("material") not in plans:
                continue
            image, old, new = plans[part["material"]]
            attrs = part["attributes"]
            if new != old and new in attrs:
                raise AssetError("The material needs a separate set of UVs for its atlas, but both sets are taken.")
            index = attrs.get(old)
            if index is None:
                raise AssetError(f"The model is missing {old} for a base color texture.")
            a = doc["accessors"][index]
            if a["count"] != doc["accessors"][attrs["POSITION"]]["count"]:
                raise AssetError("Every vertex needs its own pair of UVs.")
            key = index, image
            if key not in made:
                valid = a["componentType"] == 5126 or (a["componentType"] in (5121, 5123) and a.get("normalized"))
                if not valid or a["type"] != "VEC2" or not 0 < a["count"] <= len(blob) // 2 or "sparse" in a:
                    raise AssetError("The model needs ordinary two-component texture coordinates.")
                uv = glb._values(doc, blob, index)
                if not uv or any(not (0 <= u <= 1 and 0 <= v <= 1) for u, v in uv):
                    raise AssetError("An atlas needs UVs in the range 0 to 1. Tiled textures cannot share an atlas.")
                x, y, w, h = boxes[image]
                data.extend(b"\0" * (-len(data) % 4))
                start = len(data)
                for u, v in uv:
                    data.extend(struct.pack("<ff", (x + w * u) / width, (y + h * v) / height))
                made[key] = len(doc["accessors"])
                doc["accessors"].append({"bufferView": len(doc["bufferViews"]), "componentType": 5126, "type": "VEC2", "count": len(uv)})
                doc["bufferViews"].append({"buffer": 0, "target": 34962, "byteOffset": start, "byteLength": len(data) - start})
            attrs[new] = made[key]
    return data


def _pack(doc, blob):
    if doc.get("animations") or doc.get("skins"):
        raise AssetError("Texture atlasing needs a static GLB.")
    if set(doc.get("extensionsUsed", [])) - {"KHR_materials_unlit"} or doc.get("extensionsRequired"):
        raise AssetError("Texture atlasing doesn't support this model's GLB extensions.")
    if any("uri" in item for key in ("buffers", "images") for item in doc.get(key, [])):
        raise AssetError("Texture atlasing needs a self-contained GLB with embedded pictures.")
    used = {p.get("material") for mesh in doc["meshes"] for p in mesh["primitives"]}
    plans, others, samplers = {}, [], []
    for i, material in enumerate(doc.get("materials", [])):
        pbr = material.get("pbrMetallicRoughness", {})
        color = pbr.get("baseColorTexture")
        maps = [t for t in (pbr.get("metallicRoughnessTexture"), material.get("normalTexture"),
                            material.get("occlusionTexture"), material.get("emissiveTexture")) if t]
        others.extend(maps)
        if not color or i not in used:
            if color:
                others.append(color)
            continue
        if color.get("extensions"):
            raise AssetError("A base color uses a texture extension that the atlas cannot keep.")
        texture = doc["textures"][color["index"]]
        sampler = doc["samplers"][texture["sampler"]] if "sampler" in texture else {}
        samplers.append({k: sampler.get(k, default) for k, default in DEFAULTS.items()})
        old = color.get("texCoord", 0)
        new = old
        if any(t.get("texCoord", 0) == old for t in maps):
            if old != 0:
                raise AssetError("The material needs a free second set of UVs for its atlas.")
            new = 1  # keep TEXCOORD_0 for normals and other maps
        plans[i] = texture["source"], f"TEXCOORD_{old}", f"TEXCOORD_{new}"
        color.update(index=0, texCoord=new)
    sources = {image for image, _, _ in plans.values()}
    if len(sources) < 2:
        raise AssetError("An atlas needs at least two different base color pictures in use.")
    sampler = samplers[0]
    if any(s != sampler for s in samplers):
        raise AssetError("The base color textures need matching samplers for one atlas.")
    picture, mime, boxes, width, height = _picture(doc, blob, sources, sampler)
    data = _remap(doc, blob, plans, boxes, width, height)

    _textures(doc, others, sampler, min(sources))
    before = primitives.draws(doc)
    primitives.merge(doc, data, plans)
    result = glb.rebuilt(doc, data, {0: (picture, mime)})
    return result, {"pictures": len(sources), "width": width, "height": height, "format": mime.split("/")[1].upper(),
                    "original_draws": before, "draws": primitives.draws(doc)}


def _textures(doc, others, sampler, first):
    """Put the atlas first, then reindex the textures still used by other maps."""
    # A mipmap of the whole atlas would mix neighboring pictures. Keep the within-level filter.
    sample = {"wrapS": CLAMP, "wrapT": CLAMP, "magFilter": sampler["magFilter"],
              "minFilter": NEAREST if sampler["minFilter"] in (NEAREST, 9984, 9986) else LINEAR}
    images = [{"bufferView": doc["images"][first]["bufferView"]}]  # rebuilt sets the atlas MIME type
    textures, kept, indices = [{"source": 0, "sampler": 0}], {}, {}
    samples, sampler_ids = [sample], {}
    for info in others:
        old = info["index"]
        if old not in indices:
            texture = doc["textures"][old].copy()
            n = texture["source"]
            if n not in kept:
                kept[n] = len(images)
                images.append(doc["images"][n])
            texture["source"] = kept[n]
            if "sampler" in texture:
                source = texture["sampler"]
                if source not in sampler_ids:
                    sampler_ids[source] = len(samples)
                    samples.append(doc["samplers"][source])
                texture["sampler"] = sampler_ids[source]
            indices[old] = len(textures)
            textures.append(texture)
        info["index"] = indices[old]
    doc.update(images=images, textures=textures, samplers=samples)


def pack(data):
    """Build the candidate in memory so the caller can skip it when neither metric improves."""
    try:
        if len(data) < 20 or struct.unpack_from("<I", data, 8)[0] != len(data):
            raise ValueError
        result, details = _pack(*glb.split(data))
        return result, details | {"original_bytes": len(data), "bytes": len(result)}
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, TypeError, ValueError, struct.error, Image.DecompressionBombError) as e:
        raise AssetError("Could not read the GLB's embedded PNG or JPEG textures and UVs.") from e
