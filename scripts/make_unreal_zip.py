"""Builds game-assets-unreal.zip, unpacked in a game's Plugins folder.

    python scripts/make_unreal_zip.py [folder]
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
PLUGIN = ROOT / "tools" / "unreal" / "GameAssets"


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets-unreal.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in [PLUGIN / "GameAssets.uplugin", *sorted(PLUGIN.rglob("*.py"))]:
            z.write(path, path.relative_to(PLUGIN.parent).as_posix())
        z.write(ROOT / "LICENSE", "GameAssets/LICENSE")
    print(f"{out}: {out.stat().st_size // 1024} KB")
