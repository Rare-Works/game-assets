"""What the scripts that read datasets on Hugging Face share."""
import json
import re
import urllib.request

from game_assets import net

API, FILES = "https://huggingface.co/api/datasets", "https://huggingface.co/datasets"


def get(url):
    """-> (the bytes, its Link header)"""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": net.USER_AGENT}), timeout=120) as r:
        return r.read(), r.headers.get("Link") or ""


def newest(dataset):
    """Its newest commit"""
    return json.loads(get(f"{API}/{dataset}")[0])["sha"]


def file(dataset, commit, path):
    return get(f"{FILES}/{dataset}/resolve/{commit}/{path}")[0]


def lines(dataset, commit, path):
    """What a .jsonl file holds"""
    return [json.loads(line) for line in file(dataset, commit, path).decode("utf-8").splitlines() if line.strip()]


def listing(dataset, commit, folder):
    """Every file under folder, page by page. "lfs" has the sha256 of a big one; "oid" is git's own sha1 for the small ones."""
    url = f"{API}/{dataset}/tree/{commit}/{folder}?recursive=true&limit=1000"
    while url:
        body, link = get(url)
        yield from (f for f in json.loads(body) if f["type"] == "file")
        url = next(iter(re.findall(r'<([^>]+)>;\s*rel="next"', link)), "")
