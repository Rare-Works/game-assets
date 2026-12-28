"""Rebuilds kenney-3d-index.json: every model of Kenney's 3D kits as codepawl/kenney-glb on Hugging Face keeps them (plain GLB, no decoder needed),
with each file's checksum. Pinned to the dataset's newest commit. kenney.nl itself blocks AI agents and is never contacted.
Run: uv run python -m scripts.make_kenney_3d   (then run the tests)."""
import json
from pathlib import Path

from game_assets import sources
from scripts import hub

OUT = Path(sources.__file__).parent / "kenney-3d-index.json"
DATASET = "codepawl/kenney-glb"


def main():
    sha = hub.newest(DATASET)
    rows = hub.lines(DATASET, sha, "metadata.jsonl")
    sums = {f["path"]: ["sha256", f["lfs"]["oid"]] if f.get("lfs") else ["sha1", f["oid"]] for folder in ("engine", "thumbs") for f in hub.listing(DATASET, sha, folder)}
    models = {}
    for r in rows:
        path, thumb = r["files"]["engine"], r.get("thumbnail") or ""
        if r["license"] != "CC0-1.0" or r["kind"] != "model" or path not in sums:
            continue
        models[r["id"]] = [r["title"], r["kit"], r["authors"], r["triangles"], bool(r["animated"]), bool(r["rigged"]), path, r["engine_bytes"], sums[path],
                           thumb if thumb in sums else "", sums.get(thumb, "")]
    OUT.write_text(json.dumps({"dataset": f"{DATASET}@{sha}", "models": models}, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(models)} of {len(rows)} models, {len({m[1] for m in models.values()})} kits")


if __name__ == "__main__":
    main()
