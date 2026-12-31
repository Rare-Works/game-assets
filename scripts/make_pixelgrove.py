"""Rebuilds pixelgrove-index.json from the list in our asset pack, pinned to its newest commit. Its folder pixel-grove has the program that drew the sheets, and says how.
Run: uv run python -m scripts.make_pixelgrove [a local copy of the asset pack]   (then run the tests)"""
import json
import subprocess
import sys
from pathlib import Path

from game_assets import net, sources

REPO = "Rare-Works/super-rare-asset-pack"


def main(local=""):
    if local:
        commit = subprocess.run(["git", "-C", local, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        listed = json.loads((Path(local) / "pixel-grove/list.json").read_text(encoding="utf-8"))
    else:
        commit = json.loads(net.get(f"https://api.github.com/repos/{REPO}/commits/main", 0))["sha"]
        listed = json.loads(net.get(f"https://raw.githubusercontent.com/{REPO}/{commit}/pixel-grove/list.json"))
    sprites = {key: [d["name"][0].upper() + d["name"][1:], d["category"], {style: [s["w"], s["h"], s["frames"], s["sha256"][:12]] for style, s in d["styles"].items()}] for key, d in listed["sprites"].items()}
    out = Path(sources.__file__).parent / "pixelgrove-index.json"
    out.write_text(json.dumps({"sheets": f"{REPO}@{commit}", "art": listed["commit"], "sprites": sprites}, ensure_ascii=False, separators=(",", ":")).replace(']}],"', ']}],\n"') + "\n", encoding="utf-8", newline="\n")
    print(len(sprites), "subjects,", sum(len(s[2]) for s in sprites.values()), "sheets")


if __name__ == "__main__":
    main(*sys.argv[1:])
