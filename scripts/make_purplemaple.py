"""Rebuilds purplemaple-index.json, the music of Purple Maple on Hugging Face, pinned to its newest commit. Every file is downloaded and its length and loop points are read from the file.
Run: uv run python -m scripts.make_purplemaple   (then run the tests)"""
import hashlib
import json
import re
import sys
import urllib.parse
from pathlib import Path

from game_assets import licenses, net, sources

DATASET = "AI-Purple-maple/purplemaple-anime-game-bgm"
# What a game would search for, by the pack's own name.
WORDS = {"jrpg-battle": "jrpg rpg battle fight combat", "anime-boss": "boss battle fight epic intense", "mecha-action": "mecha robot scifi action", "cyberpunk-city": "cyberpunk city neon scifi synth",
         "wagakki-fantasy": "japanese traditional samurai fantasy festival", "fantasy-town": "town village tavern shop fantasy calm", "vn-daily": "visual novel daily life school cafe cheerful calm",
         "vn-emotional": "visual novel emotional sad piano romance", "anime-chiptune": "chiptune 8-bit retro arcade", "mystery-system": "mystery puzzle investigation dungeon menu dark"}


def ogg(data):
    """-> (samples in all, where the loop starts, how long it is) of an Ogg Vorbis file."""
    last = data.rfind(b"OggS")
    tags = {k.upper(): int(v) for k, v in re.findall(rb"(LOOPSTART|LOOPLENGTH)=(\d+)", data[:65536], re.I)}
    return int.from_bytes(data[last + 6:last + 14], "little"), tags.get(b"LOOPSTART"), tags.get(b"LOOPLENGTH")


def main():
    commit = json.loads(net.get(f"https://huggingface.co/api/datasets/{DATASET}", 0))["sha"]
    base = f"https://huggingface.co/datasets/{DATASET}/resolve/{commit}/"
    tracks = {}
    for line in net.get(base + "metadata.jsonl").decode("utf-8").splitlines():
        d = json.loads(line)
        got = licenses.classify(d["license"])
        if not (got["license"] or got["credit"]):
            sys.exit(f"{d['track_id']}: {got['reason']}")
        files = []
        for path in (d["file_name"], d["loop_only_file"]):
            data = net.get(base + urllib.parse.quote(path), keep=False)
            samples, start, length = ogg(data)
            files.append([path, hashlib.sha256(data).hexdigest(), samples])
            if path == d["file_name"]:
                loop = start, length
        if loop != (d["loop_start_sample"], d["loop_length_sample"]) or sum(loop) > files[0][2] or abs(files[1][2] - loop[1]) > 48:
            print(f"loop points differ: {d['track_id']}: file {loop}, list {d['loop_start_sample'], d['loop_length_sample']}, lengths {files[0][2], files[1][2]}")
        title = " ".join(w.capitalize() for w in d["track_id"].split("-")[2:])
        tracks[d["track_id"]] = [title, f"{d['pack_id'].replace('-', ' ')} {WORDS[d['pack_id']]}", got["credit"] or "", d["bpm"], d["musical_key"], *loop, *files]
    out = Path(sources.__file__).parent / "purplemaple-index.json"
    out.write_text(json.dumps({"dataset": f"{DATASET}@{commit}", "tracks": tracks}, ensure_ascii=False, separators=(",", ":")).replace('],"pm-', '],\n"pm-') + "\n", encoding="utf-8", newline="\n")
    print(len(tracks), "tracks")


if __name__ == "__main__":
    main()
