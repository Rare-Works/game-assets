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
   `--like <id>` finds what goes with a piece already picked, `--pack <id>` lists what else is in its pack. `--brief` gives one short line for each result. `--no-ai` leaves out AI-made art, `--without "audio, iconify"` whole kinds or sources. `--moves "walk, attack, die"` puts characters first that have those moves.
2. **Look** at the best few before picking:
   `uvx game-assets preview <id> <id> <id> -o preview.png`
   Open the picture. Pick what fits the art the game already has: same look, view, pixel size and colors. Prefer several pieces from one pack over a mix. If nothing fits, say so.
3. **Place** the pick under a name the game keeps using:
   `uvx game-assets place <id> <name> --project <game folder> --engine web`
   Engines: web, unity, godot, unreal, roblox, other; needed the first time only. Point the game code at the path it prints.
   - A sprite sheet or tileset: `preview <id> --cut 32x32` numbers its pieces (the id of the file itself, not of its pack), `place ... --cut 32x32 --pieces "1-4, 9"` takes only those. Or keep the sheet whole and let it move: `place ... --cut 32x32 --play "walk 1-6 at 12"`, without `--pieces`.
   - A character without the moves the game needs: `--moves <id of an animation asset>`, and `--clips "Walk_Loop, Sword_Attack"` to choose them. For an animal on four legs: `--moves mesh2motion:animal-moves --clips "Sit, Sleep"`.
   - A game that loads over the web: `--max-px 1024 --format webp` for big pictures, `--format jpg` for the pictures inside a model. Sounds: `--sound "even, trim"` makes them equally loud, and `--format mp3` makes long ones smaller (on Linux start the tool with `uvx --with lameenc game-assets`).
4. **Files missing**, on another computer or after a mistake? `uvx game-assets restore --project <game folder>` fetches the same ones again.

Rules:
- `place` reads the license at its source and refuses what is not clearly free. Don't copy art in around it.
- Only CC0 gets in, unless the user agrees to credit the makers. Then add `--credit`, and show the lines of `ASSET_CREDITS.md` in the game.
- Art marked AI-made is fine to use when it fits best. Always tell the user which pieces are AI-made. Leave it out only if they don't want it.
- Don't fetch from kenney.nl or opengameart.org. They block AI agents, and their art is in the search already.
