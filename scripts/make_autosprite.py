"""Rebuilds autosprite-index.json from the list AutoSprite's free library shows on its own pages. Every sheet and model is downloaded once and measured, so frames, sizes, triangles and clips are what the files hold.
Run: uv run python -m scripts.make_autosprite <folder to keep the downloads in>   (then run the tests)"""
import hashlib
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image

from game_assets import glb, net, sheets, sources

SITE = "https://www.autosprite.io"
# Its tags call everything pixel art. These are drawn smooth (looked through 2026-12-27).
PAINTED = {"hooded-blade", "red-dragon", "witch", "ninja", "goblin", "wanderer", "dancer"}
# Sheets that end far from where they began, so they jump when they start over (each last frame measured against the first, then looked at).
ONCE = {"hooded-blade/attack", "hooded-blade/jump", "paladin/motion", "goblin/motion", "wanderer/motion", "dancer/motion", "water-vortex/loop"}


def pieces():
    """What the three pages of the library list."""
    found = {}
    for page in ("free-sprite-sheets", "free-sprites", "free-3d-models"):
        text = net.get(f"{SITE}/{page}", 0).decode("utf-8")
        text = "".join(json.loads(f'"{part}"') for part in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', text))
        for m in re.finditer(r'\{"slug":"', text):
            d, _ = json.JSONDecoder().raw_decode(text[m.start():])
            if "bucket" in d:
                found[d["bucket"], d["slug"]] = d
    return found


def main(folder):
    def kept(path):
        file = Path(folder) / path
        if not file.exists():
            net.write_atomic(file, net.get(sources.AutoSprite.FILES + path, keep=False))
        return file.read_bytes()

    out = {}
    for (bucket, slug), d in sorted(pieces().items()):
        said = {"title": d["title"], "about": d["summary"].replace(" — ", ": "), "tags": [t for t in d["tags"] if t not in ("pixel art", "motion", "sidescroller", "isometric")]}
        if bucket == "3d-models":
            data = kept(d["model"]["file"])
            motion = glb.motion(data)
            low, high = glb.bounds(data, moving=bool(motion["clips"]))
            out[f"{slug}-3d"] = said | {"page": f"free-3d-models/{slug}", "file": d["model"]["file"], "sha256": hashlib.sha256(data).hexdigest(), "triangles": glb.triangles_drawn(data), "high": round(high[1] - low[1], 3),
                                        "clips": [c[0] for c in motion["clips"]], "rigged": bool(motion["joints"]), "webp": "EXT_texture_webp" in glb.document(data).get("extensionsUsed", [])}
            continue
        moves = {}
        for a in d["animations"]:
            data = kept(a["sheet"])
            size, listed = sheets.stated({"sheet.json": kept(a["atlas"])})
            with Image.open(io.BytesIO(data)) as im:
                across, alpha = im.width // size[0], im.convert("RGBA").getchannel("A").point(lambda v: 255 * (v > 60))
                # play numbers frames row by row, so their list has to run that way without gaps.
                if [(x, y) for x, y, _ in listed] != [(n % across * size[0], n // across * size[1]) for n in range(len(listed))]:
                    sys.exit(f"{slug}/{a['kind']}: its frames don't follow each other row by row")
                boxes = [alpha.crop((x, y, x + size[0], y + size[1])).getbbox() for x, y, _ in listed]
            if not all(boxes):
                sys.exit(f"{slug}/{a['kind']}: a frame in its list is empty")
            tall = sorted(b[3] - b[1] for b in boxes)
            moves[a["kind"]] = [*size, len(listed), tall[len(tall) // 2], hashlib.sha256(data).hexdigest(), f"{slug}/{a['kind']}" not in ONCE]
        # A search shows the first sheet: standing still and seen from the front, when there is one.
        out[slug] = said | {"page": f"free-{bucket}/{slug}", "folder": f"{bucket}/{slug}", "look": "painted" if slug in PAINTED else "pixel", "sheets": dict(sorted(moves.items(), key=lambda m: (not m[0].startswith("idle"), "down" not in m[0])))}
    (Path(sources.__file__).parent / "autosprite-index.json").write_text("{\n" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in out.items()) + "\n}\n", encoding="utf-8", newline="\n")
    print(sum("sheets" in d for d in out.values()), "drawn pieces with", sum(len(d.get("sheets", [])) for d in out.values()), "sheets,", sum("triangles" in d for d in out.values()), "models")


if __name__ == "__main__":
    main(sys.argv[1])
