"""Rebuilds kenney-3d-index.json: every model of Kenney's 3D kits as codepawl/kenney-glb on Hugging Face keeps them (plain GLB, no decoder needed),
with each file's checksum. Pinned to the dataset's newest commit. kenney.nl itself blocks AI agents and is never contacted.
Run: uv run python -m scripts.make_kenney_3d   (then run the tests)."""
import json
import re
import urllib.request
from pathlib import Path

from game_assets import net, sources

OUT = Path(sources.__file__).parent / "kenney-3d-index.json"
DATASET = "codepawl/kenney-glb"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT}), timeout=60) as r:
        return r.read(), r.headers.get("Link") or ""


def tree(sha, folder):
    """{path: ("sha1", git checksum) or ("sha256", checksum)} of every file under folder, page by page."""
    out, url = {}, f"https://huggingface.co/api/datasets/{DATASET}/tree/{sha}/{folder}?recursive=true"
    while url:
        body, link = get(url)
        for f in json.loads(body):
            if f["type"] == "file":
                out[f["path"]] = ["sha256", f["lfs"]["oid"]] if f.get("lfs") else ["sha1", f["oid"]]
        url = next(iter(re.findall(r'<([^>]+)>;\s*rel="next"', link)), "")
    return out


def main():
    sha = json.loads(get(f"https://huggingface.co/api/datasets/{DATASET}")[0])["sha"]
    rows = [json.loads(line) for line in get(f"https://huggingface.co/datasets/{DATASET}/resolve/{sha}/metadata.jsonl")[0].decode("utf-8").splitlines() if line.strip()]
    sums = tree(sha, "engine") | tree(sha, "thumbs")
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
