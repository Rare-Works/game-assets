"""Rebuilds iconify-index.json: the names of every icon in Iconify's sets under CC0 or CC-BY, pinned to the newest commit of its GitHub repo.
game-icons is left out (the gameicons source has it, with each artist's name), and so are the sets Iconify itself hides.
Run: uv run python -m scripts.make_icons   (then run the tests). Needs the GitHub CLI, signed in."""
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from game_assets import licenses, sources
from scripts.make_packs import OUT, github, write_lines

REPO = "iconify/icon-sets"
LEFT_OUT = {"game-icons"}


def main():
    commit = github(f"repos/{REPO}/commits/HEAD")["sha"]

    def read(path):
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}", timeout=60) as r:
            return json.load(r)

    folder = next(f["sha"] for f in github(f"repos/{REPO}/git/trees/{commit}")["tree"] if f["path"] == "json")
    sums = {f["path"].removesuffix(".json"): f["sha"] for f in github(f"repos/{REPO}/git/trees/{folder}")["tree"]}

    def one(item):
        key, about = item
        told = about["license"]
        got = licenses.classify(f"{told.get('spdx') or told['title']} {told.get('url') or ''}")
        if key in LEFT_OUT or about.get("hidden") or not (got["license"] or got["credit"]):
            return None
        icons = read(f"json/{key}.json")["icons"]
        logos = about.get("category") == "Logos" or "brand" in key or "logo" in key
        words = " ".join([about.get("category") or "", *about.get("tags", []), "colored" if about.get("palette") else "one color"])
        return key, [about["name"], about["author"]["name"], about["author"].get("url") or f"https://github.com/{REPO}", got["credit"] or "", words,
                     sources.BRANDS if logos else "", sums[key], " ".join(sorted(k for k, i in icons.items() if not i.get("hidden")))]

    with ThreadPoolExecutor(8) as pool:
        sets = dict(filter(None, pool.map(one, read("collections.json").items())))
    write_lines("iconify-index.json", {"commit": commit, "sets": sets})
    print(f"{len(sets)} sets, {sum(len(s[7].split()) for s in sets.values()):,} icons in {OUT / 'iconify-index.json'}")


if __name__ == "__main__":
    main()
