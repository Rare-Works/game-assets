"""Builds game-assets-unity.tgz, the package as Unity's Package Manager installs it from a file.

    python scripts/make_unity_tgz.py [folder]
"""
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).parent.parent

if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets-unity.tgz"
    out.parent.mkdir(parents=True, exist_ok=True)
    package = ROOT / "tools" / "unity"
    with tarfile.open(out, "w:gz") as t:
        for path in sorted(p for p in package.rglob("*") if p.is_file()):
            t.add(path, "package/" + path.relative_to(package).as_posix())
    print(f"{out}: {out.stat().st_size // 1024} KB")
