"""Rebuilds bodies-index.json: which characters have the skeleton of a person or of an animal on four legs, and whose face can move, read from
their files. A search then knows it without opening them. What has no skeleton is not in it, nor what could not be read: a search looks for itself.
Run: uv run python -m scripts.make_bodies   (takes about ten minutes; then run the tests)."""
import json
import re
import struct
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import glb, motion, net, sources

OUT = Path(sources.__file__).parent / "bodies-index.json"
# The sources with many characters (checked December 2026). Their results hold everything they have for an empty search.
SOURCES = ("kaykit", "quaternius")
RIGGED = ("autosprite", "avatars", "gobkit", "grab3d", "kenney3d", "mesh2motion", "quaternius3d")  # these say themselves which ones are rigged


def start_of(url):
    """The first part of a .glb, which says what is in it, without the points and pictures behind it."""
    def ask(end):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT, "Range": f"bytes=0-{end - 1}"}), timeout=60) as r:
            return r.read(end)
    return ask(20 + struct.unpack_from("<I", ask(20), 12)[0])


def look(asset):
    if asset.source == "avatars":
        data = start_of(asset.ref["url"])
        # A .vrm must name the bones of a person, so there is no need to measure it.
        return "person" if {"VRM", "VRMC_vrm"} & set(glb.document(data).get("extensions", {})) else None, glb.moving_face(data)
    data = next(d for name, d in sources.peek(sources.SOURCES[asset.source], asset, "glb", "1k").items() if name.endswith(".glb"))
    return motion.body(data), glb.moving_face(data)


def read(asset):
    for wait in (2, 10, None):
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
    with ThreadPoolExecutor(8) as pool:
        index = {i: body for i, body in pool.map(read, found) if body and (body[0] in ("person", "animal") or body[1])}
    OUT.write_text("{\n" + ",\n".join(f"{json.dumps(i, ensure_ascii=False)}: {json.dumps(body)}" for i, body in sorted(index.items())) + "\n}\n", encoding="utf-8", newline="\n")
    print(len(index), Counter((i.split(":")[0].split("/")[0], *body) for i, body in index.items()))


if __name__ == "__main__":
    main()
