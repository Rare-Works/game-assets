"""Real sources, through a real MCP client over stdio, the way Claude and Codex use it. Run: uv run pytest -m live -n 4"""
import asyncio
import json
import struct
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from game_assets import AssetError, choices, glb, licenses, project, server, sources

pytestmark = pytest.mark.live
REPO = Path(__file__).resolve().parent.parent


def session(steps):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["server.py"], cwd=str(REPO))
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            hello = await s.initialize()

            async def call(tool, **args):
                got = await s.call_tool(tool, args)
                text = "\n".join(c.text for c in got.content if c.type == "text")
                return text, [c for c in got.content if c.type == "image"], got
            await steps(call, s, hello)
    asyncio.run(run())


@pytest.fixture
def game(tmp_path):
    project.set_style(tmp_path, {"look": "lowpoly", "view": "3d", "engine": "web"})
    return tmp_path


def glb_ok(path):
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + size])
    assert data[:4] == b"glTF" and doc["meshes"] and not any("uri" in x for x in doc.get("images", []) + doc["buffers"])


def test_protocol(game):
    async def steps(call, s, hello):
        assert "placeholders" in hello.instructions
        tools = {t.name for t in (await s.list_tools()).tools}
        assert tools == {"asset_search", "asset_choices", "asset_label", "asset_preview", "project_style", "asset_place", "asset_lod", "asset_atlas", "asset_finalize", "asset_remove", "asset_restore", "scene_look", "scene_add", "scene_change", "asset_audit", "asset_sources", "library_note",
                         "style_option", "user_tastes", "source_add"}
        text, _, _ = await call("asset_search", query="barrel", kind="model", project=str(game), limit=10)
        assert "lowpoly" in text and "polyhaven:" not in text  # realistic ones sort after the low-poly ones
        text, images, _ = await call("asset_preview", ids=["superpowers/ninja-adventure:background-elements/tileset.png", "ambientcg:Grass005"])
        assert len(images) == 1 and "no preview" not in text
        text, _, got = await call("asset_place", project=str(game), asset_id="nope:1", slot="x")
        assert got.is_error and "Unknown asset id" in text
    session(steps)


@pytest.mark.parametrize("asset_id, files", [
    ("polyhaven:wooden_barrels_01", ["models/x.glb"]),
    ("polyhaven:mossy_stone_wall", ["textures/x/ao.jpg", "textures/x/color.jpg", "textures/x/height.jpg", "textures/x/normal.jpg", "textures/x/roughness.jpg"]),
    ("polyhaven:kloofendal_48d_partly_cloudy_puresky", ["hdris/x.hdr"]),
    ("ambientcg:Grass005", ["textures/x/ao.jpg", "textures/x/color.jpg", "textures/x/height.jpg", "textures/x/normal.jpg", "textures/x/roughness.jpg"]),
    ("quaternius/medieval_village_pack:House_1", ["models/x.glb"]),
    ("polypizza:y4wdQpg767", ["models/x.glb"]),
    ("kaykit/medieval-hexagon-pack:addons/kaykit_medieval_hexagon_pack/Assets/buildings/blue/building_castle_blue", ["models/x.glb"]),
    ("kaykit/dungeon-remastered:addons/kaykit_dungeon_remastered/Assets/barrel_large", ["models/x.glb"]),
    ("superpowers/medieval-fantasy:background-elements/0-tileset.png", ["tilesets/x.png"]),
    ("openassets:casual-models/fox", ["models/x.glb"]),
    ("openassets:fantasy-sprites/frost-stag", ["sprites/x.png"]),
    ("mint:alder-tree", ["models/x.glb"]),
    ("avatars:27ccb24c-1fa1-4931-afed-e182b062c950", ["models/x.glb"]),
    ("smithsonian:nmah_1318649", ["models/x.glb"]),
    ("github/open-duelyst/duelyst:units/boss_andromeda.png", ["sprites/x/sprite.plist", "sprites/x/sprite.png"]),
    ("github/Nieobie/game-icon-pack:svg/no-padding/1-game/heart.svg", ["ui/x.svg"]),
    ("github/wwwriks/wrad-arms:arms", ["models/x.glb"]),
    ("opengameart:mech-stomp-step-sound", ["audio/x.wav"]),
    ("opengameart:pixel-frog-1616", ["sprites/x.png"]),
    ("opengameart:shattering-boulder", ["sprites/x/sheet.json", "sprites/x/sheet.png"]),
    ("opengameart:tiny-town:kenney_tiny-town/Tilemap/tilemap_packed.png", ["tilesets/x.png"]),
    ("github/psy88620/game-assets/effects:fireball/fireball_1.png", ["effects/x.png"]),
    ("github/GrokCodeReliant/OpenKit:openkit-sprites-creatures-b1/sprites/sprite-bat.png", ["sprites/x.png"]),
    ("github/SpriteCook/spritecook-free-game-assets:pixel-art-cute-penguin/walk_sheet.png", ["sprites/x.png"]),
    ("github/zuujis-cc0/free-game-assets-effects:elements/ember_whirl/spritesheet.png", ["effects/x/sprite.png", "effects/x/sprite.txt"]),
])
def test_place(game, asset_id, files):
    placed, *_ = project.place(game, asset_id, "x")
    assert sorted(placed) == [f"public/assets/{f}" for f in files]
    for f in placed:
        if f.endswith(".glb"):
            glb_ok(game / f)
    assert project.audit(game)[1] == []


def test_poly_pizza_cc_by_only_with_credit(game):
    with pytest.raises(AssetError, match="asks only for credit"):
        project.place(game, "polypizza:4qjS9tFhsJg", "x")
    assert not (game / "public").exists()
    project.set_style(game, {"credit": True})
    placed, *_ = project.place(game, "polypizza:4qjS9tFhsJg", "x")
    glb_ok(game / placed[0])
    entry = project.load(game)["assets"]["x"]
    assert entry["license"] == "CC-BY-3.0" and entry["credit"].endswith("CC BY 3.0: https://creativecommons.org/licenses/by/3.0/")
    assert project.audit(game)[1] == []


def test_poly_pizza_finds_cc_by_too():
    found = sources.SOURCES["polypizza"].search("tree", "")
    assert {a.credit for a in found} == {"", "CC-BY-3.0"} and len(found) > 32  # the second request, for the CC0 ones alone


@pytest.mark.parametrize("name", ["quaternius", "kaykit", "superpowers", "github"])
def test_every_pack_still_has_its_license(name):
    source = sources.SOURCES[name]

    def check(p):
        return p, source.check_license(source._asset(p, next(iter(source.index(p)))))
    with ThreadPoolExecutor(8) as pool:
        assert [(p["id"], got) for p, got in pool.map(check, source._bundled) if (got["license"], got["credit"]) != ((None, p["credit"]) if p.get("credit") else ("CC0-1.0", None))] == []


def test_opengameart_pack(game):
    async def steps(call, s, hello):
        text, _, _ = await call("asset_search", query="tiny town", kind="tileset", source="opengameart")
        assert next(line for line in text.splitlines() if line.startswith("opengameart:")) == "opengameart:tiny-town"
        text, images, _ = await call("asset_preview", ids=["opengameart:tiny-town", "opengameart:tiny-town:kenney_tiny-town/Tilemap/tilemap_packed.png"])
        assert images and "no preview" not in text, text
        text, _, got = await call("asset_place", project=str(game), asset_id="opengameart:tiny-town", slot="x")
        assert got.is_error and "is a pack" in text
    session(steps)


def test_models_render(game):
    async def steps(call, s, hello):
        text, images, _ = await call("asset_preview", ids=["quaternius/animals_pack:Fox", "superpowers/3d-warriors:bodies/1/model"])
        assert images and "no preview" not in text, text
    session(steps)


FLAT = ("sprite", "tileset", "background")


@pytest.mark.parametrize("where, word", [(where, word) for where, words in choices.THEMES.items() for word in words])
def test_a_listed_theme_finds_a_lot(where, word):
    # What everyone gets: no API key, and not the sites that this many searches in a row would be too much for
    # (the Smithsonian allows about 30 an hour, Icosa answers "too many requests", and the Met blocks the computer).
    found = [a for name, s in sources.SOURCES.items() if name not in ("polypizza", "smithsonian", "icosa", "themet", "library") for a in s.search(word, "")
             if a.score >= 1 and (a.made != "AI" or "AI-made" in where)]
    for label, kinds in (("2D", FLAT), ("3D", ("model",))):
        if label in where:
            packs = Counter(a.pack or a.id for a in found if a.kind in kinds)
            assert sum(min(n, 10) for n in packs.values()) >= 30, (word, label)  # one pack tagged with the word is not "a lot"


def test_opengameart_by_picture_and_pack_from_hugging_face(game):
    project.set_style(game, {"credit": True})
    placed, *_ = project.place(game, "opengameart_by:12-pixel-art-asteroids:asteroids_8.png", "rocks")
    assert (game / placed[0]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    entry = project.load(game)["assets"]["rocks"]
    assert entry["license"] in licenses.CREDIT
    assert entry["credit"].startswith('"12 Pixel Art Asteroids" by ')
    inside = sources.SOURCES["opengameart_by"].in_pack("3d-industrial-warehouse")
    assert any(a.kind == "model" for a in inside)


def test_godot_store_takes_one_model_out_of_a_pack(game):
    placed, *_ = project.place(game, "godotstore:kyle-fuji/kyles-rock-pack:Kyle Fuji/Models/boulder_1_bl", "rock")
    assert (game / placed[0]).read_bytes()[:4] == b"glTF" and project.load(game)["assets"]["rock"]["license"] == "CC0-1.0"


def test_game_icons_credit_and_cc0(game):
    with pytest.raises(AssetError, match="asks only for credit"):
        project.place(game, "gameicons/lorc:crossed-swords.svg", "swords")
    project.place(game, "gameicons/zeromancer:" + next(a.id.split(":", 1)[1] for a in sources.SOURCES["gameicons"].in_pack("gameicons/zeromancer")), "cc0")
    assert project.load(game)["assets"]["cc0"]["license"] == "CC0-1.0"
    project.set_style(game, {"credit": True})
    placed, *_ = project.place(game, "gameicons/lorc:crossed-swords.svg", "swords")
    assert (game / placed[0]).read_bytes().lstrip().startswith(b"<svg")
    assert project.load(game)["assets"]["swords"]["credit"].startswith('"game-icons.net icons by Lorc" by Lorc (https://game-icons.net), CC BY 3.0')


def test_effects_are_their_own_kind():
    found = server.asset_search("explosion", kind="effect", limit=80)
    assert int(found.split()[0]) >= 30 and "opengameart:" in found
    assert "zuujis" in server.asset_search("explosion", kind="effect", source="github", limit=80)
    assert "effect (" not in server.asset_search("veneer", kind="texture", source="polyhaven")


def test_voices_are_their_own_kind():
    found = server.asset_search("", kind="voice", limit=80)
    assert int(found.split()[0]) >= 30 and "voice (audio)" in found


def test_animations_by_clip_and_the_skeleton_they_fit(game):
    found = server.asset_search("jump", kind="animation", limit=20)
    assert "Universal Animation Library 2" in found and "clips for 'jump'" in found
    ual2 = "opengameart:universal-animation-library-2:universal_animation_library_2standard/Universal Animation Library 2 [Standard]/"
    project.place(game, ual2 + "Female Mannequin/Unreal-Godot/Mannequin_F", "mannequin")
    project.place(game, ual2 + "Unreal-Godot/UAL2_Standard", "moves")
    assert project.load(game)["assets"]["moves"]["kind"] == "animation" and project.fits(game, "moves")[-1] == "Placed characters with the same skeleton: mannequin."


def test_kenney_3d_from_hugging_face(game):
    placed, *_ = project.place(game, "kenney3d:castle-kit:tower-square", "tower")
    glb_ok(game / placed[0])
    assert project.load(game)["assets"]["tower"]["license"] == "CC0-1.0"


@pytest.mark.parametrize("source", [s for s in sources.SOURCES.values() if isinstance(s, sources.Hub3D)], ids=lambda s: s.name)
def test_3d_sets_from_hugging_face(source, game):
    project.set_style(game, {"engine": "web", "credit": True})
    asset = source.get(next(iter(source._models())))
    placed, *_ = project.place(game, asset.id, "thing")
    glb_ok(game / placed[0])
    assert project.load(game)["assets"]["thing"]["license"] == (asset.credit or "CC0-1.0") and source.thumb(asset)[:4] == b"RIFF"


def test_cleveland_museum_image(game):
    found = sources.SOURCES["cleveland"].search("castle", "background")
    assert found
    placed, *_ = project.place(game, found[0].id, "painting")
    assert (game / placed[0]).read_bytes()[:3] == b"\xff\xd8\xff"
    assert project.load(game)["assets"]["painting"]["license"] == "CC0-1.0"


def test_gobkit_places_a_character_that_moves(game):  # its models come without a picture of their own
    found = sources.SOURCES["gobkit"].search("knight captain", "model")[0]
    placed, *_ = project.place(game, found.id, "hero")
    assert {"Idle", "Walk", "Attack", "Death"} <= {c[0] for c in glb.motion((game / placed[0]).read_bytes())["clips"]}
    assert project.load(game)["assets"]["hero"]["license"] == "CC0-1.0"


def test_a_still_animal_gets_a_skeleton(game):
    placed, *_ = project.place(game, "mint:belted-galloway-cow", "cow", moves="mesh2motion:animal-moves", clips="Walk, Sleep")
    body = glb.motion((game / placed[0]).read_bytes())
    assert len(body["joints"]) == 20 and {"Walk", "Sleep"} <= {c[0] for c in body["clips"]}


def test_an_animal_gets_the_moves_of_another(game):
    cow = next(a for a in sources.SOURCES["quaternius"].search("cow", "model") if a.title == "Cow")
    placed, *_ = project.place(game, cow.id, "cow", moves="mesh2motion:animal-moves", clips="Sit, Sleep")
    assert {"Sit", "Sleep"} <= {c[0] for c in glb.motion((game / placed[0]).read_bytes())["clips"]}
    placed, *_ = project.place(game, "mesh2motion:t-rex", "t-rex")
    assert "Roar" in {c[0] for c in glb.motion((game / placed[0]).read_bytes())["clips"]} and project.load(game)["assets"]["t-rex"]["license"] == "CC0-1.0"


@pytest.mark.parametrize("name, query, kind", [("3dassets", "barrel", "model"), ("spritefetch", "grass", "tileset"), ("freegame3d", "red brick", "texture"),
                                               ("freegame3d", "gold matcap", "texture"), ("polyfork", "barrel", "model"), ("grab3d", "barrel", "model"),
                                               ("icosa", "barrel", "model"), ("themet", "helmet", "sprite"), ("scenario", "helmet", "model"), ("fsd50k", "thunder", "audio"), ("purplemaple", "boss battle", "audio"), ("freepd", "horror", "audio"), ("lightmaps", "sunset beach", "hdri"), ("pixelgrove", "knight", "sprite"), ("objaverse", "barrel", "model"), ("lazytextures", "wood", "texture"), ("texturecan", "wood", "texture"), ("iconify", "sword", "ui"),
                                               ("khronos", "lamp", "model"), ("cgbookcase", "wet road", "texture"), ("superrare", "barbarian", "sprite"), ("superrare", "sword drawn", "audio"), ("superrare", "tileset seasons grassland", "tileset"), ("github", "bench art", "model"),
                                               ("lowpolyworld", "lighthouse", "model"), ("scandihome", "armchair", "model"), ("sint", "mushroom house", "model"), ("autosprite", "campfire", "sprite"),
                                               ("hoze", "barrel", "model"), ("gameassetsco", "park bench", "model"), ("horrd", "wall hood", "model"), ("github", "asylum ambience horror", "audio"), ("github", "kids balloon bubble", "sprite"), ("github", "kids trophy bubble", "ui")])
def test_open_api_sources(game, name, query, kind):
    project.set_style(game, {"credit": True})
    found = sorted(sources.SOURCES[name].search(query, kind), key=lambda a: -a.score)
    assert found and (kind == "audio" or sources.SOURCES[name].thumb(found[0]))
    placed, *_ = project.place(game, found[0].id, "thing")
    if kind == "model":
        glb_ok(game / placed[0])
    assert project.load(game)["assets"]["thing"]["license"] == (found[0].credit or "CC0-1.0")


def test_a_person_from_our_own_packs_walks_and_its_maker_is_credited(game):
    project.set_style(game, {"credit": True})
    man = "superrare/davidjalbert__low-poly-people:strong-man-a"
    assert "strong-man-a" in str(server.asset_preview([man]))
    placed, *_ = project.place(game, man, "hero", moves="mesh2motion:man", clips="Walk")
    glb_ok(game / placed[0])
    assert glb.motion((game / placed[0]).read_bytes())["clips"] and "David Jalbert" in (game / "ASSET_CREDITS.md").read_text("utf-8")


def test_length_loop_skeleton_and_face_filters_on_the_real_sources():
    for query, asked, has in (("explosion", {"kind": "audio", "max_seconds": 2}, " s"), ("rain", {"kind": "audio", "loop": True, "min_seconds": 5}, " s"),
                              ("wolf", {"skeleton": "animal"}, "HAS the skeleton of an animal"), ("knight", {"skeleton": "person"}, "HAS the skeleton of a person"),
                              ("king", {"moving_face": True}, "HAS a face that can move")):
        said = server.asset_search(query, brief=True, limit=10, **asked)
        assert has in said, (query, said)


@pytest.mark.parametrize(("source", "query"), [("polyhaven", "partly cloudy sky"), ("ambientcg", "sky"), ("lightmaps", "sky")])
def test_a_live_sky_becomes_six_pictures(source, query, tmp_path):
    project.set_style(tmp_path, {"engine": "roblox"})
    files, *_ = project.place(tmp_path, sources.SOURCES[source].search(query, "hdri")[0].id, "sky", "cube")
    assert sorted(Path(f).stem for f in files) == ["SkyboxBk", "SkyboxDn", "SkyboxFt", "SkyboxLf", "SkyboxRt", "SkyboxUp"]


def test_a_still_person_from_a_real_source_learns_to_walk(game):
    assert "gives it one" in server.asset_preview(["mint:cartoon-black-woman-character"])[0]
    said = server.asset_place(str(game), "mint:cartoon-black-woman-character", "woman", moves="mesh2motion:people-locomotion", clips="Walk, Sprint")
    entry = project.load(game)["assets"]["woman"]
    assert entry["clips"] == ["Walk", "Sprint"] and "It had no skeleton, so it got one" in said
    with pytest.raises(AssetError, match="one piece with the base"):
        server.asset_place(str(game), "mint:chibi-goblin", "goblin", moves="mesh2motion:people-locomotion", clips="Walk")


def test_a_real_model_turned_inside_out_is_mended(game):
    placed, *_ = project.place(game, "kenney3d:pirate-kit:barrel", "barrel")
    doc, blob = glb.split((game / placed[0]).read_bytes())
    blob = bytearray(blob)
    for part in (p for mesh in doc["meshes"] for p in mesh["primitives"]):
        corners = doc["accessors"][part["indices"]]
        start, form = doc["bufferViews"][corners["bufferView"]].get("byteOffset", 0) + corners.get("byteOffset", 0), {5121: "B", 5123: "H", 5125: "I"}[corners["componentType"]]
        old = struct.unpack_from(f"<{corners['count']}{form}", blob, start)
        struct.pack_into(f"<{corners['count']}{form}", blob, start, *[n for i in range(0, len(old), 3) for n in (old[i], old[i + 2], old[i + 1])])
    final = game / "final.glb"
    final.write_bytes(glb.rebuilt(doc, bytes(blob)))
    give = {"path": str(final), "author": "Us", "license": "proprietary", "source": "made for this game"}
    assert "point inward" in server.asset_finalize(str(game), "barrel", **give)
    server.asset_finalize(str(game), "barrel", **give, repair=True)
    assert "point inward" not in server.asset_finalize(str(game), "barrel", path=str(game / placed[0]), **{k: v for k, v in give.items() if k != "path"})
