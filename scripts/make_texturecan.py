"""Rebuilds texturecan-index.json: the name, tags and picture of every texture on texturecan.com, two pages at a time. The download is looked up when one is placed.
Run: uv run python -m scripts.make_texturecan   (then run the tests)."""
import html
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from game_assets import net
from scripts.make_packs import write_lines

SITE = "https://www.texturecan.com"


def page(path):
    with urllib.request.urlopen(urllib.request.Request(SITE + path, headers={"User-Agent": net.USER_AGENT}), timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def one(number):
    text = page(f"/details/{number}/")
    title = html.unescape(re.search(r"<title>([^<|]*)", text)[1]).strip()
    slug = re.search(r'href="/downloads/([a-z0-9_]+)/\1_1k_\w+\.zip"', text)
    tags = " ".join(dict.fromkeys(html.unescape(t).replace("-", " ").lower() for t in re.findall(r'href="/tag/([^"/]+)/"', text)))
    return number, [title, slug[1], tags] if slug else None


def main():
    groups = sorted(set(re.findall(r'href="(/category/[A-Za-z]+/)"', page("/"))))
    with ThreadPoolExecutor(2) as pool:
        numbers = sorted({n for text in pool.map(page, groups) for n in re.findall(r'href="/details/(\d+)/"', text)}, key=int)
        found = dict(pool.map(one, numbers))
    write_lines("texturecan-index.json", {n: t for n, t in found.items() if t})
    print(len(numbers), "pages,", len([t for t in found.values() if t]), "textures; without a 1k zip:", [n for n, t in found.items() if not t])


if __name__ == "__main__":
    main()
