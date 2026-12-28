"""Rebuilds hf-3d-index.json: every model of the 3D sets codepawl keeps on Hugging Face as plain GLB, with the maker, license, real size and checksum of each.
Quaternius kits the tool already has are left out. Pinned to each dataset's newest commit. Kenney's kits have their own index (make_kenney_3d.py), which also knows kits.
Run: uv run python -m scripts.make_hf_3d [set ...]   (then run the tests). Sets not named stay as they are."""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import sources
from scripts import hub

OUT = Path(sources.__file__).parent / "hf-3d-index.json"
SETS = {"googlepoly": "google-poly-glb", "abo": "abo-glb", "simready": "simready-glb", "scannedobjects": "scanned-objects-glb", "motion100": "100style-glb",
        "worldfish": "world-fish-glb", "pixelatlas": "pixel-atlas-glb", "quaternius3d": "quaternius-glb", "objaverse": "objaverse-clean-glb"}
CREDIT = {"CC0-1.0": "", "CC-BY-4.0": "CC-BY-4.0"}  # objaverse: each model has its own license


def words(*parts):
    return " ".join(dict.fromkeys(" ".join(str(p) for p in parts if p).split()))


def row(name, r):
    """-> (title, maker, words to search, size in metres, details)"""
    if name == "googlepoly":
        return r["title"], r["authors"], r["category"], None, ""
    if name == "abo":
        return r["name"], "Amazon.com", words(r["product_type"], r["color"], r["material"], r["style"]), r["size_metres"], ""
    if name == "simready":
        return re.sub(r"_[a-z]\d+$", "", r["asset"]).replace("_", " "), "NVIDIA SimReady", r["category"], None, ""
    if name == "scannedobjects":
        return r["name"], "Google Research", words(r["category"], r["brand"]), r["size_metres"], ""
    if name == "motion100":
        return r["title"], "Ian Mason (The 100STYLE Dataset)", words(r["movement_name"], r["description"], "motion capture"), None, f"{r['seconds']:.0f} seconds"
    if name == "worldfish":
        return r["title"], "CodePawl (fish-kit method by nachat_dayo)", words("fish", r["scientific"], r["family"], r["zone"], r["water"]), None, f"up to {r['max_length_cm']} cm in life" if r.get("max_length_cm") else ""
    if name == "pixelatlas":
        return r["title"], "Angais (Pixel Art Atlas), 3D by CodePawl", words(r["caption"]), None, ""
    if name == "objaverse":
        return " ".join(r["title"].split()), r["authors"], (r["category"] or "").replace("-", " "), None, "animated" if r["animations"] else ""
    return r["title"], "Quaternius", r["kit"], None, ", ".join(w for w in (moves(r["clips"]) if r["animated"] else "", "rigged" if r["rigged"] else "") if w)


def moves(clips):
    """["Alien_Idle", "Alien_Walk"] -> animated: Idle, Walk"""
    names = list(dict.fromkeys(c.rpartition("|")[2] for c in clips))
    start = os.path.commonprefix(names)
    start = start[:start.rfind("_") + 1] if len(names) > 1 else ""
    return "animated" + (f": {', '.join(n.removeprefix(start) for n in names)}" if names else "")


def plain(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def new_kits(rows):
    """The Quaternius kits the quaternius source doesn't have: left out is a kit where it has a model of the same name for every single one."""
    q = sources.SOURCES["quaternius"]
    ours = {plain(Path(f).stem) for p in q.packs for f in q.index(p)}
    return {r["kit_slug"] for r in rows if not {plain(r["title"]), plain(r["id"].split("__", 1)[-1])} & ours}


def one(name):
    dataset = f"codepawl/{SETS[name]}"
    sha = hub.newest(dataset)
    rows = hub.lines(dataset, sha, "metadata.jsonl")
    # sha256 (64 letters) for big files, git's own sha1 (40) for the small ones
    known, models = {f["path"]: (f.get("lfs") or f)["oid"] for f in hub.listing(dataset, sha, "engine")}, {}
    if name == "quaternius3d":
        kits = new_kits(rows)
        rows = [r for r in rows if r["kit_slug"] in kits]
    for r in rows:
        path = (r.get("files") or {}).get("engine") or f"engine/{r.get('id') or r['asset']}/{r.get('id') or r['asset']}.glb"
        if path not in known:
            continue
        title, maker, tags, size, detail = row(name, r)
        page = r["poly_url"].rpartition("/")[2] if name == "googlepoly" else r["source_url"] if name in ("quaternius3d", "objaverse") else ""
        models[path.split("/")[1]] = [title, maker, tags, r["triangles"], size, detail, known[path], page] + ([CREDIT[r["license"]]] if name == "objaverse" else [])
    print(name, len(models), "of", len(rows))
    return name, {"dataset": f"{dataset}@{sha}", "models": models}


def main():
    with ThreadPoolExecutor(4) as pool:
        index = (json.loads(OUT.read_text(encoding="utf-8")) if sys.argv[1:] else {}) | dict(pool.map(one, sys.argv[1:] or SETS))
    OUT.write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    print(OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
