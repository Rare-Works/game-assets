"""Builds game-assets-godot.zip, the plugin as it goes in a Godot project: unpack it in the project's folder.

    python scripts/make_godot_zip.py [folder]
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
PLUGIN = "addons/game_assets"


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets-godot.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["plugin.cfg", *sorted(p.name for p in (ROOT / "tools" / "godot" / PLUGIN).glob("*.gd"))]:
            z.write(ROOT / "tools" / "godot" / PLUGIN / name, f"{PLUGIN}/{name}")
        z.write(ROOT / "LICENSE", f"{PLUGIN}/LICENSE")
    print(f"{out}: {out.stat().st_size // 1024} KB")
