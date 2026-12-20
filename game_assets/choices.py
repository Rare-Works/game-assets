"""What a user can ask for, in words that find something. The README shows the same list; the tests keep the two the same."""

LOOKS = {"pixel": "pixel art", "lowpoly": "simple 3D shapes with flat colors", "realistic": "photo-like models and textures", "painted": "hand-painted 2D"}
VIEWS = {"3d": "3D games", "topdown": "seen from above", "side": "platformers and side scrollers", "isometric": "from above at an angle", "front": "facing the player"}
KINDS = {"model": "3D models", "texture": "surfaces like wood, stone and grass", "hdri": "skies", "tileset": "tiles for building 2D maps", "sprite": "2D characters, items and props",
         "background": "2D backdrops", "ui": "buttons, icons and panels", "audio": "music and sounds", "font": "fonts"}

# Each word found 40 or more results of that sort without an API key (December 2026); tests/test_live.py counts again.
# Art whose maker says it is AI-made counts only in the last group, which has fewer than 40 others.
THEMES = {
    "2D and 3D": ("medieval", "fantasy", "dungeon", "village", "knight", "scifi", "space", "city", "food", "car", "snow", "nature", "animal", "cute", "cartoon",
                  "rpg", "platformer", "tower defense"),
    "2D": ("castle", "forest", "desert", "winter", "cave", "jungle", "western", "lava", "ninja", "robot", "spaceship", "modern", "tank", "dinosaur", "shooter"),
    "3D": ("cyberpunk", "industrial", "halloween", "christmas"),
    "3D, but few that aren't AI-made": ("robot", "dinosaur", "tank", "farm", "office", "school", "kitchen", "train", "racing", "sport", "temple", "japanese"),
}

AI_NOTE = "Many 3D results are AI-made, for common things like cars and animals even most of them. They are always marked."

PROMPTS = (
    "Find pixel art for a top-down medieval village: a tileset with 16px tiles, some houses and a few characters.",
    "Find low-poly 3D models for a space game: a spaceship, some planets and rocks.",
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
                      "Where they go: look, view and tile size in project_style, which puts the art that fits first; kind in asset_search; themes are search words.",
                      "Things the user could say", *(f"  {p}" for p in PROMPTS)])
