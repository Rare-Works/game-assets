"""Rebuilds opengameart-by-index.json: OpenGameArt's CC-BY and OGA-BY entries as the nyuuzyou datasets on Hugging Face keep them,
and where each of their files sits inside the datasets' zips. Pinned to each dataset's newest commit.
Also opengameart-words.json: what the uploaders wrote about these and the CC0 entries of the mirror, and the tags of the CC0 ones.
Run: uv run python -m scripts.make_opengameart_by   (then run the tests).
Reads the zips' file lists and the entry lists, both at the same commit, a few MB in all."""
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

import zstandard

from game_assets import net, sources
from scripts.make_fsd50k import LIMITS, about_the_sound, sentences
from scripts.make_packs import write_lines

OUT = Path(sources.__file__).parent / "opengameart-by-index.json"
WORDS = OUT.with_name("opengameart-words.json")
DATASETS = ("OpenGameArt-CC-BY-3.0", "OpenGameArt-CC-BY-4.0", "OpenGameArt-OGA-BY-3.0")
# Sentences that say nothing about the art: thanks, links, names, terms, and what it was made with.
ASIDE = re.compile(r"""https?:|www\.|\.(com|org|net|de|io|jp)\b|\S@\S|(?<!\S)@[a-z]{3}|\b(thanks?|thankyou|thx|hope|enjoy|donat\w*|paypal|patreon|support me|feel free|free to|use (it|this|them)|credits?|attribut\w*|licen[cs]\w*|cc-?0|cc-?by|gpl|public domain
    |commercial\w*|copyright|royalt\w+|download\w*|upload\w*|comments?|messages?|e-?mail|contact|let me know|please|youtube|soundcloud|facebook|twitter|instagram|bandcamp|website|my name|follow|subscribe|visit|by the way|cheers|welcome|request\w*|feedback|criticism
    |gimp|inkscape|photoshop|blender|krita|aseprite|audacity|fl studio|sfxr|bfxr|edit|update[ds]?|changelog|version|opengameart|oga|discord|kickstarter|steam|click?|clic|buy|bought|purchase\w*|paid|full (pack\w*|version|set)|free game assets?|coming soon|itch|patrons?|gumroad|assets? store)\b""", re.I | re.X)
SKIP = {"document"}  # rules and design documents, not art


def get_json(url):
    """Hugging Face limits how fast its free API answers: wait when it says so."""
    time.sleep(0.5)
    for wait in (5, 15, 30, 60, 120, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if not wait or e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(max(wait, int(e.headers.get("Retry-After") or 0)))
        except OSError:
            if not wait:
                raise
            time.sleep(wait)


class Remote(io.RawIOBase):
    """A zip on Hugging Face, read in parts: zipfile reads only its file list."""
    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (offset, self.pos + offset, self.size + offset)[whence]
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n < 0 else min(n, self.size - self.pos)
        data = net.get_range(self.url, self.pos, n) if n > 0 else b""
        self.pos += len(data)
        return data


def url_of(dataset, sha, path):
    return f"https://huggingface.co/datasets/nyuuzyou/{dataset}/resolve/{sha}/{urllib.parse.quote(path)}"


def members(dataset, sha, tree):
    """{file name: [archive, offset, packed size, size, method, crc]} for every zip of the dataset."""
    out = {}
    for f in tree:
        if f["path"].endswith(".zip"):
            url = url_of(dataset, sha, f["path"])
            with zipfile.ZipFile(Remote(url, f["size"])) as z:
                for i in z.infolist():
                    if not i.is_dir():
                        out[i.filename] = [f["path"], i.header_offset, i.compress_size, i.file_size, i.compress_type, i.CRC]
    return out


def rows(dataset, sha, tree):
    """The entries, from the dataset's own entry lists at the same commit as its zips."""
    for f in tree:
        split = f["path"].removesuffix(".jsonl.zst").lower()
        if f["path"].endswith(".jsonl.zst") and split not in SKIP:
            with urllib.request.urlopen(urllib.request.Request(url_of(dataset, sha, f["path"]), headers={"User-Agent": net.USER_AGENT}), timeout=60) as r:
                text = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(io.BytesIO(r.read())), encoding="utf-8")
                yield from (json.loads(line) | {"split": split} for line in text if line.strip())


def main():
    """-> what words_of() takes, of the entries it wrote down"""
    datasets, entries, texts, missing = [], {}, {}, 0
    for dataset in DATASETS:
        sha = get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}")["sha"]
        tree = get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}/tree/{sha}")
        inside = members(dataset, sha, tree)
        datasets.append(f"{dataset}@{sha}")
        for row in rows(dataset, sha, tree):
            if len(row["licenses"]) != 1 or not row["url"].startswith("https://opengameart.org/content/"):
                continue
            files = []
            for f in row["files"]:
                name = urllib.parse.unquote(urllib.parse.urlsplit(f["url"]).path.rsplit("/", 1)[-1])
                if name in inside:
                    files.append([name, *inside[name]])
                else:
                    missing += 1
            if files:
                entry = row["url"].removeprefix("https://opengameart.org/content/")
                entries[entry] = [len(datasets) - 1, row["licenses"][0], row["title"].strip(), (row["author"] or "").strip(), row["split"],
                                  " ".join(row["tags"][:12]), files]
                texts[entry] = "", f"{row['title']} {' '.join(row['tags'][:12])}", sentences(row.get("description") or "")
    OUT.write_text(json.dumps({"datasets": datasets, "entries": entries}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(entries)} entries, {sum(len(e[-1]) for e in entries.values())} files; {missing} files not in the zips")
    return texts


def words_of(texts):
    """texts: {entry: (tags the index doesn't have yet, what the index has, its sentences)} of the CC-BY and OGA-BY ones"""
    dataset, held = "OpenGameArt-CC0", sources.SOURCES["opengameart"]._entries()
    sha = get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}")["sha"]
    for row in rows(dataset, sha, get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}/tree/{sha}")):
        entry = row["url"].removeprefix("https://opengameart.org/content/")
        if entry in held:
            tags = " ".join(row["tags"][:12])
            texts[entry] = tags, f"{row['title']} {tags}", sentences(row["description"] or "")
    often = Counter(s.lower() for _, _, said in texts.values() for s in set(said))
    out, shown = {}, {*held, *sources.SOURCES["opengameart_by"]._entries()}
    for entry, (tags, known, said) in sorted(texts.items()):
        if entry not in shown:  # it holds nothing to place
            continue
        if limits := LIMITS.search(" ".join(said)):
            print(f"READ {entry}: {limits[0]}")
        about = about_the_sound(said, known, often, [ASIDE])
        if tags or about:
            out[entry] = [tags, about]
    write_lines(WORDS.name, out)
    print(f"{len(out)} entries with words, {sum(bool(t) for t, _ in out.values())} with tags, {sum(bool(a) for _, a in out.values())} with sentences, {WORDS.stat().st_size // 1024} KB")


if __name__ == "__main__":
    words_of(main())
