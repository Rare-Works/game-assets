"""Rebuilds mesh2motion-index.json: the models and clips of the Mesh2Motion app that are CC0, each with the start of its sha256, pinned to a commit.
Left out: the models whose files or folder there ask for credit or for the same license again (Sophia, Sintel, Jay, Bunny and the cat Carrot), and rest poses.
Run: uv run python -m scripts.make_mesh2motion [commit]   (then scripts.make_animations and the tests)"""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import glb, net, sources

OUT = Path(sources.__file__).parent / "mesh2motion-index.json"
REPO = "Mesh2Motion/mesh2motion-app"
# {key: (title, rig, file, words it is found by, how tall its hips are beside those of the rig's own model, who made it)}
ELBO = "elbolilloduro (Mesh2Motion)"
MODELS = {
    "fox": ("Fox", "fox", "fox/model", "animal forest", 1, ""), "dog": ("Dog", "fox", "fox/variations/dog", "animal pet puppy shiba", 1, ""), "panda": ("Panda", "fox", "fox/variations/panda", "animal bear", 1, ""),
    "horse": ("Horse", "horse", "horse/model", "animal farm mount", 1, ""), "bird": ("Bird", "bird", "bird/model", "animal", 1, ""), "seagull": ("Seagull", "bird", "bird/variations/seagull", "animal bird sea", 1, ""),
    "eagle": ("Bald Eagle", "bird", "bird/variations/eagle", "animal bird", 1, ""), "dragon": ("Dragon", "dragon", "dragon/model", "monster fantasy wings fly", 1, ""),
    "lizard": ("Lizard Monster", "kaiju", "kaiju/model", "kaiju monster reptile giant", 1, ""), "t-rex": ("T-Rex", "kaiju", "kaiju/variations/trex", "dinosaur tyrannosaurus animal", 1, ""),
    "spider": ("Spider", "spider", "spider/model", "animal insect monster", 1, ""), "snake": ("Snake", "snake", "snake/model", "animal reptile", 1, ""),
    "shark": ("Shark", "shark", "shark/variations/shark", "animal fish sea", 1, ""), "whale": ("Whale", "shark", "shark/variations/whale", "animal sea", 1, ""),
    "man": ("Man Mannequin", "human", "human/model", "character person human male base", 1, "Quaternius (Mesh2Motion)"),
    "woman": ("Woman Mannequin", "human", "human/variations/mannequin-female", "character person human female base", 1, "Quaternius (Mesh2Motion)"),
} | {key: (title, "human", f"human/variations/{file}", f"character person human psx ps1 retro {words}", size, ELBO) for key, title, file, words, size in (
    ("woman-8", "Woman 8", "psx-female-08", "female", 1), ("woman-9", "Woman 9", "psx-female-09", "female", 1.02), ("woman-31", "Woman 31", "psx-31-female", "female", 0.92),
    ("man-5", "Man 5", "psx-05", "male", 1), ("man-6", "Man 6", "psx-06", "male", 1), ("man-10", "Man 10", "psx-10", "male", 1), ("man-15", "Man 15", "psx-15", "male", 1), ("man-32", "Man 32", "psx-32", "male", 0.96),
    ("doctor", "Doctor", "psx-26-doctor", "male hospital", 1), ("swat", "SWAT Officer", "psx-21-police", "male police soldier", 1), ("policeman", "Policeman", "psx-18-police", "male police officer", 1),
    ("policewoman", "Policewoman", "psx-17-female-police", "female police officer", 1), ("hazmat-woman", "Woman in a Hazmat Suit", "psx-28-female-hm", "female scientist", 1), ("hazmat-man", "Man in a Hazmat Suit", "psx-28-hm", "male scientist", 1.05),
    ("killer-4", "Killer 4", "psx-killer-04", "horror enemy", 1.02), ("killer-5", "Killer 5", "psx-killer-05", "horror enemy", 1.05), ("killer-6", "Killer 6", "psx-killer-06", "horror enemy", 1.05), ("killer-7", "Killer 7", "psx-killer-07", "horror enemy", 1),
    ("monster-1", "Monster 1", "psx-monster", "horror enemy creature", 1.37), ("monster-3", "Monster 3", "psx-monster-03", "horror enemy creature", 1.05), ("monster-4", "Monster 4", "psx-monster-04", "horror enemy creature", 1.55),
    ("monster-5", "Monster 5", "psx-monster-05", "horror enemy creature", 1.12))}


def main():
    commit = sys.argv[1] if len(sys.argv) > 1 else json.loads(net.get(f"https://api.github.com/repos/{REPO}/commits/HEAD"))["sha"]
    base = f"https://raw.githubusercontent.com/{REPO}/{commit}/static/assets/"
    rigs = json.loads(net.get(f"{base}manifest.json"))["rigs"]

    def start(path):
        return hashlib.sha256(net.get(f"{base}{path}.glb")).hexdigest()[:12]
    clips = [(rig, a) for rig, has in rigs.items() for a in has["animations"] if Path(a["file"]).stem != "rest-pose"]
    with ThreadPoolExecutor(6) as pool:
        sums = list(pool.map(lambda c: start(c[1]["file"].removesuffix(".glb")), clips))
        skeletons = dict(zip(rigs, pool.map(lambda rig: start(f"{rig}/skeleton"), rigs), strict=True))
        models = {key: [title, rig, file, words, size, by, sum(glb.triangles(net.get(f"{base}{file}.glb"))), start(file)]
                  for key, (title, rig, file, words, size, by) in MODELS.items()}
    index = {"repo": f"{REPO}@{commit}", "models": models, "rigs": {rig: [skeletons[rig], []] for rig in rigs}}
    for (rig, a), code in zip(clips, sums, strict=True):
        index["rigs"][rig][1].append([a["name"].replace(" ", "_").replace("-", "_"), Path(a["file"]).stem, round(a["duration"], 2), " ".join(t for t in a["tags"] if t != "quaternius"), code])
    text = json.dumps(index, ensure_ascii=False, separators=(",", ":")).replace('],["', '],\n["').replace('],"', '],\n"')
    OUT.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{len(models)} models, {len(clips)} clips on {len(rigs)} rigs")


if __name__ == "__main__":
    main()
