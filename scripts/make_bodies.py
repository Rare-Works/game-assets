"""Rebuilds bodies-index.json: which characters have the skeleton of a person or of an animal on four legs, and whose face can move, read from
their files. A search then knows it without opening them. What has no skeleton is not in it, nor what could not be read: a search looks for itself.
Run: uv run python -m scripts.make_bodies   (run it again for what was skipped, and delete the file to read everything anew; then run the tests)."""
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

from game_assets import glb, motion, net, sources

OUT = Path(sources.__file__).parent / "bodies-index.json"
# The sources with many characters (checked December 2026). Their results hold everything they have for an empty search.
SOURCES = ("kaykit", "quaternius")
RIGGED = ("autosprite", "gobkit", "grab3d", "kenney3d", "mesh2motion", "quaternius3d", "superrare")  # these say themselves which ones are rigged
# Not read here: avatars. Its files are all .vrm, which must have the bones of a person (sources.known_body says so), and its host refuses a long list of requests.


def look(asset):
    data = next(d for name, d in sources.peek(sources.SOURCES[asset.source], asset, "glb", "1k").items() if name.endswith(".glb"))
    return motion.body(data), glb.moving_face(data)


def read(asset):
    for wait in (5, 30, 90, None):
        try:
            return asset.id, look(asset)
        except net.Later as e:  # asked too often: it says how long to wait
            print(f"waiting {e.wait} s for {asset.source}", flush=True)
            time.sleep(e.wait + 1)
        except Exception as e:  # a broken or odd file is left out, not the whole index
            if wait is None or not isinstance(e, OSError):
                print(f"skipped {asset.id}: {e!r}"[:200], flush=True)
                return asset.id, None
            time.sleep(wait)
    return asset.id, None


def main():
    found = [a for name in SOURCES + RIGGED for a in sources.SOURCES[name].search("", "model")
             if "glb" in a.formats and (name in SOURCES or re.search(r"\b(rigged|animated|clips)\b", a.detail))]
    print(len(found), "to read:", Counter(a.source for a in found), flush=True)
    kept = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}  # what an earlier run read: a site may not give everything in one go
    found = [a for a in found if a.id not in kept]
    index = dict(kept)
    for source, some in groupby(found, key=lambda a: a.source):
        with ThreadPoolExecutor(6) as pool:
            index |= {i: body for i, body in pool.map(read, some) if body and (body[0] in ("person", "animal") or body[1])}
        save(index)
    print(len(index), Counter((i.split(":")[0].split("/")[0], *body) for i, body in index.items()))


def save(index):
    OUT.write_text("{\n" + ",\n".join(f"{json.dumps(i, ensure_ascii=False)}: {json.dumps(body)}" for i, body in sorted(index.items())) + "\n}\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
