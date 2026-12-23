"""Builds game_assets/godotstore-index.json: the art packs in Godot's Asset Store that are CC0. Most of the store is code, and that stays out.
Run: uv run python -m scripts.make_godot_store   (then run the tests). It looks into each zip, which takes a minute or two.
"""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import AssetError, licenses, net, sources

OUT = Path(__file__).parent.parent / "game_assets" / "godotstore-index.json"
STORE = sources.SOURCES["godotstore"]
CODE = (".gd", ".cs", ".gdshader", ".gdextension")
LEFT_OUT = {
    "andicraft/inverse-kinematics-example": "an example project",
    "nonormal/natural-lut": "color tables, not art",
    "softwave/space-worm-retro-gui-theme": "fonts and icons in the style of old systems, their makers not named",
}


def listed():
    page, out = 1, []
    while True:
        hits = net.get_json(f"{STORE.API}/search/query/?query=&licenses=CC0%201.0%20Universal&batch_size=50&page={page}", 0)["hits"]
        out += [h["asset"] for h in hits]
        if len(hits) < 50:
            return out
        page += 1


def row(asset):
    """-> (entry, its line in the index, or why it is left out)"""
    entry = f"{asset['publisher']['slug']}/{asset['slug']}"
    if entry in LEFT_OUT:
        return entry, LEFT_OUT[entry]
    if asset["price_cent"]:
        return entry, "not free"
    try:
        with STORE._zip(entry) as z:
            names = [i.filename for i in z.infolist() if not i.is_dir()]
            texts = [licenses.classify_file(n.rpartition("/")[2], sources.read_member(z, n).decode("utf-8", "replace"))["reason"] for n in sources.license_files(names)]
    except AssetError as e:
        return entry, str(e)
    if other := set(texts) - {"CC0", licenses.NOTHING}:
        return entry, f"a text inside says: {', '.join(sorted(other))}"
    kinds = Counter(kind for kind, _ in sources.index_files(names).values())
    code = sum(n.lower().endswith(CODE) for n in names)
    if not kinds or code * 10 > kinds.total():
        return entry, f"{code} files of code, {kinds.total()} of art"
    tags = {t["slug"] for t in asset["tags"]}
    kind = "model" if kinds["model"] else "ui" if tags & {"ui", "gui", "userinterface", "icons", "icon"} else kinds.most_common(1)[0][0]
    return entry, [asset["name"].strip(), asset["publisher"]["name"], kind, " ".join(sorted(tags - {"free", "noai", "royaltyfree"}))]


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        rows = dict(pool.map(row, listed()))
    kept = {entry: r for entry, r in sorted(rows.items()) if isinstance(r, list)}
    OUT.write_text(json.dumps(kept, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    for entry, why in sorted(rows.items()):
        if entry not in kept:
            print(f"left out {entry}: {why}")
    print(f"{len(kept)} of {len(rows)} packs")
