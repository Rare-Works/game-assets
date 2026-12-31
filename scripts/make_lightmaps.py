"""Rebuilds lightmaps-index.json from the light map collection on Hugging Face, pinned to its newest commit. What we read at the maker's own site already is left out,
and so are the few packed in a way that game_assets/exr.py doesn't read. Run: uv run python -m scripts.make_lightmaps   (then run the tests)"""
import collections
import csv
import io
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import exr, licenses, net, sources
from scripts import hub

DATASET = "leodriesch/open-hdri-1k"
OURS = {"Poly Haven", "ambientCG"}


def readable(url):
    """Whether we can make an .hdr of it: its first bytes tell"""
    for wait in (2, 10, 60, None):  # over 2,000 are asked for, so one can go wrong
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT, "Range": "bytes=0-16000"}), timeout=60) as r:
                return exr.convertible(r.read())
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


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
    with ThreadPoolExecutor(8) as pool:
        fits = dict(zip(maps, pool.map(lambda k: readable(f"{hub.FILES}/{DATASET}/resolve/{commit}/data/{maps[k][1].lower().replace(' ', '')}/{k}/{k}_1k.exr"), maps), strict=True))
    maps = {k: m for k, m in maps.items() if fits[k]}
    print(len(fits) - len(maps), "left out: we can't read how they are packed")
    rows = ",\n".join(f"{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(maps.items()))
    out = Path(sources.__file__).parent / "lightmaps-index.json"
    out.write_text(f'{{"dataset":"{DATASET}@{commit}","maps":{{{rows}}}}}\n', encoding="utf-8", newline="\n")
    print(len(maps), collections.Counter(m[1] for m in maps.values()))


if __name__ == "__main__":
    main()
