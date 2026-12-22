---
name: game-assets
description: Find free game art (sprites, tilesets, 3D models, textures, skies, UI, icons, sounds, music, fonts) that is CC0 or credit-only, look at it, and put it in a game with its license checked and written down. Use when a game or prototype needs art or sound, placeholders, or something better than grey boxes.
license: MIT
---

# Free game art

If the `game-assets` MCP tools are connected, use those: they do more. Otherwise use the same tool in the terminal. It needs [uv](https://docs.astral.sh/uv/getting-started/installation/).

1. **Search** with one or two plain English words:
   `uvx game-assets search "barrel" --kind model --look lowpoly`
   Kinds: model, animation, texture, hdri, tileset, sprite, background, ui, effect, audio, voice, font.
   `--like <id>` finds what goes with a piece already picked. `--no-ai` leaves out AI-made art.
2. **Look** at the best few before picking:
   `uvx game-assets preview <id> <id> <id> -o preview.png`
   Open the picture. Pick what fits the art the game already has: same look, view, pixel size and colors. Prefer several pieces from one pack over a mix. If nothing fits, say so.
3. **Place** the pick under a name the game keeps using:
   `uvx game-assets place <id> <name> --project <game folder> --engine web`
   Engines: web, unity, godot, unreal, other; needed the first time only. Point the game code at the path it prints.

Rules:
- `place` reads the license at its source and refuses what is not clearly free. Don't copy art in around it.
- Only CC0 gets in, unless the user agrees to credit the makers. Then add `--credit`, and show the lines of `ASSET_CREDITS.md` in the game.
- Tell the user before using art marked AI-made: some stores ask for it.
- Don't fetch from kenney.nl or opengameart.org. They block AI agents, and their art is in the search already.
