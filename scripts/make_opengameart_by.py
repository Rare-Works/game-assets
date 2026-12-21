"""Rebuilds opengameart-by-index.json: OpenGameArt's CC-BY and OGA-BY entries as the nyuuzyou datasets on Hugging Face keep them,
and where each of their files sits inside the datasets' zips. Pinned to each dataset's newest commit.
Run: uv run python -m scripts.make_opengameart_by   (then run the tests). Reads the zips' file lists only, a few MB, and about 110 pages of entries."""
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from game_assets import net, sources

OUT = Path(sources.__file__).parent / "opengameart-by-index.json"
DATASETS = ("OpenGameArt-CC-BY-3.0", "OpenGameArt-CC-BY-4.0", "OpenGameArt-OGA-BY-3.0")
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


def members(dataset, sha):
    """{file name: [archive, offset, packed size, size, method, crc]} for every zip of the dataset."""
    out, archives = {}, []
    for f in get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}/tree/{sha}"):
        if f["path"].endswith(".zip"):
            archives.append(f["path"])
            url = f"https://huggingface.co/datasets/nyuuzyou/{dataset}/resolve/{sha}/{urllib.parse.quote(f['path'])}"
            with zipfile.ZipFile(Remote(url, f["size"])) as z:
                for i in z.infolist():
                    if not i.is_dir():
                        out[i.filename] = [f["path"], i.header_offset, i.compress_size, i.file_size, i.compress_type, i.CRC]
    return out


def rows(dataset):
    url = f"https://datasets-server.huggingface.co/splits?dataset=nyuuzyou/{dataset}"
    for split in [s["split"] for s in get_json(url)["splits"] if s["split"] not in SKIP]:
        offset = 0
        while True:
            page = get_json(f"https://datasets-server.huggingface.co/rows?dataset=nyuuzyou/{dataset}&config=default&split={split}&offset={offset}&length=100")
            yield from (r["row"] | {"split": split} for r in page["rows"])
            offset += 100
            if offset >= page["num_rows_total"]:
                break


def main():
    datasets, entries, missing = [], {}, 0
    for dataset in DATASETS:
        sha = get_json(f"https://huggingface.co/api/datasets/nyuuzyou/{dataset}")["sha"]
        inside = members(dataset, sha)
        datasets.append(f"{dataset}@{sha}")
        for row in rows(dataset):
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
    OUT.write_text(json.dumps({"datasets": datasets, "entries": entries}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(entries)} entries, {sum(len(e[-1]) for e in entries.values())} files; {missing} files not in the zips")


if __name__ == "__main__":
    main()
