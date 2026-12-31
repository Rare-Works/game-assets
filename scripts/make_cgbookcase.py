"""Rebuilds cgbookcase-index.json from the list in our own super-rare-asset-pack, where the textures of cgbookcase.com are, checked and cleaned.
Run: uv run python -m scripts.make_cgbookcase   (then run the tests)."""
import json
import re
import sys
from pathlib import Path

from game_assets import licenses, net, sources
from scripts.make_packs import SUPERRARE, head


def rows(listed):
    if licenses.classify(listed["said"])["license"] != "CC0-1.0":
        sys.exit(f"license: {listed['said']}")
    # Its own number and the name in one word ("Bark01") say nothing the title doesn't.
    return {k: [d["title"], " ".join(dict.fromkeys(t.lower() for t in d["tags"] if not re.search(r"\d", t))), d["use"], " ".join(d["maps"]), d["1k"]["sha256"], d["2k"]["sha256"]] for k, d in listed["textures"].items()}


def main():
    commit = head(SUPERRARE)
    found = rows(json.loads(net.get(f"https://raw.githubusercontent.com/{SUPERRARE}/{commit}/textures/textures.json")))
    lines = ",\n".join(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(found.items()))
    (Path(sources.__file__).parent / "cgbookcase-index.json").write_text(f'{{"repo":"{SUPERRARE}@{commit}","textures":{{\n{lines}\n}}}}\n', encoding="utf-8", newline="\n")
    print(len(found), "textures")


if __name__ == "__main__":
    main()
