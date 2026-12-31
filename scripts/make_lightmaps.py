"""Rebuilds lightmaps-index.json from the light map collection on Hugging Face, pinned to its newest commit. What we read at the maker's own site already is left out.
Run: uv run python -m scripts.make_lightmaps   (then run the tests)"""
import collections
import csv
import io
import json
import re
import sys
from pathlib import Path

from game_assets import licenses, sources
from scripts import hub

DATASET = "leodriesch/open-hdri-1k"
OURS = {"Poly Haven", "ambientCG"}


def main():
    commit = hub.newest(DATASET)
    maps = {}
    for split in ("train", "validation", "test"):
        for d in csv.DictReader(io.StringIO(hub.file(DATASET, commit, f"{split}.csv").decode("utf-8"))):
            if d["source"] in OURS:
                continue
            if not licenses.classify(d["license"])["license"]:
                sys.exit(f"{d['id']}: {d['license']}")
            if d["file_path"] != f"data/{d['source'].lower().replace(' ', '')}/{d['id']}/{d['id']}_1k.exr" or d["id"] in maps:
                sys.exit(f"unexpected path or a second one: {d['file_path']}")
            title = re.sub(r"_[0-9a-f]{8}$", "", d["id"]).replace("-", " ").replace("_", " ").strip().capitalize()
            maps[d["id"]] = [title, d["source"], "" if d["author"] == d["source"] else d["author"], d["category"].replace("_", " "), d["lighting"].replace("_", " "), split, d["sha256"]]
    rows = ",\n".join(f"{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(maps.items()))
    out = Path(sources.__file__).parent / "lightmaps-index.json"
    out.write_text(f'{{"dataset":"{DATASET}@{commit}","maps":{{{rows}}}}}\n', encoding="utf-8", newline="\n")
    print(len(maps), collections.Counter(m[1] for m in maps.values()))


if __name__ == "__main__":
    main()
