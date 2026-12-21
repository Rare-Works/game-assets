"""Rebuilds packs.json, the list of CC0 packs read from GitHub, pinned to each repo's newest commit, and packs-index.json, their file lists.
Also opengameart-index.json, what the OpenGameArt mirror holds. Run: uv run python -m scripts.make_packs   (then run the tests; a new commit can move files).
Needs the GitHub CLI, signed in: it makes about 170 calls."""
import json
import re
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import sources
from game_assets.sources import AUDIO_EXT, DATA_EXT, IMAGE_EXT, MODEL_EXT

OUT = Path(sources.__file__).parent

SUPERPOWERS = "sparklinlabs/superpowers-asset-packs"
QUATERNIUS = "trebeljahr/quaternius-showcase"
GAME_ICONS = "game-icons/icons"
# folder, title, look, view, tile size, search words (judged by eye from the previews, 2026-12-19)
SUPERPOWERS_PACKS = [
    ("3d-character", "3D Character", "lowpoly", "3d", 0, "character boy street city"),
    ("3d-vehicles", "3D Vehicles", "lowpoly", "3d", 0, "vehicle car tank boat plane ship submarine"),
    ("3d-warriors", "3D Warriors", "lowpoly", "3d", 0, "warrior knight viking weapon armor"),
    ("backgrounds", "Backgrounds", "pixel", "side", 0, "background parallax forest desert city cave lava"),
    ("medieval-fantasy", "Medieval Fantasy", "pixel", "topdown", 16, "medieval fantasy castle village grass strategy rts"),
    ("ninja-adventure", "Ninja Adventure", "pixel", "topdown", 16, "ninja japan village grass snow forest water rpg"),
    ("prehistoric-platformer", "Prehistoric Platformer", "pixel", "side", 16, "prehistoric dinosaur platformer caveman grass jungle"),
    ("rpg-battle-system", "RPG Battle System", "pixel", "side", 0, "rpg battle monster hero turn based fantasy"),
    ("space-shooter", "Space Shooter", "pixel", "topdown", 0, "space shooter ship planet scifi"),
    ("top-down-shooter", "Top Down Shooter", "pixel", "topdown", 16, "shooter scifi gun tank modern"),
    ("western-fps-2d", "Western FPS 2D", "pixel", "front", 32, "western cowboy fps saloon desert"),
]
ZUUJIS = {"author": "Zuujis", "made": "AI"}
KENNEY = {"author": "Kenney", "license_file": "README.md", "only": r"^(models|sprites|sounds|audio)/", "tags": "cartoon kenney"}
# Repos kept by the people who made the art, each one looked at on 2026-12-19. Left out: repos that re-upload art from other sites under a CC0 label
# they can't back up, and copies of kenney.nl and opengameart.org. Kenney's own repos are his: there his README gives the art to CC0, his code is MIT.
REPOS = {
    "open-duelyst/duelyst": {"title": "Duelyst", "author": "Counterplay Games", "look": "pixel", "root": "app/resources/", "skip": r"\.(ttf|otf)$|^(shop|fonts)/|@2x",
                             "tags": "fantasy card battle tactics unit monster general spell effect animated spritesheet"},
    "doficia/project-cordon-sprites": {"title": "Project Cordon", "author": "Doficia and contributors", "look": "pixel", "only": r"^sprites/",
                                       "tags": "post apocalyptic weapon gun armor item icon"},
    "HoangLong256/pixel-buildings": {"title": "Pixel Buildings", "look": "pixel", "view": "isometric", "only": r"^(buildings|effects)/",
                                     "tags": "building house town city village summer winter 8 angles"},
    "vaarn/vaarn-tilesets": {"title": "Vaarn Tilesets", "look": "pixel", "view": "topdown", "tile_px": 8, "kind": "tileset", "only": r"^tilesets/", "tags": "hexagon map desert scifi world"},
    "yoku7hana/pixel-scrapbook": {"title": "Pixel Scrapbook", "look": "pixel", "tags": "scrapbook props 32px"},
    "PHI-LABS-INC/phi-objects": {"title": "Phi Objects", "author": "Phi Labs", "look": "pixel", "view": "isometric", "only": r"^assets/[^/]+/1x/", "tags": "land object building"},
    "tstamborski/pixelart-icons": {"title": "Pixel-Art Icons", "author": "Tomasz Stamborski", "look": "pixel", "kind": "ui", "only": r"^png/", "tags": "icon item cursor"},
    "Nieobie/game-icon-pack": {"title": "Game Icon Pack", "author": "Nieobie", "kind": "ui", "only": r"^svg/no-padding/", "tags": "icon rounded white vector"},
    "gusvex/256ICONS": {"title": "256 Icons", "kind": "ui", "only": r"\.svg$", "tags": "icon vector interface"},
    "AustinGabriel/Public-Domain-and-CC0-Playing-Cards": {"title": "Playing Cards", "author": "Austin Gabriel", "only": r"\.png$", "tags": "card deck poker spade heart club diamond"},
    "bitsycore/lightmask-2d": {"title": "Lightmask 2D", "tags": "light mask glow spot flare shadow"},
    "wwwriks/wrad-textures": {"title": "WRAD Textures", "author": "Wriks", "look": "realistic", "view": "3d", "kind": "texture", "only": r"^(seamless|photo)/",
                              "tags": "retro psx wall floor metal concrete brick"},
    "darriagada/Decay-Textures": {"title": "Decay Textures", "author": "Daniel Arriagada", "look": "realistic", "view": "3d", "kind": "texture", "only": r"^textures/.*\.(png|jpg)$",
                                  "tags": "grunge dirt rust overlay"},
    "ggbotnet/fonts-cc0": {"title": "GGBotNet Fonts", "author": "GGBotNet", "only": r"\.(ttf|otf)$", "tags": "font pixel display retro"},
    "samanpwbb/wilderplace-fonts": {"title": "Wilderplace Fonts", "author": "Saman Bemel Benrud", "only": r"\.(ttf|otf)$", "tags": "font pixel sans"},
    "nimaid/microfont": {"title": "Microfont 3x5", "only": r"\.ttf$", "look": "pixel", "tags": "font pixel tiny"},
    "AQtun81/Ordinary16_font": {"title": "Ordinary16", "only": r"\.ttf$", "look": "pixel", "tags": "font pixel sans"},
    "jessechen/bubbletea": {"title": "Bubbletea 4x5", "only": r"\.ttf$", "look": "pixel", "tags": "font pixel round"},
    "facebookincubator/Meta-open-sound": {"title": "Meta Open Sound", "author": "Meta", "only": r"^systems/", "tags": "instrument note piano guitar sample"},
    "wyzowl/sfx-kit": {"title": "SFX Kit", "author": "Wyzowl", "tags": "sound effect ui whoosh impact", "made": "AI-written code"},
    "subsoap/chip-sounds": {"title": "Chip Sounds", "author": "subsoap", "look": "pixel", "tags": "retro 8bit sound effect arcade"},
    "NeoSoundFonts/SimonePiervergili-SoundEffects": {"title": "Recorded Sound Effects", "author": "Simone Piervergili", "tags": "sound effect recording"},
    "mshark1/audio-mcp-assets": {"title": "Retro UI Sounds", "only": r"^sfx-retro-ui/", "tags": "retro ui sound effect", "made": "AI-written code"},
    "effacestudios/Royalty-Free-Music-Pack": {"title": "Music Pack", "author": "Efface Studios", "only": r"\.mp3$", "tags": "music loop song"},
    "kayquer/kit-cidade-lowpoly": {"title": "Low Poly City Kit", "look": "lowpoly", "view": "3d", "only": r"^models/", "made": "AI-written code",
                                   "tags": "city building road house casa predio rua arvore veiculo"},
    "SkywolfGameStudios/CC0Tree": {"title": "CC0Tree", "author": "Skywolf Game Studios", "look": "lowpoly", "view": "3d", "only": r"^(All|New|Updated) Models/", "tags": "tree nature prop"},
    "JaronKBragg7337/asset-pack-ue-threejs-blender-unity": {"title": "ModKit", "look": "lowpoly", "view": "3d", "only": r"^exports/(GLTF|FBX_LOD)/",
                                                            "tags": "modular building wall floor industrial prop"},
    "Vuena/free-low-poly-characters-cc0": {"title": "Blocky Characters", "author": "Vuena", "look": "lowpoly", "view": "3d", "only": r"^GLB/|^Unity/", "tags": "character rigged animated"},
    "founden-bot/free-rigged-game-characters": {"title": "Rigged Game Characters", "look": "realistic", "view": "3d", "skip": r"^images/", "made": "AI", "tags": "orc boar character animated"},
    "luriddream/retro-shipyard-kit": {"title": "Retro Shipyard Kit", "author": "luriddream", "look": "lowpoly", "view": "3d", "tags": "psx retro harbor ship industrial"},
    "wwwriks/wrad-arms": {"title": "WRAD Arms", "author": "Wriks", "look": "lowpoly", "view": "3d", "tags": "fps viewmodel hands psx retro rigged"},
    "tse-wei-chen/PolyhedralDice": {"title": "Polyhedral Dice", "view": "3d", "tags": "dice d4 d6 d8 d10 d12 d20 tabletop"},
    "KenneyNL/Starter-Kit-3D-Platformer": KENNEY | {"title": "Kenney Starter Kit 3D Platformer", "license_line": r"Sprites and 3D Models _\(CC0 licensed\)_", "only": r"^(models|sprites)/"},
    "KenneyNL/Starter-Kit-City-Builder": KENNEY | {"title": "Kenney Starter Kit City Builder", "license_line": r"Sprites and 3D Models _\(CC0 licensed\)_", "only": r"^(models|sprites)/"},
    "KenneyNL/Starter-Kit-Match-3": KENNEY | {"title": "Kenney Starter Kit Match-3", "license_line": r"Assets included in this package[^\n]*CC0 licensed\][^\n]*"},
    "KenneyNL/Starter-Kit-FPS": KENNEY | {"title": "Kenney Starter Kit FPS", "license_line": r"(Assets included in this package|Sprites)[^\n]*CC0 licensed[^\n]*"},
    "KenneyNL/Starter-Kit-Racing": KENNEY | {"title": "Kenney Starter Kit Racing", "license_line": r"(Assets included in this package|Sprites)[^\n]*CC0 licensed[^\n]*"},
    "zuujis-cc0/free-game-assets-buildings": ZUUJIS | {"title": "Zuujis Buildings", "look": "painted", "view": "isometric", "tags": "building city house tower guild"},
    "zuujis-cc0/free-game-assets-covenant-hall": ZUUJIS | {"title": "Zuujis Covenant Hall", "look": "painted", "view": "isometric", "only": r"^Sprites/", "tags": "gothic hall building"},
    "zuujis-cc0/free-game-assets-from-the-ground-up": ZUUJIS | {"title": "Zuujis From the Ground Up", "look": "painted", "tags": "city building construction"},
    "zuujis-cc0/free-game-assets-people": ZUUJIS | {"title": "Zuujis People", "tags": "character monster person walk animated spritesheet"},
    "zuujis-cc0/free-game-assets-effects": ZUUJIS | {"title": "Zuujis Effects", "look": "pixel", "tags": "effect explosion fire magic lightning impact animated strip"},
    "zuujis-cc0/free-game-assets-props": ZUUJIS | {"title": "Zuujis Props", "tags": "prop item pickup street"},
    "zuujis-cc0/free-game-assets-nature": ZUUJIS | {"title": "Zuujis Nature", "tags": "tree bush plant rock nature"},
    "zuujis-cc0/free-game-assets-backgrounds": ZUUJIS | {"title": "Zuujis Backgrounds", "look": "painted", "view": "side", "kind": "background", "tags": "parallax background cloud sky"},
    "zuujis-cc0/free-game-assets-space": ZUUJIS | {"title": "Zuujis Space", "tags": "space ship planet asteroid shooter"},
    "zuujis-cc0/free-game-assets-icons": ZUUJIS | {"title": "Zuujis Icons", "kind": "ui", "tags": "icon item gem"},
    "zuujis-cc0/free-game-assets-game-pieces": ZUUJIS | {"title": "Zuujis Game Pieces", "look": "pixel", "tags": "board piece card chess dice"},
    "zuujis-cc0/free-game-assets-cars": ZUUJIS | {"title": "Zuujis Cars", "tags": "car vehicle"},
    "zuujis-cc0/free-game-assets-aircraft": ZUUJIS | {"title": "Zuujis Aircraft", "view": "3d", "tags": "plane jet helicopter aircraft"},
    "zuujis-cc0/free-game-assets-sounds": ZUUJIS | {"title": "Zuujis Sounds", "tags": "laser explosion arcade space sound effect"},
}


def github(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, encoding="utf-8", timeout=60).stdout)


def useful(pack, path, tree=()):
    """Files the tool can need: the pack's art, what belongs to it, and every text that can name a license.
    A .txt is frame data only beside a picture of the same name, like spritesheet.txt beside spritesheet.png. tree: every path, in lower case."""
    if path == pack.get("license_file") or path.startswith(pack["root"]) and sources.license_files([path]):
        return True
    stem, _, ends = path.rpartition(".")
    ends = ends.lower()
    if ends == "txt" and not any(f"{stem}.{e}".lower() in tree for e in IMAGE_EXT):
        return False
    return (path.startswith(pack["root"]) and ends in (*MODEL_EXT, *IMAGE_EXT, *AUDIO_EXT, *DATA_EXT, "ttf", "otf", "bin", "mtl")
            and sources.chosen(pack, path.removeprefix(pack["root"])))


def opengameart(pool):
    """Titles and authors of the entries the mirror really holds. Its plan also lists entries it has yet to copy."""
    raw = "https://raw.githubusercontent.com/zuujis-cc0"

    def read(path):
        with urllib.request.urlopen(f"{raw}/{path}", timeout=60) as r:
            return json.load(r)

    def held(repo):
        try:
            return set(read(f"{repo}/HEAD/.mirror.json")["assets"])
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            return set()
    plan = read("cc0-mirror/HEAD/plan/opengameart.json")
    there = dict(zip(plan["repos"], pool.map(held, plan["repos"]), strict=True))
    out = {i: [a["repo"].removeprefix("opengameart-"), a["meta"]["name"], ", ".join(a["meta"]["authors"])]
           for i, a in plan["assets"].items() if i in there.get(a["repo"], ())}
    write_lines("opengameart-index.json", out)
    print(f"OpenGameArt mirror: {len(out):,} of {len(plan['assets']):,} entries")


def game_icons(ref):
    """One pack per artist folder. license.txt gives every icon CC-BY 3.0 unless it marks the artist CC0; folders it names no artist for are left out."""
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{GAME_ICONS}/{ref}/license.txt", timeout=30) as r:
        text = r.read().decode("utf-8")
    artists = re.findall(r"^- ([^,\n]+?)(?:,[^\n]*?)?( - CC0)?\s*$", text, re.M)
    folders = [f["path"] for f in github(f"repos/{GAME_ICONS}/git/trees/{ref}")["tree"] if f["type"] == "tree"]
    packs = []
    for folder in folders:
        key = re.sub(r"[^a-z0-9]", "", folder)
        name, cc0 = next(((n, c) for n, c in artists if re.sub(r"[^a-z0-9]", "", n.lower()) == key), None) or \
            next(((n, c) for n, c in artists if key.startswith(re.sub(r"[^a-z0-9]", "", n.lower()))), (None, None))
        if not name:
            continue
        line = rf"(?m)^- {re.escape(name)}\b[^\n]*CC0" if cc0 else r"Icons provided under the Creative Commons 3\.0 BY[\w-]*"  # with any -SA, -NC or -ND after it
        packs.append({"id": f"gameicons/{folder}", "source": "gameicons", "title": f"game-icons.net icons by {name}", "author": name, "repo": GAME_ICONS,
                      "ref": ref, "root": f"{folder}/", "license_file": "license.txt", "license_line": line, "page": "https://game-icons.net",
                      "look": "", "view": "", "tile_px": 0, "kind": "ui", "only": r"\.svg$", "tags": "icon game rpg fantasy vector white black"}
                     | ({} if cc0 else {"credit": "CC-BY-3.0"}))
    return packs


def write_lines(name, data):
    """One entry per line, so a change shows up as a readable diff."""
    def lines(d):
        return "{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {lines(v) if isinstance(v, dict) else json.dumps(v, ensure_ascii=False)}"
                                 for k, v in sorted(d.items())) + "\n}"
    (OUT / name).write_text(lines(data) + "\n", encoding="utf-8", newline="\n")


def main():
    def head(repo):
        return github(f"repos/{repo}/commits/HEAD")["sha"]

    packs, ref = [], head(SUPERPOWERS)
    for folder, title, look, view, tile, tags in SUPERPOWERS_PACKS:
        packs.append({"id": f"superpowers/{folder}", "source": "superpowers", "title": title, "author": "Pixel-boy (Sparklin Labs)",
                      "repo": SUPERPOWERS, "ref": ref, "root": f"{folder}/", "license_file": "LICENSE.txt",
                      "page": f"https://github.com/{SUPERPOWERS}/tree/master/{folder}", "look": look, "view": view, "tile_px": tile, "tags": tags})

    for repo in github("users/KayKit-Game-Assets/repos?per_page=100"):
        name = re.sub(r"^KayKit-|-1\.0$", "", repo["name"])
        packs.append({"id": f"kaykit/{name.lower()}", "source": "kaykit", "title": f"KayKit {name.replace('-', ' ')}", "author": "Kay Lousberg",
                      "repo": repo["full_name"], "ref": head(repo["full_name"]), "root": "", "license_file": "LICENSE.txt", "page": repo["html_url"],
                      "look": "lowpoly", "view": "3d", "tile_px": 0, "tags": "stylized cartoon"})

    ref = head(QUATERNIUS)
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{QUATERNIUS}/{ref}/LICENSES.md", timeout=30) as r:
        text = r.read().decode("utf-8")
    folders = dict(re.findall(r"^\| `(\w+)` \| `public/glb/(\w+)/` \|", text, re.M))
    rows = re.findall(r"^\| `(\w+)` \| (.+?) \| \S+ \| (https://quaternius\.com/\S+) \|", text, re.M)
    rows.append(("modular_medieval_buildings_pack", "Modular Medieval Building Pack", "https://quaternius.com/packs/modularmedievalbuildings.html"))
    for pack, title, page in rows:
        packs.append({"id": f"quaternius/{pack}", "source": "quaternius", "title": title, "author": "Quaternius", "repo": QUATERNIUS, "ref": ref,
                      "root": f"public/glb/{folders.get(pack, pack)}/", "license_page": page, "page": page, "look": "lowpoly", "view": "3d",
                      "tile_px": 0, "tags": "stylized"})

    packs += game_icons(head(GAME_ICONS))

    def repo_pack(item):
        repo, about = item
        ref = head(repo)
        files = [f["path"] for f in github(f"repos/{repo}/git/trees/{ref}")["tree"]]
        license_file = next((f for f in files if re.fullmatch(r"(licen[cs]e|copying)(\.\w+)?", f, re.I)), "")
        return {"id": f"github/{repo}", "source": "github", "author": repo.split("/")[0], "repo": repo, "ref": ref, "root": "", "license_file": license_file,
                "page": f"https://github.com/{repo}", "look": "", "view": "", "tile_px": 0} | about

    def tree(repo_ref):
        got = github("repos/{}/git/trees/{}?recursive=1".format(*repo_ref))
        assert not got["truncated"], repo_ref
        return "{}@{}".format(*repo_ref), {f["path"]: f["sha"] for f in got["tree"] if f["type"] == "blob"}

    with ThreadPoolExecutor(8) as pool:
        opengameart(pool)
        packs += pool.map(repo_pack, REPOS.items())
        trees = dict(pool.map(tree, sorted({(p["repo"], p["ref"]) for p in packs})))
    index = {}
    for p in packs:
        key = f"{p['repo']}@{p['ref']}"
        lower = {f.lower() for f in trees[key]}
        index.setdefault(key, {}).update({f: sha for f, sha in trees[key].items() if useful(p, f, lower)})
    (OUT / "packs.json").write_text(json.dumps(packs, indent=1) + "\n", encoding="utf-8", newline="\n")
    write_lines("packs-index.json", index)
    print(f"{len(packs)} packs, {sum(map(len, index.values())):,} files")


if __name__ == "__main__":
    main()
