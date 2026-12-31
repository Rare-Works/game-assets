"""Rebuilds freepd-index.json, the music of freepd.com (closed in December 2025) from a copy on Hugging Face, pinned to its newest commit.
Only songs that are in the site's own list, which gives each one's license. Run: uv run python -m scripts.make_freepd   (then run the tests)"""
import collections
import csv
import io
import json
import sys
from pathlib import Path

from game_assets import licenses, sources
from scripts import hub

DATASET = "Youmiel/FreePD-Data"
# The site marked their songs CC0 too, but on their own sites they ask for credit or sell licenses for games (read 2026-12-31): the stricter word counts.
NOT_FREE = {"Alexander Nakarada", "Rafael Krux"}


def words(d):
    """What the site's list says a song is like, without the guesses it was unsure of."""
    said = [d["Category"]] + [d[f"{k} {n}"] for k, many in (("Genre", 4), ("Mood", 2)) for n in range(1, many + 1) if float(d[f"{k} {n} Confidence"] or 0) >= 40]
    return " ".join(dict.fromkeys(w for s in said for w in s.lower().replace("miscellaneaous", "").replace("/", " ").split() if w not in ("page", "2", "neutral")))


def main():
    commit = hub.newest(DATASET)
    files = {f["path"].rsplit("/", 1)[1]: f for f in hub.listing(DATASET, commit, "music")}
    songs = {}
    for d in csv.DictReader(io.StringIO(hub.file(DATASET, commit, "pieces.csv").decode("utf-8"))):
        if not (f := files.get(d["Filename"])) or d["Artist"] in NOT_FREE:
            continue
        if not licenses.classify(json.loads(d["Schema"].replace("NaN", "null"))["license"])["license"]:
            sys.exit(f"{d['Filename']}: not CC0")
        songs[d["Filename"].removesuffix(".mp3")] = [d["Artist"], words(d), int(float(d["Length (Seconds)"] or 0)), " ".join(d["Comments"].split()), f["path"], f["lfs"]["oid"]]
    rows = ",\n".join(f"{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(songs.items()))
    out = Path(sources.__file__).parent / "freepd-index.json"
    out.write_text(f'{{"dataset":"{DATASET}@{commit}","songs":{{{rows}}}}}\n', encoding="utf-8", newline="\n")
    print(len(songs), collections.Counter(s[0] for s in songs.values()))


if __name__ == "__main__":
    main()
