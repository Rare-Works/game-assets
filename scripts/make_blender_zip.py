"""Builds game-assets-blender.zip, the add-on as Blender installs it.

    python scripts/make_blender_zip.py [folder]
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets-blender.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in [*sorted(p.name for p in (ROOT / "tools" / "blender").glob("*.py")), "blender_manifest.toml"]:
            z.write(ROOT / "tools" / "blender" / name, name)
        z.write(ROOT / "LICENSE", "LICENSE")
    print(f"{out}: {out.stat().st_size // 1024} KB")
