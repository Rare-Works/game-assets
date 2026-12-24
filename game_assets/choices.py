"""What a user can ask for, in words that find something. The README shows the same list; the tests keep the two the same."""

LOOKS = {"pixel": "pixel art", "lowpoly": "simple 3D shapes with flat colors", "realistic": "photo-like models and textures", "painted": "hand-painted or hand-drawn 2D"}
VIEWS = {"3d": "3D games", "topdown": "seen from above", "side": "platformers and side scrollers", "isometric": "from above at an angle", "front": "facing the player"}
KINDS = {"model": "3D models", "texture": "surfaces like wood, stone and grass", "hdri": "skies", "tileset": "tiles for building 2D maps", "sprite": "2D characters, items and props",
         "background": "2D backdrops", "ui": "buttons, icons and panels", "audio": "music and sounds", "font": "fonts",
         "effect": "fire, smoke, sparks and explosions: animated sheets and particles", "voice": "spoken lines, grunts, shouts, taunts and announcers",
         "animation": "clips for 3D characters, like walk, run, jump and attack"}

# Each word found 30 or more results of that sort without an API key, counting 10 at most from one pack (December 2026); tests/test_live.py counts again.
# Art whose maker says it is AI-made counts only in the last group, which has fewer than 30 others.
THEMES = {
    "2D and 3D": ("medieval", "fantasy", "dungeon", "knight", "scifi", "space", "spaceship", "city", "street", "building", "food", "forest", "nature", "tree", "rock",
                  "weapon", "tank", "cartoon", "rpg", "platformer"),
    "2D": ("castle", "village", "desert", "ice", "cave", "water", "robot", "alien", "animal", "monster", "zombie", "dragon", "cute", "shooter"),
    "3D": ("industrial", "furniture", "plant", "flower"),
    "3D, but few that aren't AI-made": ("robot", "animal", "dinosaur", "village", "farm", "winter", "christmas", "office", "school", "kitchen", "train", "boat",
                                        "racing", "sport", "temple", "japanese"),
}
AI_NOTE = "Many 3D results are AI-made, for common things like cars and animals even most of them. They are marked when the maker says so."

PROMPTS = (
    "Find pixel art for a top-down medieval village: a tileset with 16px tiles, some houses and a few characters.",
    "Find low-poly 3D models for a space game: a spaceship, some planets and rocks. Nothing AI-made.",
    "Find realistic textures for a forest floor, a stone wall and tree bark.",
    "Find music and sounds for a fantasy RPG: a town theme, a sword hit and footsteps.",
    "I don't know what look I want. Set up three different ones so I can switch between them in the game.",
)


def text():
    def rows(title, options):
        return [title, *(f"  {word}: {meaning}" for word, meaning in options.items())]
    return "\n".join([*rows("Looks", LOOKS), *rows("Views", VIEWS), *rows("Kinds", KINDS),
                      *rows("Themes that find a lot (other words work too, these are only a start)", {where: ", ".join(words) for where, words in THEMES.items()}),
                      AI_NOTE,
                      "Also: a tile size for pixel art, like 16 or 32 px.",
                      "Only what you want: one look or view, nothing AI-made, or models up to a number of triangles. Art that doesn't say is shown and marked NOT SURE.",
                      "Credit is fine: also art that asks only to be credited (CC-BY, OGA-BY), many more models. The tool writes the credit lines.",
                      "Where they go: look, view, tile size and these filters in project_style for the whole game, or in asset_search for one search; kind in asset_search;\n"
                      "themes are search words.",
                      "Things the user could say", *(f"  {p}" for p in PROMPTS)])


# What a broad word covers, for a search with that word alone. Written as sources.tokens makes them: no plural s.
COVERS = {
    "vehicle": "car, truck, bus, van, motorcycle, tractor, tank",
    "aircraft": "plane, helicopter, jet, airship, drone",
    "watercraft": "boat, ship, raft, canoe, submarine",
    "furniture": "chair, table, bed, sofa, shelf, cabinet, desk",
    "seating": "chair, bench, stool, sofa, throne",
    "weapon": "sword, axe, bow, spear, gun, dagger, hammer",
    "firearm": "pistol, rifle, shotgun, revolver, cannon",
    "armor": "helmet, shield, chestplate, gauntlet, boots",
    "tool": "hammer, pickaxe, shovel, saw, wrench, axe",
    "container": "crate, barrel, box, chest, bucket, jar, basket",
    "water container": "bucket, barrel, bottle, jug, canteen, jerrycan",
    "animal": "dog, cat, horse, bird, fish, deer, cow",
    "livestock": "cow, pig, sheep, chicken, goat, horse",
    "insect": "bee, spider, ant, butterfly, beetle",
    "monster": "skeleton, zombie, slime, goblin, orc, dragon, ghost",
    "food": "bread, apple, meat, cheese, cake, fish, carrot",
    "fruit": "apple, banana, orange, pear, grape, strawberry",
    "vegetable": "carrot, potato, tomato, pumpkin, cabbage, corn",
    "drink": "bottle, mug, cup, soda, beer, coffee",
    "plant": "tree, bush, flower, grass, fern, cactus",
    "building": "house, tower, castle, barn, church, shop, hut",
    "kitchenware": "pot, pan, plate, cup, knife, spoon",
    "light source": "lamp, torch, lantern, candle, campfire",
    "treasure": "coin, gem, chest, crown, ring, goblet",
    "musical instrument": "guitar, drum, piano, violin, flute, trumpet",
    "electronic": "computer, television, radio, phone, camera",
}

# Words that show a name means something else: a power plant is no plant. In a search for the broad word those come last.
ELSE = {"plant": "power nuclear chemical factory treatment processing industrial reactor", "vehicle": "water fuel fish gas propane septic scuba oxygen"}
