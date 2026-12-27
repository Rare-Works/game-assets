"""Rebuilds sets-3d-index.json: 3D sets whose makers keep a list of their own, each pinned to its newest commit where it has one.
Every model is downloaded once and measured, so triangles, size and clips are what the file holds, not what a list says.
Run: uv run python -m scripts.make_sets_3d <folder to keep the downloads in> [set ...]   (then run the tests). Sets not named stay as they are."""
import hashlib
import json
import re
import sys
import time
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import AssetError, glb, net, sources

OUT = Path(sources.__file__).parent / "sets-3d-index.json"
HF, RAW = "https://huggingface.co", "https://raw.githubusercontent.com"

# The categories of Lowpoly World are in Chinese only.
WORDS = {
    "Uncategorized": "personal care hygiene beauty medical", "个人用品/服装": "clothes clothing wear", "个人用品/鞋包": "shoes bags accessories wear",
    "交通/公路客货车辆": "vehicle road", "交通/船舶与航空": "vehicle ship boat aircraft", "交通/轨道及索道": "vehicle rail train", "交通/轻型与人力车辆": "vehicle light cart bike",
    "动物/小型哺乳类": "animal mammal", "动物/昆虫节肢": "animal insect bug", "动物/有蹄与大型哺乳类": "animal mammal", "动物/海洋无脊椎": "animal sea ocean", "动物/灵长与啮齿": "animal mammal",
    "动物/爬行动物与两栖类": "animal reptile amphibian", "动物/甲壳贝类": "animal sea shell crustacean", "动物/鱼类": "animal fish sea", "动物/鸟类及小型翼兽": "animal bird wings",
    "动物/鸟类水鸟": "animal bird water", "动物/鸟类陆鸟": "animal bird", "家具": "furniture", "家具/床具": "furniture bed bedroom", "家具/座椅": "furniture seat chair", "家具/收纳": "furniture storage",
    "家具/桌台": "furniture table desk", "家居/厨房": "household kitchen", "家居/浴室": "household bathroom", "家居/清洁用品": "household cleaning laundry", "家居/灯具": "household lamp light",
    "家居/烹饪器具": "household kitchen cooking", "家居/餐饮器皿": "household kitchen tableware dishes", "工业/土方与施工机械": "industrial construction machine vehicle", "工业/机床": "industrial machine tool workshop",
    "工业/流体与处理设备": "industrial machine pump tank", "工业/输送与仓储": "industrial warehouse conveyor", "建筑/住宅": "building house home", "建筑/公共与商业": "building public shop city",
    "建筑/墙面与围护构件": "building part wall fence", "建筑/宗教与历史": "building temple church historic", "建筑/屋顶构件": "building part roof", "建筑/柱梁与承重构件": "building part column beam",
    "建筑/楼梯与通行构件": "building part stairs ramp", "建筑/门窗构件": "building part door window", "植物/多肉与仙人掌": "plant succulent cactus desert", "植物/棕榈及大型叶丛": "plant palm tropical",
    "植物/花卉": "plant flower", "植物/草本蕨类": "plant herb fern", "植物/藤本": "plant vine climbing", "植物/针叶树": "plant tree conifer evergreen", "植物/阔叶树": "plant tree",
    "科学/观测与实验仪器": "science laboratory instrument", "自然/岩石地貌": "nature rock terrain", "自然/水冰地貌": "nature water ice terrain", "自然/洞穴矿晶": "nature cave crystal mineral",
    "自然/真菌": "nature mushroom fungus", "自然/陆地地表": "nature ground terrain", "食品/意面与异国面点": "food pasta", "食品/特色甜食": "food dessert sweet", "食品/甜点糖果": "food dessert candy sweet",
    "食品/面包与烘焙": "food bread bakery", "食品/面点与米食": "food rice dumpling", "食品/餐食组合": "food meal", "食材/叶菜与花菜": "food vegetable", "食材/根茎与瓜菜": "food vegetable",
    "食材/籽荚坚果": "food nut bean", "食材/肉质水果": "food fruit"}

# Gobkit numbers its packs; what is in each, in words people search with.
THEMES = {
    "free": "minion monster creature", "animal": "animal", "birds": "animal bird", "dino": "dinosaur prehistoric animal", "farm": "farm animal livestock", "insect001": "insect bug", "insect002": "insect bug beetle",
    "human001": "supermarket shop", "human002": "office business", "human003": "medieval castle fantasy", "human004": "army soldier military", "human005": "hospital medical", "human006": "orc fantasy warrior",
    "human007": "firefighter rescue", "human008": "airport travel", "human009": "election politics", "human010": "orc fantasy warrior", "human011": "halloween horror monster", "human012": "police prison",
    "human013": "royal court castle medieval fantasy", "human014": "fighter martial arts", "human015": "city town people job", "human016": "viking warrior", "human017": "farm farmer", "human018": "robot mech sci-fi",
    "human019": "school", "human020": "construction worker builder", "human021": "restaurant kitchen", "human022": "army soldier special forces military", "human023": "city police gang cyberpunk", "human024": "child kid",
    "human025": "christmas winter market", "human026": "market merchant shopkeeper fantasy", "human027": "hotel", "human028": "office business"}


# Names it wrote as one word, which no search would find.
JOINED = {"Proboscismonkey": "Proboscis monkey", "Capegroundsquirrel": "Cape ground squirrel", "Moorishidol": "Moorish idol", "Poitoudonkey": "Poitou donkey", "Zebrafoal": "Zebra foal",
          "Redhornedowl": "Red horned owl", "Agentowl": "Agent owl", "Goldenpheasant": "Golden pheasant", "Greathornbill": "Great hornbill", "Trex": "T-Rex", "Schoolkid": "School kid",
          "Acornweevil": "Acorn weevil", "Asianladybeetle": "Asian lady beetle", "Jewelbeetle": "Jewel beetle", "Leafbeetle": "Leaf beetle", "Minotaurbeetle": "Minotaur beetle",
          "Twentyeightspotladybird": "Twenty-eight-spot ladybird", "Pizzaiolo": "Pizza chef", "Probie": "Rookie firefighter",
          "Red": "Red panda", "Blue": "Blue bird"}

# What Lowpoly World made to a scale of its own: trucks are 100 m long, trains 6 m and an iceberg 40 cm. The rest is close to life.
NOT_REAL = ("vehicle", "industrial", "nature", "science", "food fruit", "food vegetable")


# Where Lowpoly World's pictures show another plant than the model (looked through 2026-12-27): left out, so a preview draws the model itself.
WRONG_PICTURES = ("plant flower", "plant herb", "plant vine", "plant succulent")


def spaced(name):
    """'BugNetGirl' -> 'Bug Net Girl', 'Aye-aye' stays."""
    return JOINED.get(name) or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name.replace("_", "")).strip()


def commit(dataset):
    return net.get_json(f"{HF}/api/datasets/{dataset}", 0)["sha"]


# Each gives (the address its paths start with, [(key, title, words, look, path of the file, path of its picture, path of the full one)]).
def lowpolyworld():
    dataset = "daftAI2026/lowpoly-world-assets"
    base = f"{HF}/datasets/{dataset}/resolve/{commit(dataset)}/"
    rows = net.get_json(base + net.get_json(base + "catalog/v1/latest.json", 0)["index_path"], 0)["assets"]
    path = lambda url: url.partition("/resolve/main/")[2]  # noqa: E731
    return base, [(r["id"], r["name_en"], WORDS[r["category"]], "lowpoly", path(r["glb_url"]), path(r["preview_url"]), "") for r in rows]


def scandihome():
    dataset = "TuTao/scandi-home-lowpoly"
    base = f"{HF}/datasets/{dataset}/resolve/{commit(dataset)}/"
    rows = {r["name"]: r for line in net.get(base + "metadata.jsonl").decode("utf-8").splitlines() if line.strip() for r in [json.loads(line)]}
    held = {f["rfilename"] for f in net.get_json(f"{HF}/api/datasets/{dataset}", 0)["siblings"]}
    return base, [(n, n.replace("_", " ").capitalize(), " ".join(dict.fromkeys(f"{r['room']} {r['category']} furniture household".replace("_", " ").split())), "lowpoly", r["files"]["glb"], r["files"]["preview"], "")
                  for n, r in rows.items() if r["files"]["glb"] in held]


def gobkit():
    base = "https://gobkit.com/"
    out = []
    for pack in net.get_json(base + "api/free", 0)["packs"]:
        theme = pack["id"].removeprefix("gobkit-").removesuffix("-pack")
        kind = "nature environment" if theme == "nature-kit" else THEMES.get(theme) or THEMES[re.sub(r"\d+$|B$", "", theme)]
        who = " character person" if theme.startswith("human") else ""
        out += [(re.sub(r"[^a-z0-9]+", "-", f"{theme}-{m['id']}".lower()), spaced(m["name"]), kind + who, "lowpoly", m["url"].removeprefix(base), "", "") for m in pack["models"]]
    return base, out


def sint():
    repo = "inhabitants/sint-3d"
    base = f"{RAW}/{repo}/{net.get_json(f'https://api.github.com/repos/{repo}/commits/main', 0)['sha']}/"
    return base, [(i["slug"], i["title"], f"{i['kind']} {i['line']}" + (" weapon gun" if p["slug"] == "arsenal" and i["kind"] in ("rifle", "handgun", "submachine", "shotgun", "heavy") else ""),
                   "realistic" if p["slug"] == "arsenal" else "painted", i["lite"]["file"], i["preview"], i["full"]["file"]) for p in net.get_json(base + "catalog.json", 0)["packs"] for i in p["items"]]


SETS = {"lowpolyworld": lowpolyworld, "scandihome": scandihome, "gobkit": gobkit, "sint": sint}


def measured(data):
    """-> (triangles, [x, y, z] as it stands, its clips, whether it has a skeleton)"""
    motion = glb.motion(data)
    ends = glb.bounds(data, moving=bool(motion["clips"]))
    return glb.triangles_drawn(data), [round(b - a, 3) for a, b in zip(*ends, strict=True)], [c[0] for c in motion["clips"]], bool(motion["joints"])


def patiently(url):
    """net.get, and when the site asks to slow down, again after some minutes."""
    for _ in range(6):
        try:
            return net.get(url, keep=False)
        except AssetError as e:
            if "429" not in str(e) and "too many" not in str(e).lower():
                raise
            time.sleep(100)
    raise AssetError(f"still too many requests: {url}")


def is_real(name, words):
    """Whether its size in the file is its size in life (looked through 2026-12-27). Gobkit's packs each have their own scale; Sint makes every longest side 1."""
    return name == "scandihome" or name == "lowpolyworld" and not words.startswith(NOT_REAL)


def kept_copy(folder, name, url):
    """The file at url, kept for the next run when its address names a commit. Gobkit's don't: a file there can change, so it is fetched each time."""
    path = folder / name / hashlib.sha256(url.encode()).hexdigest()[:24]
    if name == "gobkit" or not path.exists():
        net.write_atomic(path, patiently(url))
    return path.read_bytes()


def without_wrong_pictures(folder, base, rows):
    """A picture that several models share is wrong for all but one of them, and nothing says for which."""
    with ThreadPoolExecutor(3) as pool:
        sums = list(pool.map(lambda r: hashlib.sha256(kept_copy(folder, "pictures", base + urllib.parse.quote(r[5]))).hexdigest(), rows))
    shared = {s for s, n in Counter(sums).items() if n > 1}
    return [(*r[:5], "", r[6]) if s in shared or r[1] in ("Baobab", "Engaged column") or r[2].startswith(WRONG_PICTURES) else r for r, s in zip(rows, sums, strict=True)]


def one(name, folder):
    base, rows = SETS[name]()
    if name == "lowpolyworld":
        rows = without_wrong_pictures(folder, base, rows)
    if len({r[0] for r in rows}) != len(rows):
        sys.exit(f"{name}: two models have the same id")

    def read(row):
        key, title, words, look, path, picture, full = row
        try:
            data = kept_copy(folder, name, base + urllib.parse.quote(path))
            triangles, size, clips, rigged = measured(data)
        except Exception as e:  # a broken file is left out, not the whole set
            print(f"left out {name}:{key}: {e!r}")
            return None
        extra = []
        if full:
            whole = patiently(base + urllib.parse.quote(full))
            extra = [full, hashlib.sha256(whole).hexdigest(), glb.triangles_drawn(whole)]
        return key, [title, words, triangles, size, path, hashlib.sha256(data).hexdigest(), picture, clips, rigged, look, is_real(name, words), *extra]
    with ThreadPoolExecutor(3) as pool:
        models = dict(r for r in pool.map(read, rows) if r)
    print(name, len(models), "of", len(rows))
    return {"base": base, "models": models}


def main():
    folder, *names = sys.argv[1:]
    index = json.loads(OUT.read_text(encoding="utf-8")) if names else {}
    for name in names or SETS:
        index[name] = one(name, Path(folder))
    OUT.write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
