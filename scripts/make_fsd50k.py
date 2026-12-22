"""Rebuilds fsd50k-index.json, the clips of FSD50K that are CC0 or CC-BY, from a copy on Hugging Face at its newest commit.

    uv run python -m scripts.make_fsd50k   (then run the tests)
"""
import csv
import io
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

from game_assets import licenses, net
from scripts.make_packs import write_lines

DATASET = "Fhrozen/FSD50k"
OUT = Path(__file__).parent.parent / "game_assets" / "fsd50k-index.json"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT}), timeout=120) as r:
        return r.read(), r.headers.get("Link") or ""


def files(commit, folder):
    """-> {clip id: (sha256, bytes)}"""
    url, found = f"https://huggingface.co/api/datasets/{DATASET}/tree/{commit}/{folder}?limit=1000", {}
    while url:
        data, link = get(url)
        found |= {Path(f["path"]).stem: (f["lfs"]["oid"], f["size"]) for f in json.loads(data) if f["path"].endswith(".wav") and f.get("lfs")}
        url = next(iter(re.findall(r'<([^>]+)>; rel="next"', link)), "")
    return found


def main():
    commit = json.loads(get(f"https://huggingface.co/api/datasets/{DATASET}")[0])["sha"]
    base = f"https://huggingface.co/datasets/{DATASET}/resolve/{commit}"
    clips, seen = {}, Counter()
    for split in ("dev", "eval"):
        about = json.loads(get(f"{base}/metadata/{split}_clips_info_FSD50K.json")[0])
        heard = {r["fname"]: r["labels"].replace("_", " ").replace(",", " ") for r in csv.DictReader(io.StringIO(get(f"{base}/labels/{split}.csv")[0].decode()))}
        there = files(commit, f"clips/{split}")
        for key, clip in sorted(about.items(), key=lambda x: int(x[0])):
            got = licenses.classify(clip["license"])
            seen[clip["license"]] += 1
            if not (got["license"] or got["credit"]) or key not in there or not clip["uploader"]:
                continue
            title = re.sub(r"\.(wav|aiff?|flac|ogg|mp3|m4a)$", "", re.sub(r"\s+", " ", clip["title"]).strip(), flags=re.I)[:80]
            words = " ".join(dict.fromkeys(f"{heard.get(key, '')} {' '.join(clip['tags'][:10])}".lower().replace("-", " ").split()))
            sha, size = there[key]
            # Half the checksum is still 128 bits. The clips are mono, 16 bit, 44.1 kHz, so the size gives the length.
            clips[key] = [title or key, words[:160], clip["uploader"], got["credit"] or "", split, sha[:32], round((size - 44) / 88200, 1)]
    write_lines(OUT.name, {"dataset": f"{DATASET}@{commit}", "clips": clips})
    print(seen.most_common())
    print(f"{len(clips)} of {seen.total()}, {OUT.stat().st_size // 1024:,} KB, {Counter(c[3] or 'CC0' for c in clips.values())}")


if __name__ == "__main__":
    main()
