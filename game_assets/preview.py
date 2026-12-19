"""Contact sheets, so an agent picks by looking at the art next to the game it has to fit."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import resvg_py
from PIL import Image, ImageDraw, ImageFont

from . import CACHE, AssetError, net
from .project import inside

CELL, LABEL, COLUMNS = 256, 34, 4
BLENDER_SECONDS = 170


def blender():
    paths = [os.environ.get("GAME_ASSETS_BLENDER"), shutil.which("blender"),
             *sorted(Path("C:/Program Files/Blender Foundation").glob("Blender */blender.exe"), reverse=True),
             "/Applications/Blender.app/Contents/MacOS/Blender"]
    return next((str(p) for p in paths if p and Path(p).exists()), None)


def _model_key(asset):
    """ref names the exact files (a commit, checksums, a link); a zip can be replaced in place, so its date counts too."""
    changed = Path(asset.ref["zip"]).stat().st_mtime_ns if "zip" in asset.ref else ""
    return CACHE / "renders" / (hashlib.sha256(f"{asset.id}|{asset.ref}|{changed}".encode()).hexdigest() + ".png")


def _render_models(todo):
    """todo: [(source, asset)]. One Blender run renders them all. Returns {asset id: why it failed}."""
    exe, failed = blender(), {}
    if not exe:
        return {a.id: "no Blender on this computer" for _, a in todo}

    def prepare(item):
        source, asset = item
        fmt = next((f for f in ("glb", "fbx", "obj") if f in asset.formats), None)
        if not fmt:
            return asset, None, f"only comes as {', '.join(asset.formats)}" if asset.formats else "a pack with no picture; open it to see its models"
        try:
            return asset, source.fetch(asset, fmt, "1k"), ""
        except AssetError as e:
            return asset, None, str(e)

    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(6) as pool:
        jobs = []
        for n, (asset, files, why) in enumerate(pool.map(prepare, todo)):
            if files is None:
                failed[asset.id] = why
                continue
            folder = Path(tmp).resolve() / str(n)
            try:
                for name, data in files.items():
                    net.write_atomic(inside(folder, name), data)  # names come from the pack
            except AssetError as e:
                failed[asset.id] = str(e)
                continue
            main = next(name for name in files if name.startswith("model."))
            jobs.append({"model": str(folder / main), "out": str(_model_key(asset)), "id": asset.id})
        if jobs:
            (CACHE / "renders").mkdir(parents=True, exist_ok=True)
            job_file = Path(tmp) / "jobs.json"
            job_file.write_text(json.dumps(jobs), encoding="utf-8")
            script = Path(__file__).parent / "blender_render.py"
            try:
                # No stdin: the MCP server's own stdin carries the protocol.
                run = subprocess.run([exe, "-b", "--factory-startup", "--python", str(script), "--", str(job_file)], stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=BLENDER_SECONDS)
                errors = [line for line in (run.stdout + run.stderr).splitlines() if "Error" in line]
                why = errors[-1][:200] if errors else "Blender made no picture"
            except subprocess.TimeoutExpired:
                why = "Blender ran out of time; preview fewer models at once"
            failed |= {j["id"]: why for j in jobs if not Path(j["out"]).exists()}
    return failed


def _fit(im):
    """Scales into a cell. Small pixel art grows by whole steps so its pixels stay square."""
    if max(im.size) * 2 <= CELL:
        step = CELL // max(im.size)
        return im.resize((im.width * step, im.height * step), Image.NEAREST)
    im.thumbnail((CELL, CELL), Image.LANCZOS)
    return im


def _font_sample(data):
    im = Image.new("RGBA", (CELL, CELL))
    draw = ImageDraw.Draw(im)
    for y, size, text in ((8, 64, "Aa 12"), (92, 32, "Play Again?"), (140, 24, "ABCDEFGHIJKLM"), (172, 24, "nopqrstuvwxyz"), (204, 16, "Score: 04,795  Lives x3")):
        draw.text((6, y), text, fill="white", font=ImageFont.truetype(io.BytesIO(data), size))
    return im, im.size


def _open(data):
    if isinstance(data, bytes) and (b"<svg" in data[:2000]):
        data = bytes(resvg_py.svg_to_bytes(svg_string=data.decode("utf-8"), width=CELL))
    im = Image.open(io.BytesIO(data) if isinstance(data, bytes) else data)
    return im.convert("RGBA"), im.size


def sheet(items, references=()):
    """items: [(source, asset)]; references: image paths from the game. -> (png bytes, notes)"""
    def thumb(item):
        source, asset = item
        if asset.kind == "audio":
            return None, "sounds have no picture"
        try:
            return source.thumb(asset), ""
        except AssetError as e:
            return None, str(e)

    with ThreadPoolExecutor(6) as pool:
        thumbs = list(pool.map(thumb, items))
    models = [item for item, (data, _) in zip(items, thumbs, strict=True) if item[1].kind == "model" and data is None and not _model_key(item[1]).exists()]
    failed = _render_models(models) if models else {}
    cells, notes = [], []
    for path in references:
        try:
            im, size = _open(path)
            cells.append((im, "YOUR GAME", Path(path).name))
        except OSError as e:
            notes.append(f"Can't open reference {path}: {e}")

    for n, ((_, asset), (data, why)) in enumerate(zip(items, thumbs, strict=True), 1):
        im = size = None
        try:
            if data is not None:
                im, size = _font_sample(data) if {"ttf", "otf"} & set(asset.formats) else _open(data)
            elif asset.kind == "model" and asset.id not in failed:
                im, size = _open(_model_key(asset))
        except (OSError, ValueError) as e:  # ValueError: a broken svg
            why = str(e)
        if im is None:
            notes.append(f"{n}. {asset.id}: no preview ({failed.get(asset.id) or why})")
        real_size = f" {size[0]}x{size[1]}px" if size and asset.kind in ("tileset", "sprite", "background", "ui") else ""
        cells.append((im, f"{n}. {asset.title}", f"{asset.pack or asset.source}{real_size}"))

    rows = (len(cells) + COLUMNS - 1) // COLUMNS
    out = Image.new("RGB", (min(len(cells), COLUMNS) * (CELL + 8), rows * (CELL + LABEL + 8)), "#3a3d42")
    draw, font = ImageDraw.Draw(out), ImageFont.load_default(13)
    for i, (im, top, bottom) in enumerate(cells):
        x, y = i % COLUMNS * (CELL + 8) + 4, i // COLUMNS * (CELL + LABEL + 8) + 4
        if top == "YOUR GAME":
            draw.rectangle((x - 3, y - 3, x + CELL + 2, y + CELL + LABEL), outline="#ffd24a", width=2)
        if im is None:
            draw.text((x + 80, y + 120), "no preview", fill="#999", font=font)
        else:
            im = _fit(im)
            out.paste(im, (x + (CELL - im.width) // 2, y + (CELL - im.height) // 2), im)
        draw.text((x, y + CELL + 1), top[:36], fill="white", font=font)
        draw.text((x, y + CELL + 16), bottom[:40], fill="#b8bec8", font=font)
    buffer = io.BytesIO()
    out.save(buffer, "PNG")
    return buffer.getvalue(), notes
