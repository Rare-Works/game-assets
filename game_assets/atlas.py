"""Pack a static GLB's material maps into atlases that share one UV layout."""
import io
import struct

from PIL import Image

from . import AssetError, glb, primitives

LIMIT = 4096
REPEAT, CLAMP = 10497, 33071
NEAREST, LINEAR = 9728, 9729
DEFAULTS = {"wrapS": REPEAT, "wrapT": REPEAT, "magFilter": LINEAR, "minFilter": LINEAR}


def _layout(sizes, block):
    """Tallest first, in rows. Try several row widths and crop the empty space on the right."""
    order = sorted(sizes, key=lambda n: sizes[n][1], reverse=True)
    best = None
    # Keep JPEG tiles on separate 8x8 compression blocks, including the filtering border.
    def span(n):
        return ((n + 2 + block - 1) // block) * block

    width = max(span(w) for w, _ in sizes.values())
    while width <= LIMIT:
        x = y = right = bottom = 0
        boxes = {}
        for n in order:
            w, h = sizes[n]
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


def _image(doc, blob, n):
    if not 0 <= n < len(doc["images"]):
        raise ValueError
    view = doc["bufferViews"][doc["images"][n]["bufferView"]]
    start = view.get("byteOffset", 0)
    if start < 0 or view["byteLength"] <= 0 or start + view["byteLength"] > len(blob):
        raise ValueError
    data = blob[start:start + view["byteLength"]]
    im = Image.open(io.BytesIO(data), formats=("PNG", "JPEG"))
    if getattr(im, "n_frames", 1) != 1 or (im.format == "PNG" and data[24] == 16):
        im.close()
        raise AssetError("An atlas needs still pictures with at most 8 bits per channel.")
    return im


def _picture(doc, blob, layout, layer, sampler, jpeg):
    """Make one sheet at a time. Every layer samples the same rectangle for a given material."""
    width, height, boxes = layout
    sheet = Image.new("RGBA", (width, height))
    for tile, (x, y, w, h) in boxes.items():
        with _image(doc, blob, tile[layer]) as source:
            im = source.convert("RGBA")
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
    return out.getvalue(), "image/jpeg" if jpeg else "image/png"


def _remap(doc, blob, plans, boxes, width, height):
    """A shared accessor can mean a different region in each material. Never change it in place."""
    data, made = bytearray(blob), {}
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            if part.get("targets"):
                raise AssetError("An atlas doesn't support morph targets.")
            if part.get("material") not in plans:
                continue
            tile, old, new = plans[part["material"]]
            attrs = part["attributes"]
            if new != old and new in attrs:
                raise AssetError("The material needs a separate set of UVs for its atlas, but both sets are taken.")
            index = attrs.get(old)
            if index is None:
                raise AssetError(f"The model is missing {old} for a base color texture.")
            a = doc["accessors"][index]
            if a["count"] != doc["accessors"][attrs["POSITION"]]["count"]:
                raise AssetError("Every vertex needs its own pair of UVs.")
            key = index, tile
            if key not in made:
                valid = a["componentType"] == 5126 or (a["componentType"] in (5121, 5123) and a.get("normalized"))
                if not valid or a["type"] != "VEC2" or not 0 < a["count"] <= len(blob) // 2 or "sparse" in a:
                    raise AssetError("The model needs ordinary two-component texture coordinates.")
                uv = glb._values(doc, blob, index)
                if not uv or any(not (0 <= u <= 1 and 0 <= v <= 1) for u, v in uv):
                    raise AssetError("An atlas needs UVs in the range 0 to 1. Tiled textures cannot share an atlas.")
                x, y, w, h = boxes[tile]
                data.extend(b"\0" * (-len(data) % 4))
                start = len(data)
                for u, v in uv:
                    data.extend(struct.pack("<ff", (x + w * u) / width, (y + h * v) / height))
                made[key] = len(doc["accessors"])
                doc["accessors"].append({"bufferView": len(doc["bufferViews"]), "componentType": 5126, "type": "VEC2", "count": len(uv)})
                doc["bufferViews"].append({"buffer": 0, "target": 34962, "byteOffset": start, "byteLength": len(data) - start})
            attrs[new] = made[key]
    return data


def _maps(material):
    pbr = material.get("pbrMetallicRoughness", {})
    return {kind: info for kind, info in (("base color", pbr.get("baseColorTexture")), ("normal", material.get("normalTexture")),
                                          ("metallic-roughness", pbr.get("metallicRoughnessTexture")),
                                          ("occlusion", material.get("occlusionTexture")), ("emissive", material.get("emissiveTexture"))) if info}


def _layers(doc, blob, active):
    """Only combine a map kind if it fits every participating material without resizing or changing UV sets."""
    layers, samplers, sizes, formats = {}, {}, {}, {}
    first = next(iter(active.values()))  # _maps always lists the base color first
    for kind in first:
        color = kind == "base color"
        if any(kind not in maps or maps[kind].get("texCoord", 0) != maps["base color"].get("texCoord", 0) for maps in active.values()):
            continue
        sources, settings = [], []
        for maps in active.values():
            info = maps[kind]
            if info.get("extensions"):
                raise AssetError("A material uses a texture extension that the atlas cannot keep.")
            texture = doc["textures"][info["index"]]
            sampler = doc["samplers"][texture["sampler"]] if "sampler" in texture else {}
            settings.append({k: sampler.get(k, default) for k, default in DEFAULTS.items()})
            sources.append(texture["source"])
        if any(s != settings[0] for s in settings):
            if color:
                raise AssetError("The base color textures need matching samplers for one atlas.")
            continue
        for n in sources:
            if n not in sizes:
                with _image(doc, blob, n) as im:
                    sizes[n], formats[n] = im.size, im.format
        if not color and any(sizes[n] != sizes[base] for n, base in zip(sources, layers["base color"], strict=True)):
            continue
        layers[kind], samplers[kind] = sources, settings[0]

    # A packed ORM picture already stores occlusion, roughness and metallic in separate channels.
    # Preserve that sharing if the two slots use exactly the same images and sampler.
    shared = ("occlusion" in layers and layers["occlusion"] == layers.get("metallic-roughness")
              and samplers["occlusion"] == samplers["metallic-roughness"])
    if shared:
        del layers["occlusion"], samplers["occlusion"]
    indices = {kind: i for i, kind in enumerate(layers)}
    if shared:
        indices["occlusion"] = indices["metallic-roughness"]

    # The same base color with two different normal maps needs two distinct tiles.
    tiles = {i: tuple(sources[n] for sources in layers.values()) for n, i in enumerate(active)}
    unique = {tile: sizes[tile[0]] for tile in tiles.values()}
    if len(unique) < 2:
        raise AssetError("An atlas needs at least two different sets of material pictures in use.")
    if sum((w + 2) * (h + 2) for w, h in unique.values()) > LIMIT ** 2 or any(max(size) + 2 > LIMIT for size in unique.values()):
        raise AssetError(f"The textures are too large for a {LIMIT} by {LIMIT} atlas.")
    jpeg = all(formats[n] == "JPEG" for n in layers["base color"])
    return tiles, indices, samplers, _layout(unique, 8 if jpeg else 1), jpeg


def _pack(doc, blob, join_meshes):
    if doc.get("animations") or doc.get("skins"):
        raise AssetError("Texture atlasing needs a static GLB.")
    if set(doc.get("extensionsUsed", [])) - {"KHR_materials_unlit"} or doc.get("extensionsRequired"):
        raise AssetError("Texture atlasing doesn't support this model's GLB extensions.")
    if any("uri" in item for key in ("buffers", "images") for item in doc.get(key, [])):
        raise AssetError("Texture atlasing needs a self-contained GLB with embedded pictures.")
    used = {p.get("material") for mesh in doc["meshes"] for p in mesh["primitives"]}
    materials = {i: _maps(m) for i, m in enumerate(doc.get("materials", []))}
    active = {i: maps for i, maps in materials.items() if i in used and "base color" in maps}
    if len(active) < 2:
        raise AssetError("An atlas needs at least two different sets of material pictures in use.")
    tiles, indices, samplers, layout, jpeg = _layers(doc, blob, active)
    width, height, boxes = layout
    plans, others = {}, []
    for i, maps in materials.items():
        if i not in active:
            others.extend(maps.values())
            continue
        kept = [info for kind, info in maps.items() if kind not in indices]
        others.extend(kept)
        old = maps["base color"].get("texCoord", 0)
        new = old
        if any(t.get("texCoord", 0) == old for t in kept):
            if old != 0:
                raise AssetError("The material needs a free second set of UVs for its atlas.")
            new = 1  # preserve the original UVs for maps that could not be packed
        plans[i] = tiles[i], f"TEXCOORD_{old}", f"TEXCOORD_{new}"
        for kind, index in indices.items():
            maps[kind].update(index=index, texCoord=new)
    data = _remap(doc, blob, plans, boxes, width, height)
    pictures = {i: _picture(doc, blob, layout, i, sampler, jpeg and i == 0) for i, sampler in enumerate(samplers.values())}
    _textures(doc, others, samplers, next(iter(tiles.values())))
    before = primitives.draws(doc)
    savings = primitives.merge(doc, data, plans, join_meshes)
    result = glb.rebuilt(doc, data, pictures)
    return result, {"pictures": len(boxes), "width": width, "height": height, "format": "JPEG" if jpeg else "PNG",
                    "maps": list(indices), "original_draws": before, "draws": primitives.draws(doc),
                    "join_meshes": join_meshes, "mesh_draw_savings": savings}


def _textures(doc, others, samplers, first):
    """Put the atlases first, then reindex the textures still used by other maps."""
    images, textures, samples = [], [], []
    for source, sampler in zip(first, samplers.values(), strict=True):
        # A mipmap of the whole atlas would mix neighboring pictures. Keep the within-level filter.
        sample = {"wrapS": CLAMP, "wrapT": CLAMP, "magFilter": sampler["magFilter"],
                  "minFilter": NEAREST if sampler["minFilter"] in (NEAREST, 9984, 9986) else LINEAR}
        if sample not in samples:
            samples.append(sample)
        textures.append({"source": len(images), "sampler": samples.index(sample)})
        images.append({"bufferView": doc["images"][source]["bufferView"]})  # rebuilt sets the atlas MIME type
    kept, indices, sampler_ids = {}, {}, {}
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


def pack(data, *, join_meshes=False):
    """Build the candidate in memory so the caller can skip it when neither metric improves."""
    try:
        if len(data) < 20 or struct.unpack_from("<I", data, 8)[0] != len(data):
            raise ValueError
        result, details = _pack(*glb.split(data), join_meshes)
        return result, details | {"original_bytes": len(data), "bytes": len(result)}
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, TypeError, ValueError, struct.error, Image.DecompressionBombError) as e:
        raise AssetError("Could not read the GLB's embedded PNG or JPEG textures and UVs.") from e
