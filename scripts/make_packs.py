"""Rebuilds packs.json, the list of CC0 packs read from GitHub, pinned to each repo's newest commit, and packs-index.json, their file lists.
Also opengameart-index.json, what the OpenGameArt mirror holds. Run: uv run python -m scripts.make_packs   (then run the tests; a new commit can move files).
Needs the GitHub CLI, signed in: it makes about 200 calls.
With --new it only adds the packs that packs.json doesn't have yet and leaves the others at their commit.
With --words it only reads again what the repos say about their files, at the commits packs.json has."""
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game_assets import licenses, sources
from game_assets.sources import AUDIO_EXT, DATA_EXT, IMAGE_EXT, MODEL_EXT

OUT = Path(sources.__file__).parent

SUPERPOWERS = "sparklinlabs/superpowers-asset-packs"
QUATERNIUS = "trebeljahr/quaternius-showcase"
GAME_ICONS = "game-icons/icons"
KHRONOS = "KhronosGroup/glTF-Sample-Assets"
SUPERRARE = "Rare-Works/super-rare-asset-pack"  # our own: packs from itch.io, checked and cleaned there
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
def horrd_garden(repo, ref):
    """{model: [triangles, [width, height, depth] in metres]}, as their list states them."""
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{ref}/garden.json", timeout=30) as r:
        plants = json.load(r)["models"]
    return {p["slug"]: [p["compact"]["triangles"], [round(p["compact"]["sizeMm"][k] / 1000, 3) for k in ("width", "height", "depth")]] for p in plants}


# What the 179 numbered spell icons of SpriteCook show, looked at one by one.
SPELLS = {f"spell-icon-set/icon_{n}.png": f"{what} spell skill ability" for n, what in enumerate(" ".join("""
fire fireball|ice snowflake|lightning|arcane shard|nature hand|wind swirl|shadow meteor|meteor rock|ice snowflake|lightning bolt|speed run haste|roots entangle|holy
shield|shadow figure|fire flames|ice block freeze|storm cloud lightning|arcane portal summon|tree treant nature|holy cross hands heal|broken heart curse|fire phoenix|ice
crystals|lightning strike|arcane burst|poison cloud|fire sword slash|scream fear banshee|fire flame|water orb bubble|lightning|wind swirl|leather armor|nature figure
blessing|shadow bird|meteor rock|ice snowflake|sun burst light|spell book|acid poison spill|holy hand light|arcane burst|fire fireball|ice snowflake|crystal
lightning|rune stone|leaf nature|lightning holy|shadow lord figure|arcane comet|ice comet|fire comet|ice sword|arcane orb|poison comet|sword slash|poison blade|blood
axe|shadow sword|fire bow arrow|shadow spear|poison spear|poison blade|lightning|ice crystals|poison skull fire|arcane portal|fire sword|wind sword|sword slash|blood
sword|ice sword|fire claw|arrows volley|ice arrows|poison snake|ice comet|fire comet|ice shard|blood ice clash|ice shards|ice spear|fire slash spin|fire burst|earth
explosion rocks|arcane magic circle|water magic circle|nature magic circle|fire magic circle|arcane crystal summon|nature crystal summon|water figure shield meditate|ice
eruption|ice shield|blood sword|poison snakes|fire sword|poison arrows rain|arcane crystal lightning|poison claw|shadow sword|fire sword|holy sword|ice comet|shadow
blade|blood sword|poison lightning claw|water hammer|fire arrows rain|fire arrow|ice arrows rain|fire sword ground|ice shield|holy crystal summon|fire arrow comet|ice
arrow|fire fireball|nature shield|nature beast figure|water shield|fire explosion rocks|fire hammer|earth explosion rocks|water beam|fire comet|fire explosion|holy
beam|poison splash|water comet|fire arrow|fire sword|healing hand cross|arcane swirl|holy winged shield sword|winged shield lightning|lightning|arcane staff|water orb
staff|ice orb|fire staff|holy shield lightning|ice crystals|potion green|love potion|fire sword|healing hand cross|arcane swirl|water rune|potion purple|wind swirl|heart
love heal|ice comet|nature fist|arcane winged shield|water vortex|meteor rock|water beam|poison sword|ice wolf|thorns vines|water orb bubble|meteor rock|moon staff|shadow
sword|holy hourglass time|ice comet|flower nature|potion pink|fire sword|meteor rock|shadow dagger|nature totem|fire sword|thorns vines|arcane swirl|meteor rock|moon
staff|shadow dagger|holy totem""".split()).split("|"), 1)}


def at_commit(repo, ref, path):
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{ref}/{path}", timeout=30) as r:
        return r.read().decode("utf-8")


def sticker_words(repo, ref):
    return {s["file"].removeprefix("sprites/"): " ".join(s["tags"]) for s in json.loads(at_commit(repo, ref, "sprites.json"))["sprites"]}


def kids_words(repo, ref):
    return {a["file"]: " ".join([a["category"], *a["tags"]]) for a in json.loads(at_commit(repo, ref, "skills/kids-game-ui/assets/catalog.json"))["assets"]}


KIDS_UI = {"author": "HeyHappy Studio", "credit": "CC-BY-4.0", "license_file": "skills/kids-game-ui/assets/LICENSE.md", "root": "skills/kids-game-ui/assets/", "only": r"\.webp$", "words": kids_words,
           "license_line": r"The 3D sprites and scenes in this folder[^()]*\(https://creativecommons\.org/[^()]*\)", "look": "painted", "tags": "kids children cute 3d bubble soft"}


def hoakit(repo, ref, folder):
    """-> [(art file inside the folder, its record in their catalog)]. A model goes by its name without the ending, like everywhere."""
    records = [a for a in json.loads(at_commit(repo, ref, "skills/cc0-game-assets/catalog.json"))["assets"] if a["pack"] == folder]
    return [(re.sub(r"\.glb$", "", f.removeprefix(f"assets/{folder}/")), a) for a in records for f in a["files"] if not f.endswith((".json", ".jpg"))]


def hoakit_facts(file, a):
    """What their catalog measured, in a few words."""
    if a["kind"] == "sound":
        return f"{a['seconds']:g} s{', loops' if a['loop'] else ''}"
    if a["kind"] == "effect":
        return f"{a['frames']} frames of {a['frame_size']}x{a['frame_size']}px at {a['fps']} a second{', loops' if a['loop'] else ', plays once'}"
    if a["kind"] == "background":
        layer = next((x for x in a["layers"] if file.endswith(f"/{x['file']}")), None)
        return f"layer {layer['name']}, moves at {layer['speed']:g} of the camera's speed" if layer else f"all {len(a['layers'])} layers in one picture"
    if "animations" in a:
        return f"clips: {', '.join(a['animations'])}"
    return ""


def hoakit_pack(folder, title, **more):
    """One of HoaKit's packs. Their models state width, depth and height; the files have y up."""
    return f"hoa-git/cc0-game-assets#{folder}", {
        "title": f"HoaKit {title}", "author": "HoaKit", "made": "AI-written code", "root": f"assets/{folder}/", "skip": r"\.(jpg|gif|fnt)$|^font/.*\.png$",
        "words": lambda repo, ref: {f: " ".join([a["text"], *(["loop"] if a.get("loop") else []), *a.get("animations", ())]) for f, a in hoakit(repo, ref, folder)}, "facts": lambda repo, ref: {f: hoakit_facts(f, a) for f, a in hoakit(repo, ref, folder)}} | more | (
        {"models": lambda repo, ref: {f: [a["triangles"], [a["size_m"][0], a["size_m"][2], a["size_m"][1]]] for f, a in hoakit(repo, ref, folder) if "size_m" in a}} if folder.endswith("props") else {})


# Looked at on 2026-12-30. Only what the repo gives away: the full packs are sold on itch.io.
HOAKIT = dict([
    hoakit_pack("ui-sounds", "interface sounds", tags="ui interface sound effect"),
    hoakit_pack("retro-sounds", "8-bit sounds", tags="retro 8bit arcade sound effect"),
    hoakit_pack("psx-horror-sounds", "PS1 horror sounds", tags="horror psx sound effect"),
    hoakit_pack("ui-icons", "interface icons", kind="ui", only=r"\.svg$", tags="icon vector"),
    hoakit_pack("rpg-item-icons", "RPG item icons", kind="ui", look="pixel", tags="rpg inventory icon 16x16"),
    hoakit_pack("input-prompts", "button prompts", kind="ui", look="pixel", tags="key keyboard mouse controller gamepad xbox playstation switch prompt 16x16"),
    hoakit_pack("seamless-textures", "stylized textures", kind="texture", look="painted", tags="tiling"),
    hoakit_pack("pixel-textures", "pixel textures", kind="texture", look="pixel", tags="tiling 32x32"),
    hoakit_pack("psx-horror-textures", "PS1 horror textures", kind="texture", look="lowpoly", view="3d", tags="psx retro low resolution"),
    hoakit_pack("pixel-vfx", "pixel effects", kind="effect", look="pixel", tags="animated"),
    hoakit_pack("pixel-spells", "pixel spells", kind="effect", look="pixel", tags="animated magic spell"),
    hoakit_pack("psx-props", "PS1 props", look="lowpoly", view="3d", tags="psx retro prop"),
    hoakit_pack("psx-horror-props", "PS1 horror props", look="lowpoly", view="3d", tags="psx retro prop"),
    hoakit_pack("psx-horror-monsters", "PS1 horror monsters", look="lowpoly", view="3d", tags="psx retro character"),
    hoakit_pack("parallax-backgrounds", "parallax backgrounds", kind="background", look="pixel", view="side", tags="layer"),
    hoakit_pack("pixel-ui", "pixel interface kits", kind="ui", look="pixel", tags="hud menu 9-slice font"),
])


def clay_words(repo, ref):
    """Its README has a table: picture, name, file, category, tags."""
    rows = re.findall(r"^\| !.*?\| .*? \| `(.+?)` \| (.+?) \| (.+?) \|", at_commit(repo, ref, "README.md"), re.M)
    return {file: f"{category} {tags}".lower().replace(",", "") for file, category, tags in rows}


def sfx_words(repo, ref):
    return {s["file"]: " ".join([s["category"], *s["tags"]]) for s in json.loads(at_commit(repo, ref, "sounds.json"))["sounds"]}


def sfx_about(repo, ref):
    return {s["file"]: f"{s['description']} For: {'; '.join(s['use_for']).lower()}" for s in json.loads(at_commit(repo, ref, "sounds.json"))["sounds"]}


def retro_about(repo, ref):
    """Its README has a table: file, what it is, length."""
    return {f"sfx-retro-ui/{file}": what for file, what in re.findall(r"^\| `(\S+?\.wav)` \| (.+?) \|", at_commit(repo, ref, "sfx-retro-ui/README.md"), re.M)}


def building_words(repo, ref):
    return {s["image"]: f"{b['setting']} {b['category']} {season}".lower() for b in json.loads(at_commit(repo, ref, "buildings.json")) for season, s in b["seasons"].items()}


def openkit_about(repo, ref):
    """Most of its packs have a MANIFEST.json that says in a sentence what each picture shows."""
    out = {}
    paths = [f for f in whole_tree(repo, ref) if re.fullmatch(r"packs/openkit-[^/]+/MANIFEST\.json", f)]
    with ThreadPoolExecutor(8) as pool:
        for path, text in zip(paths, pool.map(lambda f: at_commit(repo, ref, f), paths), strict=True):
            folder = path.removeprefix("packs/").removesuffix("MANIFEST.json")
            for item in json.JSONDecoder().raw_decode(text)[0].get("items") or []:  # one of them has a stray end
                if isinstance(item, dict) and item.get("png") and item.get("function"):
                    out[folder + item["png"]] = sources.shortened(item["function"], 200)
    return out


def avatar_words(repo, ref):
    return {f"{a['id']}.webp": f"{a['collection']} {a['tone']} {a['light']} light {a['setting']}" for a in json.loads(at_commit(repo, ref, "manifest.json"))["avatars"]}


TOLD = ("words", "about", "facts")  # what a repo says about each file: words count like a name, sentences less, facts are only shown

REPOS = {
    "proofofplay/piratenation-art": {"title": "Pirate Nation", "author": "Proof of Play", "look": "lowpoly", "view": "3d", "root": "Voxel Game Assets/", "lfs": True, "once": True,
                                     "only": r"\.gltf$",  # without the numbered NFT characters, badges, puzzle pieces and work files
                                     "skip": r"^(PFP|Avatar|IOU Pirates|Events|Pirate Skins|Lore Characters|Achievements |ship_shards)/|blueprint|achievement|depr[ei]c|ds_store|template|raffle"
                                             r"|/old|test|\(\d\)\.",
                                     "tags": "voxel pirate ship boat sea ocean island monster fantasy"},
    "open-duelyst/duelyst": {"title": "Duelyst", "author": "Counterplay Games", "look": "pixel", "root": "app/resources/", "skip": r"\.(ttf|otf)$|^(shop|fonts)/|@2x",
                             "tags": "fantasy card battle tactics unit monster general spell effect animated spritesheet"},
    "doficia/project-cordon-sprites": {"title": "Project Cordon", "author": "Doficia and contributors", "look": "pixel", "only": r"^sprites/",
                                       "tags": "post apocalyptic weapon gun armor item icon"},
    "HoangLong256/pixel-buildings": {"named_by": "folder", "title": "Pixel Buildings", "look": "pixel", "view": "isometric", "only": r"^(buildings|effects)/", "words": building_words,
                                     "tags": "building house town city village summer winter 8 angles"},
    "vaarn/vaarn-tilesets": {"title": "Vaarn Tilesets", "look": "pixel", "view": "topdown", "tile_px": 8, "kind": "tileset", "only": r"^tilesets/", "tags": "hexagon map desert scifi world"},
    "yoku7hana/pixel-scrapbook": {"title": "Pixel Scrapbook", "look": "pixel", "tags": "scrapbook props 32px"},
    "PHI-LABS-INC/phi-objects": {"title": "Phi Objects", "author": "Phi Labs", "look": "pixel", "view": "isometric", "kind": "sprite", "only": r"^assets/[^/]+/1x/", "tags": "land object building"},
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
    "wyzowl/sfx-kit": {"title": "SFX Kit", "author": "Wyzowl", "tags": "sound effect ui whoosh impact", "made": "AI-written code", "words": sfx_words, "about": sfx_about},
    "subsoap/chip-sounds": {"title": "Chip Sounds", "author": "subsoap", "look": "pixel", "tags": "retro 8bit sound effect arcade"},
    "NeoSoundFonts/SimonePiervergili-SoundEffects": {"title": "Recorded Sound Effects", "author": "Simone Piervergili", "tags": "sound effect recording"},
    "mshark1/audio-mcp-assets": {"title": "Retro UI Sounds", "only": r"^sfx-retro-ui/", "tags": "retro ui sound effect", "made": "AI-written code", "about": retro_about},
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
    # Offered by its makers in #243. Pinned to their art-only branch: the default one also holds a script under another license.
    "naurunnahansa/horrd-garden": {"title": "Horrd Garden", "author": "Horrd", "made": "AI", "ref": "9d7f24afe832e022d3cb3eccc06c09a304d7b2f5", "root": "models/", "look": "realistic", "view": "3d",
                                   "page": "https://horrd.com/models/garden/", "pictures": "previews/", "models": horrd_garden, "tags": "plant garden balcony"},
    # Looked at on 2026-12-27. Their makers say they are made with AI (the clay icons give the prompt they come from). Left out: logos and splash pictures, a second copy of the same sprites, a hunter that looks like a known game's hero,
    # and OpenKit's separate zip of tabletop monsters (their designs belong to a game).
    "psy88620/game-assets": {"title": "Pixel RPG", "author": "psy88620", "made": "AI", "look": "pixel", "view": "topdown", "root": "packs/", "skip": r"(^|/)_|^(backgrounds|tiles|icons|ui|effects)/",
                             "frames": True, "tags": "rpg fantasy 32x32"},
    "psy88620/game-assets#effects": {"title": "Pixel RPG effects", "author": "psy88620", "made": "AI", "look": "pixel", "root": "packs/effects/", "kind": "effect", "skip": r"(^|/)_", "frames": True,
                                     "tags": "rpg effect animated 32x32"},
    "psy88620/game-assets#tiles": {"title": "Pixel RPG tiles", "author": "psy88620", "made": "AI", "look": "pixel", "view": "topdown", "root": "packs/tiles/", "kind": "tileset", "tile_px": 16,
                                   "skip": r"(^|/)_", "frames": True, "tags": "rpg tile 16x16"},
    "psy88620/game-assets#icons": {"title": "Pixel RPG icons", "author": "psy88620", "made": "AI", "look": "pixel", "root": "packs/icons/", "skip": r"(^|/)_", "frames": True,
                                   "tags": "rpg item inventory icon 32x32"},
    "psy88620/game-assets#ui": {"title": "Pixel RPG interface", "author": "psy88620", "made": "AI", "look": "pixel", "root": "packs/ui/", "kind": "ui", "skip": r"(^|/)_", "tags": "rpg hud 9-slice"},
    "psy88620/game-assets#backgrounds": {"title": "Pixel RPG backgrounds", "author": "psy88620", "made": "AI", "look": "pixel", "view": "side", "root": "packs/backgrounds/", "kind": "background",
                                         "skip": r"(^|/)_", "tags": "parallax background layer"},
    "psy88620/game-assets#sounds": {"title": "Pixel RPG sounds", "author": "psy88620", "made": "AI-written code", "only": r"^(sounds|music)/[^/]+$", "tags": "retro rpg game sound effect"},
    "GrokCodeReliant/OpenKit": {"about": openkit_about, "title": "OpenKit", "author": "GrokCodeReliant", "made": "AI", "look": "painted", "view": "side", "root": "packs/", "only": r"^openkit-sprites-.*/sprites/.*\.png$",
                                "tags": "outlined cartoon"},
    "GrokCodeReliant/OpenKit#icons": {"about": openkit_about, "title": "OpenKit icons", "author": "GrokCodeReliant", "made": "AI", "look": "painted", "root": "packs/", "kind": "ui",
                                      "only": r"^openkit-(.*icons.*/icons|ui-.*)/.*\.png$", "skip": r"sheet", "tags": "outlined cartoon icon"},
    "GrokCodeReliant/OpenKit#tiles": {"about": openkit_about, "title": "OpenKit tiles", "author": "GrokCodeReliant", "made": "AI", "look": "painted", "view": "topdown", "root": "packs/", "kind": "tileset",
                                      "only": r"^openkit-tiles-.*\.png$", "skip": r"sheet", "tags": "tile"},
    "SpriteCook/spritecook-free-game-assets": {"title": "SpriteCook", "author": "SpriteCook", "made": "AI", "root": "examples/", "named_by": "folder", "words": lambda repo, ref: SPELLS,
                                               "skip": r"\.webp$|^(detailed-splash-art|logo-names-art|pixel-art-characters)/|monster_hunter", "tags": "fantasy game"},
    "SabrinaBedjera/sticker-library": {"title": "Sticker Library", "author": "Sabrina Bedjera", "made": "AI", "root": "sprites/", "words": sticker_words, "tags": "sticker"},
    # Looked at on 2026-12-29. Its license leaves out the name and character of the makers' own app; neither is in this folder.
    # The license file also names a font under another license, which is left out, so only its sentence about the pictures counts.
    "Happyazondekon/kids-game-ui": KIDS_UI | {"title": "Kids Game UI", "skip": r"^(icons|map)/"},
    "Happyazondekon/kids-game-ui#icons": KIDS_UI | {"title": "Kids Game UI icons", "kind": "ui", "skip": r"^(?!(icons|map)/)"},
    **HOAKIT,
    "tuki0918/clay-icons": {"title": "Clay Icons", "author": "tuki0918", "made": "AI", "words": clay_words, "root": "icons/", "kind": "ui", "look": "painted", "tags": "clay 3d icon soft"},
    "oreo-design/human-avatar": {"title": "Human Avatars", "author": "Oreo Design", "made": "AI", "root": "avatars/512/", "only": r"\.webp$", "look": "realistic", "view": "front", "words": avatar_words,
                                 "tags": "portrait person face avatar character npc photo"},
    "spriteai-org/free-cc0-pixel-game-kits": {"title": "SpriteAI kits", "author": "SpriteAI", "made": "AI", "look": "pixel", "root": "kits/", "named_by": "folder",
                                              "skip": r"/(engines|godot-4-template|previews)/|(^|/)_|preview", "tags": "kit"},
    "zuujis-cc0/free-game-assets-sounds": ZUUJIS | {"title": "Zuujis Sounds", "tags": "laser explosion arcade space sound effect"},
    # Looked at on 2026-12-21. Left out: gophers (their design asks for credit), Minecraft look-alikes, repos with only Blender or voxel files, repos that keep their files in Git LFS, and collections of other people's work.
    "ToxSam/cc0-models-Polygonal-Mind": {"title": "Polygonal Mind worlds", "author": "Polygonal Mind (glb by ToxSam)", "look": "lowpoly", "view": "3d",
                                         "only": r"^projects/.*(\.glb|_thumbnail\.png)$", "tags": "medieval fair egypt tomb tower neon vaporwave garden museum christmas prop building"},
    "RPicster/Godot-particle-and-vfx-textures": {"title": "Particle and VFX Textures", "author": "Raffaele Picca", "kind": "effect", "only": r"^textures/(1024|particle_examples)/[^/]+\.png$",
                                                 "tags": "particle light flare spotlight glow smoke spark"},
    "sgossner/VCSL": {"title": "Versilian Community Sample Library", "author": "Versilian Studios", "only": r"\.wav$", "tags": "instrument note piano harp organ drum bell flute horn sample"},
    "amini-allight/backrooms-textures": {"title": "Backrooms Textures", "author": "Amini Allight", "look": "realistic", "view": "3d", "kind": "texture", "only": r"^img/",
                                         "tags": "backrooms office wall carpet ceiling horror"},
    "Nolram12345/DevTextures": {"title": "Dev Textures", "author": "Nolram12345", "view": "3d", "kind": "texture", "only": r"^(Grid|Surface Imperfections)/.*\.png$",
                                "tags": "prototype grid checker dev placeholder scratches smudges"},
    "kaplayjs/crew": {"title": "KAPLAY Crew", "author": "KAPLAY", "look": "pixel", "only": r"^packs/(KAWorld|Icons)/.*\.(png|ttf)$", "skip": r"-o\.png$", "tags": "cartoon character item food icon cute"},
    "PanderMusubi/sound-effects-library-weapons": {"title": "Weapon Sounds", "author": "PanderMusubi", "root": "samples/", "only": r"\.ogg$", "tags": "weapon sword gun medieval sound effect"},
    "meritite-union/input-prompts": {"title": "Input Prompts", "author": "The Meritite Union", "kind": "ui", "only": r"^svg/", "tags": "button key keyboard mouse controller gamepad xbox ps playstation ns switch prompt icon"},
    "loochlabs/vector_art": {"title": "Looch Labs game art", "author": "Looch Labs", "look": "painted", "view": "side", "only": r"\.png$", "tags": "animation frame monster boss environment effect"},
    "tarrend/Simple-Space-Assets": {"title": "Simple Space Assets", "author": "Tarrend", "look": "pixel", "only": r"^Assets/", "tags": "space ship planet ufo bullet arcade shooter"},
    "DJKuhleb/LowPolyModels": {"title": "LowPolix", "author": "DJKuhleb", "look": "lowpoly", "view": "3d", "only": r"\.fbx$", "tags": "scifi panel floor computer terminal house window modular"},
    "andreaabellera/CC-Assets-and-Sprite-Packs#Farmony-Asset-Pack": {"title": "Farmony", "author": "Andrea Abellera", "look": "pixel", "root": "Farmony-Asset-Pack/", "license_file": "Farmony-Asset-Pack/LICENSE",
                                                                     "tags": "farm plant crop character item fence"},
    "andreaabellera/CC-Assets-and-Sprite-Packs#Recollection-Day-Asset-Pack": {
        "title": "Recollection Day", "author": "Andrea Abellera", "look": "painted", "root": "Recollection-Day-Asset-Pack/", "license_file": "Recollection-Day-Asset-Pack/LICENSE", "tags": "cave player room adventure"},
    "Calinou/quakeworld-simple-items": {"title": "Simple Item Icons", "author": "Hugo Locurcio", "kind": "ui", "only": r"\.svg$", "tags": "shooter pickup armor health ammo weapon icon"},
    "dphfox/Accessible-Textures": {"title": "Accessible Textures", "author": "dphfox", "kind": "texture", "only": r"^textures/.*\.png$", "tags": "pattern stripes dots color blind"},
    "ace-dent/8x8.me": {"title": "8x8 Patterns", "author": "Andrew C.E. Dent", "look": "pixel", "kind": "texture", "only": r"^\d\d-[^/]+/png/", "tags": "pattern fill tile 1-bit black white retro 8px"},
    "linea-io/Linea-Iconset": {"title": "Linea", "author": "Dario Ferrando", "kind": "ui", "only": r"/_SVG/.*\.svg$", "tags": "icon outline line weather music arrow software shop"},
    "paomedia/small-n-flat": {"title": "Small-n-flat", "author": "Paomedia", "kind": "ui", "only": r"^svg/", "tags": "icon flat colored"},
    "foxssake/plenticons": {"title": "Plenticons", "author": "Fox's Sake Studio", "kind": "ui", "only": r"^icons/.*\.svg$", "tags": "icon godot node creature shape"},
    "adafruit/Adafruit-Sound-Samples": {"title": "Adafruit Sound Samples", "author": "Adafruit and freesound.org makers", "license_file": "README.md", "tags": "drum loop bass ambient machine sound effect"},
    "PurpBatBoi/N64-Styled-Texture-Repository": {"title": "N64-Styled Textures", "author": "PurpBatBoi", "look": "lowpoly", "view": "3d", "kind": "texture", "only": r"\.png$",
                                                 "tags": "n64 retro low resolution wall floor water fence decal"},
    "GDQuest/game-sprites": {"title": "GDQuest Game Sprites", "author": "GDQuest", "license_file": "README.md", "only": r"\.(svg|png)$", "skip": r"(^|/)icon[^/]*$|^godot_theme/theme/icons/|logo", "tags": "prototype character weapon grid button panel"},
    "rostock/3DModels": {"title": "Rostock street furniture", "author": "City of Rostock", "look": "realistic", "view": "3d", "only": r"\.glb$",
                         "tags": "germany road traffic sign verkehrszeichen light ampel street lamp beleuchtung billboard city"},
    "avreference/terrabandiere": {"title": "Terrabandiere", "author": "avreference", "look": "pixel", "kind": "ui", "only": r"\.png$", "skip": r"-iso/", "tags": "flag country state pixel"},
    "stebrech/MiniFlatFlags": {"title": "Mini Flat Flags", "author": "stebrech", "kind": "ui", "only": r"^SVG/", "tags": "flag country europe icon"},
    "redien/The-Open-Bundle-Sprite-Sheets": {"title": "The Open Bundle sheets", "author": "The Open Bundle artists", "only": r"^output/.*\.(png|json)$", "tags": "sprite sheet tower defense enemy explosion spark item"},
    "MckAudio/MckSamplePacks": {"title": "Mck Drum Machines", "author": "MckAudio", "only": r"\.wav$", "tags": "drum kick snare hat clap percussion sample"},
    "Yale-OMI/sample-pack-vol-1": {"title": "OMI Sample Pack", "author": "Yale Open Music Initiative", "only": r"\.wav$", "tags": "drum loop bass synth riser laser sample"},
    "quedayone/Bontempi-X201": {"title": "Bontempi X201 Keyboard", "author": "quedayone", "root": "samples/", "only": r"\.wav$", "tags": "keyboard organ piano strings note toy sample"},
    "Icosahunter/balmy-icon-set": {"title": "Balmy", "author": "Icosahunter", "kind": "ui", "only": r"^src/.*\.svg$", "tags": "icon pastel folder app"},
    "sevmeyer/mno16": {"title": "Mno16", "author": "Severin Meyer", "look": "pixel", "only": r"\.ttf$", "tags": "font pixel monospace"},
    "froyotam/Fantasma": {"title": "Fantasma", "author": "Froyo Tam", "only": r"\.(ttf|otf)$", "tags": "font display fantasy"},
    "Marcogouv/Diamond-Grotesk-Typeface": {"title": "Diamond Grotesk", "author": "Beatriz Lima, Marco Antunes and others", "only": r"\.(ttf|otf)$", "tags": "font sans grotesk"},
    "thevangelist/tie": {"title": "Tie", "author": "thevangelist", "only": r"\.(ttf|otf)$", "tags": "font finnish road traffic sign"},
    "Battleroid/deflect-font": {"title": "Deflect", "author": "Battleroid", "only": r"\.(ttf|otf)$", "tags": "font stencil military vehicle"},
    "plodger/technical-ev": {"title": "Technical EV", "author": "plodger", "only": r"\.(ttf|otf)$", "tags": "font technical drawing blueprint"},
    "ryo-a/TRTA-Numbers-Font": {"title": "TRTA Numbers", "author": "Ryo Ando", "only": r"\.(ttf|otf)$", "tags": "font number subway tokyo"},
    "ryo-a/Open-Runway-Fonts": {"title": "Open Runway", "author": "Ryo Ando", "only": r"\.(ttf|otf)$", "tags": "font runway taxiway airport"},
    "szabadkai/c64-keyboard-font": {"title": "C64 Keyboard", "author": "szabadkai", "only": r"^fonts/.*\.(ttf|otf)$", "tags": "font commodore retro keycap"},
}


def github(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, encoding="utf-8", timeout=60).stdout)


def useful(pack, path, tree=()):
    """Files the tool can need: the pack's art, what belongs to it, and every text that can name a license.
    A .txt is frame data only beside a picture of the same name, like spritesheet.txt beside spritesheet.png. tree: every path, in lower case."""
    if path in (pack.get("license_file"), pack.get("picture")) or pack.get("pictures") and path.startswith(pack["pictures"]) or path.startswith(pack["root"]) and sources.license_files([path]):
        return True
    stem, _, ends = path.rpartition(".")
    ends = ends.lower()
    if ends == "txt" and not any(f"{stem}.{e}".lower() in tree for e in IMAGE_EXT):
        return False
    return (path.startswith(pack["root"]) and ends in (*MODEL_EXT, *IMAGE_EXT, *AUDIO_EXT, *DATA_EXT, "ttf", "otf", "bin", "mtl")
            and sources.chosen(pack, path.removeprefix(pack["root"])))


def opengameart(pool):
    """Titles and authors of the entries the mirror really holds, how many files each has and how many of them are fonts. Its plan also lists entries it has yet to copy."""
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

    def files_in(repo):
        """{entry: its files} of one repo, from the list the mirror keeps"""
        with urllib.request.urlopen(f"{raw}/opengameart-{repo}/HEAD/MANIFEST.tsv", timeout=60) as r:
            rows = r.read().decode("utf-8").splitlines()[1:]
        got = {}
        for path in (row.split("\t")[0] for row in rows):
            entry, _, rest = path.partition("/")
            got.setdefault(entry, []).append(rest)
        return got
    repos = sorted({row[0] for row in out.values()})
    files = dict(zip(repos, pool.map(files_in, repos), strict=True))
    empty = []
    for i, row in list(out.items()):
        usable = [kind for kind, _ in sources.index_files(files[row[0]].get(i, [])).values()]
        row += [len(usable), usable.count("font")]
        if not usable:
            empty.append(i)
            del out[i]
    write_lines("opengameart-index.json", out)
    print(f"OpenGameArt mirror: {len(out):,} of {len(plan['assets']):,} entries; {len(empty)} more hold no file a game can use")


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


def khronos(ref, pool):
    """One pack per model: each has its own makers and license in its metadata.json. Only models with a GLB whose parts are all under the same free license;
    that leaves out the ones that carry a company's logo."""
    def read(path):
        with urllib.request.urlopen(f"https://raw.githubusercontent.com/{KHRONOS}/{ref}/Models/{path}", timeout=30) as r:
            return r.read().decode("utf-8")

    def one(m):
        if "glTF-Binary" not in m["variants"]:
            return None
        try:
            text = read(f"{urllib.parse.quote(m['name'])}/metadata.json")
        except urllib.error.HTTPError:
            return None
        legal, got = json.loads(text)["legal"], licenses.classify(text)
        if not (got["license"] or got["credit"]) or len({part["license"] for part in legal}) != 1:
            return None
        return {"id": f"khronos/{m['name'].replace(' ', '')}", "source": "khronos", "title": m["label"], "author": ", ".join(dict.fromkeys(part["artist"] or part["owner"] for part in legal)),
                "repo": KHRONOS, "ref": ref, "root": f"Models/{m['name']}/glTF-Binary/", "license_file": f"Models/{m['name']}/metadata.json",
                "page": f"https://github.com/{KHRONOS}/tree/main/Models/{urllib.parse.quote(m['name'])}", "look": "", "view": "3d", "tile_px": 0,
                "tags": f"{m['label']} gltf sample", "picture": f"Models/{m['name']}/{m['screenshot']}"} | ({"credit": got["credit"]} if got["credit"] else {})
    return [p for p in pool.map(one, json.loads(read("model-index.json"))) if p]


SUPERRARE_KIND = {"Tilesets and backgrounds": "tileset", "Icons and interface": "ui", "Textures and skies": "texture", "Effects": "effect", "Sounds and voices": ""}
# What the catalog there can't say: the view, a tile's size, a kind that differs, and files that are the same art at another size.
SUPERRARE_MORE = {
    "0x72__microfantasy": {"view": "side", "tile_px": 16, "frames": True}, "alexkovacsart__free-pixel-art-foods": {"tile_px": 16},
    "ansimuz__cyberpunk-street-environment": {"view": "side", "kind": "background"}, "arks__dungeon-platform-tileset": {"view": "side", "tile_px": 12, "skip": r"_s=2\.png$"},
    "bakudas__generic-run-n-gun": {"view": "side"}, "cicifyre__free-catgirl-fighting-voice-pack": {"kind": "voice"}, "crusenho__icons-essential-pack-free-icons": {"look": "pixel", "tile_px": 16},
    "eliseastoria__vn-fem-voice-pack": {"kind": "voice"}, "finalbossblues__openrtp-tiles": {"view": "topdown", "tile_px": 16},
    **{f"foozlecc__{name}": {"view": "topdown"} for name in ("void-fleet-pack-1", "void-fleet-pack-2", "void-fleet-pack-3", "void-main-ship")},
    "franuka__rpg-townsfolk-pack": {"view": "topdown", "tile_px": 16, "skip": r"^2x/"}, "ghostpixxells__pixelfood": {"tile_px": 32},
    "gimicko__pixel-patterns": {"look": "pixel"}, "grafxkid__seasonal-tilesets": {"view": "side", "tile_px": 16}, "grafxkid__sprite-pack-7": {"view": "side"},
    "henrysoftware__pixel-food": {"tile_px": 16}, "hormelz__8-directional-knight": {"view": "isometric"}, "immortal-burrito__blood-demons": {"view": "side"},
    "joszs__medieval-item-pack": {"look": "painted"}, "kalponic-studio__free-stylized-sprite-vfx": {"look": "painted", "frames": True},
    "kevins-moms-house__four-seasons-platformer-tileset": {"view": "side", "tile_px": 16},
    "limezu__serenevillagerevamped": {"view": "topdown", "tile_px": 16, "skip": r"(32x32|48x48)\.png$|^RPG_MAKER"},
    "luizmelo__evil-wizard-2": {"view": "side"}, "luizmelo__medieval-warrior-pack": {"view": "side"}, "luizmelo__pet-cat-pack": {"view": "side"}, "luizmelo__wizard-pack": {"view": "side"},
    "markgosbell__70-free-flat-greyscale-dungeon-assets": {"view": "topdown", "tile_px": 70}, "mattwalkden__free-robot-warfare-pack": {"look": "pixel", "view": "topdown", "tile_px": 16},
    "merchant-shade__16x16-mixed-rpg-icons": {"tile_px": 16}, "merchant-shade__16x16-puny-characters": {"view": "topdown", "tile_px": 16},
    "merchant-shade__16x16-puny-world": {"view": "topdown", "tile_px": 16}, "n0ssyndrome__rpg-voice-pack": {"kind": "voice"}, "octoshrimpy__miniworld-plus": {"view": "topdown", "tile_px": 16},
    "poohcom1__soldier-girl-sprite-pack": {"view": "side", "frames": True}, "rapidpunches__freshwater": {"view": "side"}, "shikashipx__shikashis-fantasy-icons-pack": {"look": "pixel", "tile_px": 32},
    "voxelcorelab__watercolor-terrain-textures": {"look": "painted"},
}
# Packs whose models are clearly not in metres (looked at December 2026): people of 0.3, cars of 19.
SUPERRARE_ODD_SIZE = {"ahmedamirdev__amir-low-poly-modular-characters", "papptimus__hovercars", "hauntedgato__lo-fi-burger-menu-tray-asset-pack", "kkryy__retro-interior-pack",
                      "godgoldfear__low-poly-gems-pack-2", "styloo__dungeon-asset-pack", "verzatiledev__assault-rifle"}


def superrare(ref):
    """One pack per folder of the repo's packs/, with what its catalog.json knows about each file: how big a model is, its clips, how long a sound is."""
    with urllib.request.urlopen(f"https://raw.githubusercontent.com/{SUPERRARE}/{ref}/catalog.json", timeout=30) as r:
        rows = json.load(r)["packs"]
    if unknown := (set(SUPERRARE_MORE) | SUPERRARE_ODD_SIZE) - {row["id"] for row in rows}:
        raise SystemExit(f"not in {SUPERRARE}: {unknown}")
    packs = []
    for row in rows:
        models_only, tags = row["kind"] == "3D models", set(row["tags"])
        p = {"id": f"superrare/{row['id']}", "source": "superrare", "title": row["title"], "author": row["maker"], "repo": SUPERRARE, "ref": ref, "root": f"packs/{row['id']}/",
             "license_file": f"packs/{row['id']}/LICENSE.txt", "page": row["page"], "look": "lowpoly" if models_only else "pixel" if "pixel-art" in tags else "", "view": "3d" if models_only else "", "tile_px": 0,
             "tags": " ".join([*row["tags"], row["about"]]), "skip": r"^pack\.json$|^from the maker/"}
        more = dict(SUPERRARE_MORE.get(row["id"], {}))
        if skip := more.pop("skip", ""):
            p["skip"] += f"|{skip}"
        if kind := SUPERRARE_KIND.get(row["kind"]):
            p["kind"] = kind
        if row["license"] != "CC0":
            p["credit"] = "CC-BY-4.0"
        if "no generative ai" not in row["ai"].lower():
            p["made"] = "AI"
        p |= more
        models, facts = {}, {}
        paths = [f for f in row["files"] if sources.chosen(p, f)]
        for key, (_, files) in sources.index_files(paths).items():
            got = [row["files"][f] for f in files.values()]
            odd = ""
            if solid := next((g for g in got if g.get("box")), None):
                size = [round(b - a, 3) for a, b in zip(*solid["box"])]
                real = row["id"] not in SUPERRARE_ODD_SIZE
                odd = "" if real else f"not in real size, {size[1]:.3g} high in the file: scale it"
                models[key] = [solid["triangles"], size if real else []]
            clips, bones = next((g["clips"] for g in got if g.get("clips")), []), any(g.get("bones") for g in got)
            seconds = next((g["seconds"] for g in got if g.get("seconds")), 0)
            said = [odd, f"rigged, clips: {', '.join(clips)}" if clips and bones else f"clips: {', '.join(clips)}" if clips else "rigged" if bones else "", f"{seconds:g} s" if seconds else ""]
            if any(said):
                facts[key] = ", ".join(filter(None, said))
        packs.append(p | ({"models": models} if models else {}) | ({"facts": facts} if facts else {}))
    return packs


def whole_tree(repo, ref):
    """-> {path: git sha} of every file. Of a big repo GitHub cuts the list off, so that one is read folder by folder."""
    got = github(f"repos/{repo}/git/trees/{ref}?recursive=1")
    if not got["truncated"]:
        return {f["path"]: f["sha"] for f in got["tree"] if f["type"] == "blob"}
    files = {}
    for f in github(f"repos/{repo}/git/trees/{ref}")["tree"]:
        if f["type"] == "blob":
            files[f["path"]] = f["sha"]
        elif f["type"] == "tree":
            files |= {f"{f['path']}/{p}": sha for p, sha in whole_tree(repo, f["sha"]).items()}
    return files


def write_lines(name, data):
    """One entry per line, so a change shows up as a readable diff."""
    def lines(d):
        return "{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {lines(v) if isinstance(v, dict) else json.dumps(v, ensure_ascii=False)}"
                                 for k, v in sorted(d.items())) + "\n}"
    (OUT / name).write_text(lines(data) + "\n", encoding="utf-8", newline="\n")


def head(repo):
    return github(f"repos/{repo}/commits/HEAD")["sha"]


def collections():
    """The packs of the sources with a repo of their own."""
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
    return packs


def told(about, repo, ref):
    """What the repo says about the files the pack shows: {"words": {file: words}, "about": {file: sentences}, "facts": {file: facts}}"""
    return {k: {f: said for f, said in about[k](repo, ref).items() if said and sources.chosen(about, f)} for k in TOLD if k in about}


def words_again():
    """Only what the repos say about each file, for the files a search shows"""
    packs = json.loads((OUT / "packs.json").read_text(encoding="utf-8"))
    for p in packs:
        about = REPOS.get(p["id"].removeprefix("github/")) or REPOS.get(re.sub(r"^([^/]+/[^/]+)/", r"\1#", p["id"].removeprefix("github/"))) or {}
        p |= told(about, p["repo"], p["ref"])
        if any(k in about for k in TOLD):
            print(p["id"], {k: len(p[k]) for k in TOLD if k in about})
    write_packs(packs)


def write_packs(packs):
    (OUT / "packs.json").write_text(json.dumps(packs, indent=1) + "\n", encoding="utf-8", newline="\n")


def main():
    if "--words" in sys.argv:
        return words_again()
    new = "--new" in sys.argv
    kept = json.loads((OUT / "packs.json").read_text(encoding="utf-8")) if new else []
    have = {p["id"] for p in kept}

    def repo_pack(item):
        key, about = item
        repo = key.partition("#")[0]  # "repo#folder": one of several packs in a repo
        ref = about.get("ref") or head(repo)
        about = about | told(about, repo, ref) | ({"models": about["models"](repo, ref)} if "models" in about else {})
        files = [f["path"] for f in github(f"repos/{repo}/git/trees/{ref}")["tree"]]
        license_file = next((f for f in files if re.fullmatch(r"(licen[cs]e|copying)(\.\w+)?", f, re.I)), "")
        return {"id": f"github/{key.replace('#', '/')}", "source": "github", "author": repo.split("/")[0], "repo": repo, "ref": ref, "root": "", "license_file": license_file,
                "page": f"https://github.com/{repo}", "look": "", "view": "", "tile_px": 0} | about

    def tree(repo_ref):
        return "{}@{}".format(*repo_ref), whole_tree(*repo_ref)

    with ThreadPoolExecutor(8) as pool:
        if not new:
            opengameart(pool)
        packs = [] if new else collections()
        packs += [p for p in khronos(head(KHRONOS), pool) + superrare(head(SUPERRARE)) if p["id"] not in have]
        packs += pool.map(repo_pack, [(k, about) for k, about in REPOS.items() if f"github/{k.replace('#', '/')}" not in have])
        trees = dict(pool.map(tree, sorted({(p["repo"], p["ref"]) for p in packs})))
    index = json.loads((OUT / "packs-index.json").read_text(encoding="utf-8")) if new else {}
    for p in packs:
        key = f"{p['repo']}@{p['ref']}"
        lower = {f.lower() for f in trees[key]}
        mine = {f: sha for f, sha in trees[key].items() if useful(p, f, lower)}
        if p.get("once"):  # its makers kept work copies of the same file
            mine = {f: sha for sha, f in {sha: f for f, sha in sorted(mine.items(), key=lambda x: (-len(x[0]), x[0]))}.items()}
        index.setdefault(key, {}).update(mine)
    write_packs(kept + packs)
    write_lines("packs-index.json", index)
    print(f"{len(kept + packs)} packs, {len(packs)} written now, {sum(map(len, index.values())):,} files")


if __name__ == "__main__":
    main()
