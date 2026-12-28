"""Rebuilds scenario-index.json: the models of Scenario's 3D collection on Hugging Face that come with words saying what they are, pinned to its newest commit.
Run: uv run --with pyarrow python -m scripts.make_scenario   (then run the tests)."""
import io
import re

import pyarrow.parquet

from game_assets import licenses
from scripts import hub
from scripts.make_packs import write_lines

DATASET = "scenario-labs/3d-collection"
# Words that tell the generator how to change or build a picture it was given; they don't say what the model is.
ORDER = re.compile(r"(?i)^(show|make|create|generate|build|convert|turn|add|remove|change|keep|use|optimi[sz]e|rebuild|reconstruct|split|separate|rover shows|the (image|picture))\b")


def title_of(prompt):
    """The first few words, cut where a phrase ends: "A digital camera", "yellow and beige toy biplane"."""
    first = re.split(r"[.,:;\n]| with | in the style | wearing | holding ", prompt.strip(), maxsplit=1)[0]
    first = " ".join(re.sub(r"(?i)^(an?|the)\s+", "", first).split()[:9])
    return first[:1].upper() + first[1:]


def main():
    commit = hub.newest(DATASET)
    table = pyarrow.parquet.read_table(io.BytesIO(hub.file(DATASET, commit, "data/train-00000-of-00001.parquet")),
                                       columns=["id", "prompt", "inputs", "outputs", "license", "preview_file"])
    models, seen = {}, set()
    for row in table.to_pylist():
        prompt = " ".join((row["prompt"] or row["inputs"]["prompt"] or "").split())
        glb = next((o for o in row["outputs"] if o["format"] == "glb"), None)
        if not prompt or not glb or ORDER.match(prompt) or not licenses.classify(row["license"].replace("-4.0", " 4.0"))["credit"] or glb["sha256"] in seen:
            continue
        seen.add(glb["sha256"])
        key = re.sub(r"[^A-Za-z0-9]+", "-", row["id"].removeprefix("scenario:")).strip("-")
        assert key and key not in models, row["id"]
        models[key] = [title_of(prompt), prompt[:300], glb["path"], glb["sha256"], row["preview_file"]["path"]]
    write_lines("scenario-index.json", {"dataset": f"{DATASET}@{commit}", "models": models})
    print(len(models), "of", table.num_rows)


if __name__ == "__main__":
    main()
