"""Rebuilds texturecan-index.json: the name, tags, description and picture of every texture on texturecan.com, three pages at a time. The download is looked up when one is placed.
Run: uv run python -m scripts.make_texturecan   (then run the tests)."""
import html
import re
from concurrent.futures import ThreadPoolExecutor

from game_assets import net, sources
from scripts.make_packs import write_lines

SITE = "https://www.texturecan.com"


def page(path):
    return net.get(SITE + path, 86400).decode("utf-8", "replace")


def one(number):
    text = page(f"/details/{number}/")
    title = html.unescape(re.search(r"<title>([^<|]*)", text)[1]).strip()
    slug = re.search(r'href="/downloads/([a-z0-9_]+)/\1_1k_\w+\.zip"', text)
    tags = " ".join(dict.fromkeys(html.unescape(t).replace("-", " ").lower() for t in re.findall(r'href="/tag/([^"/]+)/"', text)))
    about = html.unescape((re.search(r'<meta name="description" content="([^"]*)"', text) or ["", ""])[1])
    return number, [title, slug[1], tags, sources.shortened(re.sub(r"\.(?=[A-Z])", ". ", about), 200)] if slug else None


def main():
    newest = max(int(n) for n in re.findall(r'href="/details/(\d+)/"', page("/category/New/")))  # they are numbered from 1 up
    with ThreadPoolExecutor(3) as pool:
        found = dict(pool.map(one, map(str, range(1, newest + 1))))
    write_lines("texturecan-index.json", {n: t for n, t in found.items() if t})
    print(newest, "pages,", len([t for t in found.values() if t]), "textures; without a 1k zip:", [n for n, t in found.items() if not t])


if __name__ == "__main__":
    main()
