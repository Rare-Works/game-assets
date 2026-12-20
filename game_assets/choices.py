"""What a user can ask for, in words that find something. The README shows the same list; the tests keep the two the same."""

LOOKS = {"pixel": "pixel art", "lowpoly": "simple 3D shapes with flat colors", "realistic": "photo-like models and textures", "painted": "hand-painted 2D"}
VIEWS = {"3d": "3D games", "topdown": "seen from above", "side": "platformers and side scrollers", "isometric": "from above at an angle", "front": "facing the player"}
KINDS = {"model": "3D models", "texture": "surfaces like wood, stone and grass", "hdri": "skies", "tileset": "tiles for building 2D maps", "sprite": "2D characters, items and props",
         "background": "2D backdrops", "ui": "buttons, icons and panels", "audio": "music and sounds", "font": "fonts"}

# Each word found 40 or more results of that sort when it was last measured (December 2026); tests/test_live.py measures again.
THEMES = {
    "2D and 3D": ("medieval", "fantasy", "dungeon", "castle", "village", "knight", "scifi", "space", "spaceship", "robot", "alien", "modern", "city", "farm", "food",
                  "car", "tank", "forest", "desert", "winter", "snow", "nature", "animal", "dinosaur", "cute", "cartoon", "rpg", "platformer", "tower defense"),
    "mostly 3D": ("viking", "cyberpunk", "industrial", "office", "school", "kitchen", "train", "racing", "sport", "temple", "japanese", "autumn", "halloween", "christmas"),
    "mostly 2D": ("cave", "jungle", "western", "lava", "ninja", "magic", "shooter"),
}

PROMPTS = (
    "Find pixel art for a top-down medieval village: a tileset with 16px tiles, some houses and a few characters.",
    "Find low-poly 3D models for a space game: a spaceship, some asteroids and a robot. Nothing AI-made.",
    "Find realistic textures for a forest floor, a stone wall and tree bark.",
    "Find music and sounds for a fantasy RPG: a town theme, a sword hit and footsteps.",
    "I don't know what look I want. Set up three different ones so I can switch between them in the game.",
)


def text():
    def rows(title, options):
        return [title, *(f"  {word}: {meaning}" for word, meaning in options.items())]
    return "\n".join([*rows("Looks", LOOKS), *rows("Views", VIEWS), *rows("Kinds", KINDS),
                      *rows("Themes that find a lot (other words work too, these are only a start)", {where: ", ".join(words) for where, words in THEMES.items()}),
                      "Also: a tile size for pixel art (like 16 or 32 px), and nothing AI-made.",
                      "Things the user could say", *(f"  {p}" for p in PROMPTS)])
