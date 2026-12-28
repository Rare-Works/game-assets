"""Rebuilds animations-index.json: for every model whose name, folder or pack says animation and that comes as glTF, the clips in it
(name and seconds), whether it has a body, and the bones its skeleton uses. Searches use the clip names; placing uses the bones
to say which of the game's characters the clips fit. FBX files can't be read here, so they stay a guess from their name.
Run: uv run python -m scripts.make_animations   (then run the tests)."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import AssetError, glb, sources

OUT = Path(sources.__file__).parent / "animations-index.json"
# The sources that hold animation files; the others are single models (Poly Pizza, Mint) or have none (checked December 2026).
SOURCES = ("opengameart", "opengameart_by", "superpowers", "github", "mesh2motion")


def candidates():
    for name in SOURCES:
        source = sources.SOURCES[name]
        for found in source.search("", "model"):
            if not sources.ANIMATION_WORDS.search(sources.words_of(found)):
                continue
            try:  # an OpenGameArt result is a pack: the files are inside
                inside = sources.in_pack(found.id) if name.startswith("opengameart") and found.id.count(":") == 1 else [found]
            except AssetError as e:
                print(f"skipped {found.id}: {e}")
                continue
            for a in inside:
                if a.kind == "model" and "glb" in a.formats and sources.ANIMATION_WORDS.search(sources.words_of(a)):
                    yield a


def read(asset):
    source = sources.SOURCES[asset.source]
    try:
        return asset.id, glb.motion(source.fetch(asset, "glb", "1k")["model.glb"])
    except Exception as e:  # a broken or odd file is left out, not the whole index
        print(f"skipped {asset.id}: {e}")
        return asset.id, None


def main():
    found = {a.id: a for a in candidates()}
    with ThreadPoolExecutor(6) as pool:
        index = {i: m for i, m in pool.map(read, found.values()) if m is not None}
    OUT.write_text(json.dumps(dict(sorted(index.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    clips = sum(len(m["clips"]) for m in index.values() if sources.is_animation(m))
    print(f"{len(index)} files read, {sum(map(sources.is_animation, index.values()))} animations, {clips} clips")


if __name__ == "__main__":
    main()
