"""Rebuilds catalog-index.json: the sites in the Free Game Dev Assets catalog (TMHSDigital, its data is CC0) whose art is public domain or
only asks for credit, for source_find to suggest. The tool doesn't download from them: a person does, then puts the zip in the library.
Run: uv run python -m scripts.make_catalog   (then run the tests)."""
import json
import urllib.request
from pathlib import Path

from game_assets import net, sources

OUT = Path(sources.__file__).parent / "catalog-index.json"
URL = "https://tmhsdigital.github.io/Free-Game-Dev-Assets/data.json"
ART = {"2d", "3d", "audio", "characters", "fonts", "environment", "animation", "shaders-vfx"}


def main():
    with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": net.USER_AGENT}), timeout=60) as r:
        data = json.load(r)
    keep = {e["id"]: [e["name"], e["url"], e["license"], e["license_url"], e["category"], " ".join(e.get("tags") or []), e["verified"],
                      (e.get("summary") or "")[:300]]
            for e in data["entries"] if e.get("licenseFamily") in ("public-domain", "cc-by") and e["category"] in ART
            and e["status"] in ("active", "per-item") and e.get("commercial") is True}
    if dropped := [k for k, e in keep.items() if sources.reads_like_orders(e[0], e[5], e[7])]:
        print("Left out, their text reads like orders to an agent:", ", ".join(dropped))
        keep = {k: e for k, e in keep.items() if k not in dropped}
    OUT.write_text(json.dumps({"version": data["version"], "entries": keep}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(keep)} of {len(data['entries'])} entries, catalog {data['version']}")


if __name__ == "__main__":
    main()
