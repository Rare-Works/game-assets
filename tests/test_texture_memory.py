"""Offline checks for asset_audit(textures=True)."""
import asyncio
import base64
import hashlib
import io
import json
import struct
from pathlib import Path

import pytest
from PIL import Image

from game_assets import glb, project, server, texture_memory


def picture(width, height, fmt="PNG"):
    stream = io.BytesIO()
    Image.new("RGB", (width, height), "teal").save(stream, fmt)
    return stream.getvalue()


def game(root, slots):
    data = project.load(root)
    for slot, files in slots.items():
        digests = {}
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            digests[name] = hashlib.sha256(content).hexdigest()
        data["assets"][slot] = dict(files=digests, status="final", title=slot, author="Test", license="CC0", source="fixture")
    project.save(root, data)
    return str(root)


@pytest.mark.parametrize("size,total", [((4096, 4096), 89478484), ((7, 3), 100), ((1, 9), 64), ((1, 1), 4)])
def test_exact_mip_chain(size, total):
    assert texture_memory.mip_bytes(*size) == total


def test_audit_default_and_mcp(tmp_path):
    root = game(tmp_path, {"wall": {"wall.png": picture(1024, 512)}})
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert server.asset_audit(root) == server.asset_audit(root, textures=False) == (
        "placeholder: 0\nfinal: 1\n  wall: wall by Test, CC0\nsize: 0.0 MB in all\nproblems: 0")
    result = asyncio.run(server.mcp.call_tool("asset_audit", {"project": root, "textures": True}))
    assert not result.is_error
    text = result.content[0].text
    assert "size on disk:" in text and "RGBA8" in text and "encoded." in text
    assert "wall / wall.png: 1024 × 512, 2.0 MiB base, 2.7 MiB with mipmaps" in text
    assert "At 512 × 256: 682.7 KiB with mipmaps, saving 2.0 MiB" in text
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir()}


def test_maps_shared_by_materials_and_copied_into_lods(tmp_path):
    image = picture(8, 8)
    doc = {"asset": {"version": "2.0"}, "images": [{"name": "Stone", "uri": "stone.png"}],
           "textures": [{"source": 0}, {"source": 0}],
           "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}},
                         {"emissiveTexture": {"index": 1}}]}
    model = glb.pack(json.dumps(doc), lambda name: image)
    root = game(tmp_path, {"arch": {"arch.glb": model, "arch.lod1.glb": model}, "stone": {"stone.png": image}})
    text = server.asset_audit(root, textures=True)
    assert "1 unique, 256 B base, 340 B with mipmaps, 0 unknown" in text
    assert "arch.glb image 0 Stone (baseColor, emissive)" in text
    assert text.count("Possible duplicate") == 2 and "arch.lod1.glb" in text and "stone.png" in text
    short = server.asset_audit(root, short=True, textures=True)
    assert "Possible duplicates: 2" in short and "arch.lod1.glb" not in short


def test_a_bad_image_does_not_hide_the_others(tmp_path):
    uri = "data:image/png;base64," + base64.b64encode(picture(7, 3)).decode()
    doc = {"asset": {"version": "2.0"}, "images": [{"bufferView": -1}, {"uri": "https://example.invalid/a.png"},
           {"uri": "../outside.png"}, {"uri": uri}], "materials": [{"normalTexture": {"index": 0}}],
           "textures": [{"extensions": {"EXT_texture_webp": {"source": 3}}}]}
    raw = json.dumps(doc).encode()
    raw += b" " * (-len(raw) % 4)
    model = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(raw), len(raw), b"JSON") + raw
    root = game(tmp_path, {"gate": {"gate.glb": model, "bad.glb": b"glTF", "broken.png": b"bad",
                                    "absent.jpg": b"", "packed.ktx2": b"unsupported", "music.ogg": b""}})
    (tmp_path / "absent.jpg").unlink()
    text = server.asset_audit(root, textures=True)
    assert "gate.glb image 3 (normal): 7 × 3, 84 B base, 100 B with mipmaps" in text
    assert "7 unknown" in text and "missing: absent.jpg" in text
    assert "bad.glb: unknown" in text and "packed.ktx2: unknown" in text and "music.ogg" not in text


def test_unknown_on_permission_error(tmp_path, monkeypatch):
    root = game(tmp_path, {"gate": {"locked.png": picture(2, 2), "ok.png": picture(1, 1)}})
    original = Path.open

    def restricted(path, *args, **kwargs):
        if path.name == "locked.png":
            raise PermissionError
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", restricted)
    text = server.asset_audit(root, textures=True)
    assert "locked.png: unknown" in text and "ok.png: 1 × 1" in text
    assert "saving" not in text and "unreadable: locked.png" in text


def test_separate_looks_sorted_and_short(tmp_path):
    image = picture(16, 8, "JPEG")
    root = game(tmp_path, {"grass": {"grass/normal.png": picture(3, 4), "grass/color.jpg": image,
                                    "grass/ao.webp": picture(6, 6, "WEBP"), "tiny.png": picture(1, 1)},
                           "winter/grass": {"snow.jpg": image}, "summer/grass": {"sun.jpg": image}})
    text = server.asset_audit(root, textures=True)
    assert "shared slots: 4 unique" in text and "look winter: 1 unique" in text and "look summer: 1 unique" in text
    assert "duplicate" not in text
    assert text.index("color.jpg (color)") < text.index("ao.webp (ao)") < text.index("normal.png (normal)") < text.index("tiny.png")
    short = server.asset_audit(root, short=True, textures=True)
    assert "4 unique" in short and "tiny.png" not in short and "snow.jpg" in short


def test_a_non_texture_project_keeps_the_usual_summary(tmp_path):
    root = game(tmp_path, {"theme": {"music.ogg": b""}})
    assert "no placed images found" in server.asset_audit(root, textures=True)
    assert "GPU texture" not in server.asset_audit(root, short=True)


def test_same_dimensions_do_not_imply_same_texture(tmp_path):
    files = {"first.jpg": picture(32, 32, "JPEG"), "second.png": picture(32, 32)}
    root = game(tmp_path, {"wall": files})
    assert "2 unique" in server.asset_audit(root, textures=True)
    (tmp_path / "first.jpg").write_bytes(files["first.jpg"][:-20])
    text = server.asset_audit(root, textures=True)
    assert "first.jpg: unknown" in text and "second.png: 32 × 32" in text
    assert "changed since it was placed: first.jpg" in text


@pytest.mark.parametrize("short", [False, True])
def test_decode_limit_checked_before_loading_pixels(tmp_path, monkeypatch, short):
    from PIL import PngImagePlugin

    root = game(tmp_path, {"wall": {"large.png": picture(5, 4), "ok.png": picture(8, 2)}})
    monkeypatch.setattr(texture_memory, "_MAX_DECODE_PIXELS", 16)
    load = PngImagePlugin.PngImageFile.load

    def bounded(image, *args, **kwargs):
        assert image.size == (8, 2)
        return load(image, *args, **kwargs)

    monkeypatch.setattr(PngImagePlugin.PngImageFile, "load", bounded)
    text = server.asset_audit(root, short=short, textures=True)
    assert "2 unique, 144 B base" in text and "0 unknown" in text
    assert "ok.png: 8 × 2" in text and "large.png: 5 × 4" in text
    assert text.count("file not fully checked") == 1


@pytest.mark.parametrize("short", [False, True])
def test_large_jpeg_header_in_totals_and_ranking(tmp_path, monkeypatch, short):
    from PIL import JpegImagePlugin

    # Advertise 8K in a tiny JPEG so the test itself never allocates an 8K image.
    data = bytearray(picture(8, 8, "JPEG"))
    start = data.index(b"\xff\xc0") + 5
    data[start:start + 4] = struct.pack(">HH", 8192, 8192)
    root = game(tmp_path, {"wall": {"a.png": picture(32, 32), "b.png": picture(16, 16), "c.png": picture(8, 8),
                                    "wall.jpg": data, "z-copy.jpg": data}})
    monkeypatch.setattr(JpegImagePlugin.JpegImageFile, "load", lambda image: pytest.fail("decoded the 8K JPEG"))
    text = server.asset_audit(root, short=short, textures=True)
    assert "4 unique, 256.0 MiB base, 341.3 MiB with mipmaps, 0 unknown" in text
    assert text.index("wall.jpg: 8192 × 8192") < text.index("32 × 32")
    assert "header only" in text and "file not fully checked" in text
    assert "At 4096 × 4096: 85.3 MiB with mipmaps, saving 256.0 MiB" in text
    assert "counted once" in text
    assert ("c.png: 8 × 8" in text) == (not short)
