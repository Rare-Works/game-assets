"""Builds game_assets/related-words.json: for everyday words, the words our assets are really named with that mean about the same.
It needs a folder with model.safetensors and tokenizer.json of huggingface.co/minishlab/potion-base-8M (MIT). Users never need the model.

    uv run --with numpy --with safetensors python -m scripts.make_related <folder>
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file

from game_assets import sources

HERE = Path(__file__).parent.parent / "game_assets"
KEEP, CLOSE, SEEN = 6, 0.5, 8  # words per word; how near they must be; how often assets must use one
FUNCTION = set("""the and for with that this from are was were been have has had not but you your our his her its their they them she him who whom which what when where why how all any
both each few more most other some such only own same than too very can will just should now also into onto over under again further then once here there about against between through
during before after above below out off down could would may might must shall does did doing being because until while these those one two three four five six seven eight nine ten""".split())


# What a thing is also called, by hand: the vectors don't know it.
ALSO = {"frisbee": "flying-disc throwing-disc"}


def names():
    """Every word in the indexes that come with the tool, and how often."""
    count = Counter()
    for path in HERE.glob("*-index.json"):
        for text in re.findall(r'"((?:[^"\\]|\\.)*)"', path.read_text(encoding="utf-8")):
            if "://" not in text:
                count.update(set(sources.tokens(text)))
    return count


def main(folder):
    vectors = next(iter(load_file(Path(folder) / "model.safetensors").values()))
    vocab = json.loads((Path(folder) / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    words = {w: i for w, i in vocab.items() if re.fullmatch(r"[a-z]{3,}", w) and w not in FUNCTION and w not in sources._STOP}
    norm = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.where(norm == 0, 1, norm)
    count = names()
    targets = [w for w in words if count[w] >= SEEN and sources.tokens(w) == [w]]
    table = vectors[[words[w] for w in targets]]
    out = {}
    for w, i in sorted(words.items()):
        if sources.tokens(w) != [w]:
            continue  # a plural: the search looks up the single form
        near = table @ vectors[i]
        best = [targets[j] for j in np.argsort(-near)[:KEEP + 1] if near[j] >= CLOSE and targets[j] != w][:KEEP]
        if best:
            out[w] = " ".join(best)
    out = dict(sorted((out | ALSO).items()))
    (HERE / "related-words.json").write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(words)} words, {len(targets)} used by assets, {len(out)} with related ones")


if __name__ == "__main__":
    main(sys.argv[1])
