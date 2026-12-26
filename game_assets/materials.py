"""Turns the old kind of material in a .glb into today's. The old one, KHR_materials_pbrSpecularGlossiness, says how shiny a surface is and what color it mirrors;
today's says how rough it is and whether it is metal. three.js no longer reads the old one, and draws such a model without its colors."""
import io
import json
import struct

from PIL import Image, ImageStat

from . import AssetError, glb

OLD = "KHR_materials_pbrSpecularGlossiness"


def old(doc):
    """The materials of the old kind. Not every file lists what its materials use, so the materials themselves are asked."""
    return [m for m in doc.get("materials", []) if OLD in m.get("extensions", {})]


def _picture(doc, blob, named):
    """-> (the number of the picture a material names, the picture), or (None, None) when it can't be read here."""
    try:
        n = doc["textures"][named["index"]]["source"]
        view = doc["bufferViews"][doc["images"][n]["bufferView"]]
        start = view.get("byteOffset", 0)
        im = Image.open(io.BytesIO(blob[start:start + view["byteLength"]]))
        im.load()
        return n, im
    except (KeyError, IndexError, TypeError, OSError, ValueError):
        return None, None


def _mean(im):
    """Its average color, 0 to 1. A small copy is enough for that."""
    return [v / 255 for v in ImageStat.Stat(im.convert("RGB").resize((32, 32))).mean]


def _uses(doc):
    """{number of a picture: how many places in the materials name it}"""
    out = {}

    def look(some, name=""):
        if isinstance(some, dict):
            if name.endswith("Texture") and isinstance(some.get("index"), int):
                n = doc["textures"][some["index"]].get("source")
                out[n] = out.get(n, 0) + 1
            for k, v in some.items():
                look(v, k)
        elif isinstance(some, list):
            for v in some:
                look(v)
    look(doc.get("materials", []))
    return out


def _today(doc, blob, was, see_through, uses, made):
    """The values of today's kind of material. was: the old ones. made: {number of a picture: (its new bytes, its type)}, to which this adds."""
    diffuse, mirrored, shine = was.get("diffuseFactor", [1, 1, 1, 1]), was.get("specularFactor", [1, 1, 1]), was.get("glossinessFactor", 1)
    out = {"baseColorFactor": diffuse, "metallicFactor": 0, "roughnessFactor": 1 - shine}
    if "diffuseTexture" in was:
        out["baseColorTexture"] = was["diffuseTexture"]
    n, im = _picture(doc, blob, was["specularGlossinessTexture"]) if "specularGlossinessTexture" in was else (None, None)
    glossy = im.convert("RGBA").getchannel("A") if im else None
    _, plain = _picture(doc, blob, was["diffuseTexture"]) if "diffuseTexture" in was else (None, None)
    color = [a * b for a, b in zip(diffuse, _mean(plain) if plain else (1, 1, 1), strict=False)]
    mirror = [a * b for a, b in zip(mirrored, _mean(im) if im else (1, 1, 1), strict=True)]
    if not see_through and max(mirror) > 0.25 and max(mirror) > 2 * max(color) and (im or "specularGlossinessTexture" not in was):  # metal: almost black itself, with its color in what it mirrors
        out |= {"baseColorFactor": [*mirrored, 1], "metallicFactor": 1}
        out.pop("baseColorTexture", None)
        if im:
            out["baseColorTexture"] = was["specularGlossinessTexture"]
            out["roughnessFactor"] = 1 - shine * ImageStat.Stat(glossy).mean[0] / 255
    elif im and uses.get(n) == 1:  # how rough each spot is, in green, where today's kind keeps it
        rough = glossy.point([round(255 * (1 - shine * v / 255)) for v in range(256)])
        none = Image.new("L", im.size)
        Image.merge("RGB", (none, rough, none)).save(data := io.BytesIO(), "PNG")
        made[n] = (data.getvalue(), "image/png")
        out |= {"metallicRoughnessTexture": was["specularGlossinessTexture"], "roughnessFactor": 1}
    elif im:
        out["roughnessFactor"] = 1 - shine * ImageStat.Stat(glossy).mean[0] / 255
    return out


def _linear(v):
    """A color as screens show it, as the light glTF counts in."""
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def pale(doc):
    """The plain colors in a model, those that no picture and no unlit material goes with."""
    return [m for m in doc.get("materials", []) if "baseColorTexture" not in (have := m.get("pbrMetallicRoughness", {})) and have.get("baseColorFactor", [1, 1, 1])[:3] != [1, 1, 1]
            and "KHR_materials_unlit" not in m.get("extensions", {})]


def recolored(data):
    """A .glb whose plain colors were saved as screens show them, with the ones glTF wants. As they were, a game shows them pale.
    One that doesn't say it isn't metal counts as metal, which three.js draws nearly black: that is said too."""
    try:
        doc, blob = glb.split(data)
        if not (todo := pale(doc)):
            return data
        for m in todo:
            have = m["pbrMetallicRoughness"]
            have["baseColorFactor"] = [round(_linear(v), 5) for v in have["baseColorFactor"][:3]] + have["baseColorFactor"][3:]
        for m in doc["materials"]:
            if "KHR_materials_unlit" not in m.get("extensions", {}) and "metallicRoughnessTexture" not in (have := m.setdefault("pbrMetallicRoughness", {})):
                have.setdefault("metallicFactor", 0)
        return glb.rebuilt(doc, blob)
    except (AssetError, KeyError, IndexError, TypeError, ValueError, AttributeError, struct.error, json.JSONDecodeError):
        return data


def fixed(asset, data):
    """The .glb of an asset with materials a game shows right."""
    return recolored(mended(data)) if asset.ref.get("screen_colors") else mended(data)


def mended(data):
    """The .glb with today's kind of material, the same bytes when it has no old ones or is packed in a way the tool can't change."""
    try:
        doc, blob = glb.split(data)
        if not (todo := old(doc)):
            return data
        uses, made = _uses(doc), {}
        for m in todo:
            was = m["extensions"].pop(OLD)
            if not m["extensions"]:
                del m["extensions"]
            have = m.get("pbrMetallicRoughness", {})
            if not {"baseColorTexture", "baseColorFactor"} & set(have):  # some files carry both kinds
                m["pbrMetallicRoughness"] = _today(doc, blob, was, m.get("alphaMode", "OPAQUE") != "OPAQUE", uses, made)
        for listed in ("extensionsUsed", "extensionsRequired"):
            if left := [e for e in doc.get(listed, []) if e != OLD]:
                doc[listed] = left
            else:
                doc.pop(listed, None)
        return glb.rebuilt(doc, blob, made)
    except (AssetError, KeyError, IndexError, TypeError, ValueError, AttributeError, struct.error, json.JSONDecodeError):
        return data
