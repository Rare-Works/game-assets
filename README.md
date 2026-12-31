# game-assets

English | [简体中文](https://github.com/Rare-Works/game-assets/blob/main/README.zh-CN.md) | [日本語](https://github.com/Rare-Works/game-assets/blob/main/README.ja.md) | [한국어](https://github.com/Rare-Works/game-assets/blob/main/README.ko.md) | [Français](https://github.com/Rare-Works/game-assets/blob/main/README.fr.md) | [Deutsch](https://github.com/Rare-Works/game-assets/blob/main/README.de.md) | [Español](https://github.com/Rare-Works/game-assets/blob/main/README.es.md) | [Português (Brasil)](https://github.com/Rare-Works/game-assets/blob/main/README.pt-BR.md) | [Русский](https://github.com/Rare-Works/game-assets/blob/main/README.ru.md)

An MCP server that lets an AI agent (Claude, Codex, Cursor and others) find free game art that fits your game (CC0, and CC-BY when you agree to credit the makers), show it to you, and put it in the project as a placeholder. When the final art is ready it goes in at the same path, so no code changes. The license and source of every file are checked and written down.

**With Unity, Godot, Unreal or Blender open and our free add-on switched on, the agent can also place the art right in your scene, move it and turn it, with no second tool or dedicated engine MCP.**

No art to download first and no account needed: it searches online sources and fetches only the files you place.

It covers 3D models, sprites, tilesets, backgrounds, textures, skies, UI, icons, fonts, effects, animations, sounds, music and voices, from Poly Haven, ambientCG, Quaternius, KayKit, Smithsonian, Sketchfab, public copies of Kenney and OpenGameArt, and [many more](#sources). Some of the art is AI-made: it is marked when the maker says so, and you can tell the agent to leave marked art out.

It can also make [lighter copies](#optional-lower-detail-models) of heavy 3D models, and Unity, Godot, Unreal and three.js games can switch to them by themselves when the model is far away.

![A chat with an agent, beside a game. The user has a town of grey boxes and asks for low-poly vehicles, no tanks, nothing realistic. The agent shows six numbered options. The user turns down three and wants more like the tractor. The agent finds six from the same kit, then houses, shops, roads and trees that match. The town is drawn with all 31 models. The user then asks for a Ferris wheel and a hot air balloon. The agent finds two that need credit, asks first, adds them and writes a credits file with the lines the game must show.](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

**[Play the games it built](https://ga.rare-works.com/).** To test the tool, we let Claude build whole games from one prompt, fix what went wrong, and run the same prompt again. Every version is there to play, with its prompt, its art checklist and the list of problems. For a short look at the tool, see [its page on rare-works.com](https://rare-works.com/game-assets.html).

**[Join us on Discord](https://discord.gg/wACuQ84bZr).** Show what you're making, get help from the person who makes the tool, and vote on what we add next.

<!-- mcp-name: io.github.Rare-Works/game-assets -->

[![game-assets MCP server](https://glama.ai/mcp/servers/Rare-Works/game-assets/badges/card.svg)](https://glama.ai/mcp/servers/Rare-Works/game-assets)

## Set up
It's on [PyPI](https://pypi.org/project/game-assets/) and in the [official MCP Registry](https://registry.modelcontextprotocol.io/?q=Rare-Works/game-assets). Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12 or newer (`uv python install 3.12` if you have none). See [Staying up to date](#staying-up-to-date) for how each one gets new versions.

No uv yet? One line installs it. Then open a new terminal.

Windows (PowerShell):
```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
macOS, Linux:
```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**One click:** [Install in Cursor](https://cursor.com/en/install-mcp?name=game-assets&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJnYW1lLWFzc2V0c0BsYXRlc3QiXX0%3D) · [Install in VS Code](https://insiders.vscode.dev/redirect/mcp/install?name=game-assets&config=%7B%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22game-assets%40latest%22%5D%7D)

**Claude Code**, in one line:
```
claude mcp add game-assets -- uvx game-assets@latest
```

Used to npm? `npx -y @rare-works/game-assets-mcp` starts the same tool, and needs uv too. It's our only npm package.

Or as a plugin, which also asks for the optional Poly Pizza key:
```
/plugin marketplace add Rare-Works/game-assets
/plugin install game-assets@rare-works
```

**Codex**, in `~/.codex/config.toml`:
```toml
[mcp_servers.game-assets]
command = "uvx"
args = ["game-assets@latest"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

**Claude Desktop:** download [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) and open it. It needs nothing else installed. A new version is a new download.

**Blender 4.2 or newer:** install [uv](https://docs.astral.sh/uv/), download [game-assets-blender.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-blender.zip) and drag it into Blender. The panel is in the sidebar of the 3D view (press N), under Game Assets. No AI agent needed.

**VS Code as an extension:** install [uv](https://docs.astral.sh/uv/), download [game-assets-vscode.vsix](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-vscode.vsix), and in VS Code run **Extensions: Install from VSIX...** from the command palette. Its agent then has the tools, and **Game Assets: Browse Free Art** opens the pictures in a tab beside your code, with or without an agent.

**Godot 4.2 or newer:** install [uv](https://docs.astral.sh/uv/), download [game-assets-godot.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-godot.zip) and unpack it in your game's folder, so you get `addons/game_assets`. Turn it on in **Project > Project Settings > Plugins**. The Game Assets dock is beside the inspector. No AI agent needed. For a GLB with copies from `asset_lod`, you can [set up automatic switching](docs/godot-lod.md) on a selected instance.

**Unity 2022.3 or newer:** install [uv](https://docs.astral.sh/uv/) and download [game-assets-unity.tgz](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unity.tgz). In **Window > Package Manager**, press **+** and pick **Install package from tarball**. With Git on your computer, **Install package from git URL** works too: `https://github.com/Rare-Works/game-assets.git?path=tools/unity`. Then open **Window > Game Assets**. No AI agent needed.

For a placed GLB with lighter copies, select its scene root and choose **Tools > Game Assets > Configure or refresh LODs** to [set up a native Unity LOD Group](docs/unity-lods.md).

**Unreal 5.9:** download [game-assets-unreal.zip](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets-unreal.zip), unpack it in the `Plugins` folder of your game (make one beside `Content` if there is none), so you get `Plugins/GameAssets`, and start Unreal again. What it imports is listed in `game-assets-unreal.json`: commit that too. It is a switch in the **Tools** menu that lets your agent work in the open level ([how](#in-the-scene-you-have-open)). Nothing to compile. It may work in older versions of Unreal 5, but only 5.9 is tested.

**Roblox:** nothing extra to install. Set the engine to `roblox`: art goes into your project folder, you bring it in with **File > Import** in Studio, and the tool warns about models over Roblox's 20,000 triangles per mesh. A sky comes as the six pictures Roblox wants, named after the fields of its Sky object (`format="cube"`).

**Gemini CLI, Copilot CLI, Windsurf, Cline, OpenCode, Zed, Antigravity, Kilo Code, Continue, JetBrains, LM Studio and Warp:** see [docs/install.md](https://github.com/Rare-Works/game-assets/blob/main/docs/install.md).

**Agents that take skills**, without MCP: `npx skills add Rare-Works/game-assets`. The agent then uses the [command line](#without-an-agent).

**Other MCP clients:**
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```

Optional: install [Blender](https://www.blender.org/download/) to get pictures of 3D models from sources that have none, and to turn models that only come as FBX or OBJ into GLB. Set `GAME_ASSETS_BLENDER` to its path if it isn't found.

**Try it before installing:** its [Glama listing](https://glama.ai/mcp/servers/Rare-Works/game-assets) shows every tool and its quality score, and you can run it online there with the [MCP Inspector](https://glama.ai/mcp/inspector).

## Staying up to date
| Installed as | New versions |
|---|---|
| `uvx game-assets@latest` | by itself, each time your client starts it. Without `@latest` it stays on the version it first got |
| Claude Code plugin | turn it on once: `/plugin`, **Marketplaces**, pick `rare-works`, turn on auto-update. By hand: **Update marketplace** in the same place, then `/reload-plugins` |
| Claude Desktop file | download [game-assets.mcpb](https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb) again and open it |
| Blender, Godot, Unity, Unreal and VS Code add-ons | download the file again from [Set up](#set-up) and install it over the old one. In Unity, a git URL is updated with **Update** in the Package Manager. In Unreal, ask your agent to add your art to the level again: what an older version brought in is then imported anew, with the fixes. What you changed in Unreal yourself stays |

From 0.56.0 on, your agent tells you once per session when a newer version is out, and how to get it. The tool never updates itself. The add-ons don't tell you yet: press **Watch > Custom > Releases** on this page to get a mail from GitHub.

It looks on PyPI once a day, and says nothing when you are offline. `GAME_ASSETS_NO_UPDATE_CHECK=1` in its environment turns that off.

## API keys
Every source works without a key except two:

- **Poly Pizza needs your own free key.** Without it that source is off and everything else works. Get a key at [poly.pizza/settings/api](https://poly.pizza/settings/api). A free one has 3,000 requests a month; a search word takes one or two.
- **Sketchfab needs your own free API token**, because its terms ask that everyone downloads with their own account. You find it at the bottom of [your password settings](https://sketchfab.com/settings/password) there.
- Smithsonian works without a key, for about 10 new searches an hour. A [free key](https://api.data.gov/signup/) raises that.
- itch.io is no source, but with [your own key](https://itch.io/user/settings/api-keys) the agent can see which asset packs you own there and tell you when one fits. You download it, and the tool checks its license.

**Save a key safely.** Don't paste it into the chat and don't put it in a project file.

Run this in your own terminal. It asks for the key without showing it, and saves it in your computer's password store (Windows Credential Manager, macOS Keychain, or the Secret Service on Linux). It works for every client:
```sh
uvx game-assets key poly-pizza
uvx game-assets key sketchfab
uvx game-assets key smithsonian
uvx game-assets key itch
```
Run it again and press Enter to remove a key.

Pasting does nothing in your terminal? Copy the key, then add `--clipboard`: `uvx game-assets key itch --clipboard`. It takes what you copied last and doesn't show it.

With the Claude Code plugin you can also type `/plugin configure game-assets@rare-works` and fill in the hidden Poly Pizza field. Claude Code then keeps the key with its own sign-in: in the Keychain on a Mac, in `~/.claude/.credentials.json` on Windows and Linux.

On a system with no password store, set the environment variable `POLY_PIZZA_API`, `SKETCHFAB_API` or `SMITHSONIAN_API` instead.

A key is sent only to the site it belongs to, over HTTPS. It is never logged, shown to the agent, or written to your project.

Then ask your agent something like "find a tileset and some props for this game".

## What to ask for
Tell your AI what the game needs in plain words. These are the choices it understands; mix them as you like.

| | |
|---|---|
| Look | **pixel** (pixel art), **lowpoly** (simple 3D shapes with flat colors), **realistic** (photo-like models and textures), **painted** (hand-painted or hand-drawn 2D) |
| View | **3d** (3D games), **topdown** (seen from above), **side** (platformers and side scrollers), **isometric** (from above at an angle), **front** (facing the player) |
| Kind | **model** (3D models), **texture** (surfaces like wood, stone and grass), **hdri** (skies), **tileset** (tiles for building 2D maps), **sprite** (2D characters, items and props), **background** (2D backdrops), **ui** (buttons, icons and panels), **audio** (music and sounds), **font** (fonts), **effect** (fire, smoke, sparks and explosions: animated sheets and particles), **voice** (spoken lines, grunts, shouts, taunts and announcers), **animation** (clips for 3D characters, like walk, run, jump and attack) |
| Color | a name like **red** or **dark green**, or a code like #a0522d: what shows the most of it comes first |
| Also | a tile size for pixel art, like 16 or 32 px |
| Only | one look or view, nothing AI-made, models up to a number of triangles or a size in meters, sounds and animations up to so many seconds or that loop, characters with the skeleton of a person or of an animal on four legs, or with a face that can move. Say "for the whole game" to keep the look, the triangles or nothing AI-made |
| Credit is fine | also art that only asks to be credited (CC-BY, OGA-BY). The tool writes every credit line for your credits screen |

**Themes that find a lot.** Other words work too, these are only a start.
- 2D and 3D: medieval, fantasy, dungeon, knight, scifi, space, spaceship, city, street, building, food, forest, nature, tree, rock, weapon, tank, cartoon, rpg, platformer
- 2D: castle, village, desert, ice, cave, water, robot, alien, animal, monster, zombie, dragon, cute, shooter
- 3D: industrial, furniture, plant, flower
- 3D, but few that aren't AI-made: robot, animal, dinosaur, village, farm, winter, christmas, office, school, kitchen, train, boat, racing, sport, temple, japanese

Many 3D results are AI-made, for common things like cars and animals even most of them. They are marked when the maker says so.

**Prompts to copy:**
- "Find pixel art for a top-down medieval village: a tileset with 16px tiles, some houses and a few characters."
- "Find low-poly 3D models for a space game: a spaceship, some planets and rocks. Nothing AI-made."
- "Find realistic textures for a forest floor, a stone wall and tree bark."
- "Find music and sounds for a fantasy RPG: a town theme, a sword hit and footsteps."
- "I don't know what look I want. Set up three different ones so I can switch between them in the game."

Not sure? Ask your AI "what can I ask for?" and it shows you this list (`asset_choices`). Found too much of the wrong thing? Say what was wrong ("only low-poly", "only from above", "nothing AI-made") and it searches again.

**Nothing is left out for having no label.** A lot of free art doesn't say what look it has. It is shown anyway, marked NOT SURE. Your AI can look at it and label it, and every later search on your computer knows it. Labels shared through this repo count for everyone ([how to share yours](CONTRIBUTING.md#sharing-labels)).

## How an agent uses it
1. `project_style`: read or set the game's look, view, engine, tile size and reference pictures, and why it was picked, so the next session keeps to it.
2. `asset_search`: results that fit the style come first. That goes by more than words: the look, view and tile size of your game, and packs you already have art from. Looking for a jail also finds prisons, and everyday things can be named in 30 other languages: `espada` and `剣` find swords. Filters (look, view, triangles, real size in metres, length, loop, skeleton, moving face, AI-made) leave out only art that states something else, and `page` reaches the rest. `like` finds what goes with a piece already picked. `moves` ("walk, attack, die") looks inside the characters and puts those first that have them. For a list of things it says which pack has most of them. Asked for something broad, like "water containers", the agent lists what it covers (`bucket, barrel, bottle, jug`) and gets some of each. `tank -water` leaves water tanks out, and `without` a whole kind or source, like sounds. Give it a picture of what you want and the best matches are sorted by its colors and shape, on your own computer. For a long shopping list, `brief=true` gives one short line for each result.
3. `asset_preview`: one picture of up to 16 candidates beside the game's own pictures. Sounds show as a waveform with their length, and sprite sheets with the frame size they seem to have. Up to 4 models at a time also show from above, from the side and from behind. When the maker states no real size, they are measured in their file. That is seldom in metres (one site makes a cat as long as a car), so the agent is told to scale it to what it shows. Told how big the game draws it, it also shows each piece at that size and says what turns blurry or uneven. A big sheet can be looked at closer, a part at a time, and a sheet cut on a grid shows as it is, with a number on every piece. In chat apps that can show pages, like Claude Desktop, you get them as cards: mark the ones you want and send them together.
   `asset_label` saves what the agent saw, for one asset or a whole pack.
4. `asset_place`: checks the license, then writes the files into a *slot*, a fixed name and path the game code uses. The agent can add a line on why it picked the piece. For a tileset with corners, ends and crossings, `asset_preview` can tell which piece goes where and builds small sample rooms from them to check. It also lays out a room from the numbers the agent gives, and marks where two pieces don't line up. A sprite sheet or tileset can be cut into pieces on the way, all of them or only the ones you want, or the one drawing inside a rough line around it, whole or in its loose parts with a file that says where each goes. Frames of different sizes are cut by the list that comes with the sheet.
   Or it stays whole and moves: `play="walk 1-6 at 12, die 7-10 once"` makes SpriteFrames for Godot, clips and an animator controller for Unity, or a JSON file that Phaser and PixiJS read.
   A character without the moves you need can take them from another asset: `moves` and `clips` put a walk or a sword attack from an animation library on it, fitted to its body, with both makers credited. No clips named? Then it gets one each for standing, walking, running, attacking, getting hit and dying, as far as the library has them. For characters with two arms and two legs, and for animals on four legs: a cow or a husky can sit, sleep, trot or play with the clips of Mesh2Motion's fox and horse (`moves="mesh2motion:animal-moves"`). An animal that comes as a still model without a skeleton can walk too: if it stands on four separate legs, the tool makes a skeleton for it from its shape. So can a still person, zombie or goblin that stands on two separate legs with its arms away from its body. One that sits or lies down in its file, wears a robe down to the ground, is one piece with a base, or has more than 100,000 triangles can't get one, and it says why. Look at the result in the game: a long heavy tail, like that of a Stegosaurus, can dip into the ground, and a cape or something held in the hand may bend along.
   And it keeps downloads small: `clips` alone keeps only the animations your game plays, `max_px` and `format="webp"` shrink big pictures, `format="mp3"` long sounds (a 42 second track went from 7.7 MB to 0.64 MB; on Linux, start the tool with `uvx --with lameenc game-assets@latest` for that). `format="cube"` turns a sky into six square pictures for Roblox, Unity or a web page; for real light and reflections, keep the wide file it comes as. A knight with 4 of its 76 clips takes 0.55 MB instead of 3.7.
   FLAC sounds preview as waveforms and become 16-bit WAV at the original sample rate and channel count, or MP3 with `format="mp3"`. A still GIF becomes a PNG. A moving GIF becomes `sheet.png` with each frame’s duration in milliseconds in `sheet.json`. Use `cut="frames"` to preview or place the frames separately.
   Sounds from different makers come out equally loud with `sound="even, trim"`, without the silence around them.
   Models that also stand far away can get a lighter copy with `asset_lod` ([how](#optional-lower-detail-models)). For models with several textures, `asset_atlas` ([how](#optional-texture-atlases)) packs compatible maps by type into a copy that can take fewer draws or less space.
   Several files of a pack go in with one call, by short names, also a whole numbered row: `slots={"chest": "chest.png", "walk": "walk_000-018"}`. When a site says it was asked too often, it waits and goes on.
5. `asset_finalize`: puts the final art in the same slot. It says when a sprite's feet are not where the old ones were, so it would float or sink, and with your yes it moves the drawing inside its picture until they are. Your own file stays as it is. A shadow painted in solid color counts as the feet. A changed copy of CC-BY art, like a lighter model, keeps its credit line, and other final art that asks for credit gets one. A maker's name is spelled wrong? Say so: without a `path` it only corrects the credit, and no art changes. It also looks at the shape of a final model. Faces that point inward, so you look right through one side? Small holes? It says so, and with your yes `repair=true` mends them in the game's copy.
   For a 3D model (GLB) it says when the pivot or size is not what the old one had, when it faces another way, and which clips or bones it lacks. With your yes, pivot and size are put right in the game's copy.
   `asset_audit` lists the placeholders left, why each was picked, which pieces are AI-made (stores like Steam ask), any file with no recorded source, slots the game's code never uses, and how big all of it is together. `asset_remove` takes out placeholders the game no longer needs, one or several, with its record and credit line. `asset_restore` fetches the ones whose files are gone again, and undoes a swap.
   To find the textures that could save the most memory, try [`asset_audit(project=..., textures=True)`](docs/texture-memory.md). It estimates the cost of each image on the GPU and what halving its width and height could save. It changes no files.

**It gets to know what you like.** Say "I love neon, I'm tired of scribbles, never AI-made art" and your agent offers to keep that for all of your games (`user_tastes`), so "make me a tower defense game" is enough next time. What you ask for always comes first, and then the game's own style. It also remembers which packs your games used, so a new game doesn't look like the last one. All of it stays in one file on your computer, and `project_style(no_tastes=true)` leaves it out of a game.

**Too fast to follow?** An agent that builds a game looks at many sets of art, and by default it picks and goes on. Say "slow down", or click it on the cards: then it shows one set at a time, says which it would take, and waits for your answer. "Speed up" turns it back.

**What went in?** When a job is done, the agent ends with cards of the art it put in your game, each with a "Change this" button. Mark the ones you don't like and send them together, and the agent shows others for each place and swaps in the ones you choose. Your chat app may ask if the message can be sent: say yes, or it doesn't arrive. So you can walk away while it works, and change what you don't like when you're back. You can also ask at any time: "show me what's in my game". In an app that can't show cards you get a picture with numbers: "change number 3".

**A site you don't want?** Say "never use Sketchfab" and it stays out of every search in all of your games, until you say otherwise. Any source works, by the names `asset_sources` lists.

**Style not decided yet?** The agent adds 2 to 4 looks with `style_option` and fills the same slots in each, so you can switch between them in the running game. A look can be renamed or taken out on the way. When you pick one, `pick=true` moves it to the normal paths and removes the other placeholders. A web game reads `asset-paths.json` in each look's folder, so its code is the same for a look made of pictures and one made of models. Final art and files changed by hand are never deleted.

In the game's folder it writes `game-assets.json` (style, slots, file hashes, license proof) and `ASSET_CREDITS.md`, and for a web game `asset-paths.json` beside the art. Commit them. It never overwrites a file it did not place, or one changed by hand since.

**A swap that turned out worse?** Say "put the old barrel back". When `asset_place` or `asset_finalize` swaps the art of a slot, what was there is kept: `asset_restore(slot="barrel")` shows old and new side by side, and `earlier=1` puts the old one back at its path, with its license record and credit line. That is a swap too, so you can turn it around again. The last 5 of each slot are kept in `~/.game-assets/swapped` on your computer, never in the game's folder; free placeholders for 90 days, final art without a time limit. Over 2 GB for all games together the oldest go first, placeholders before final art. See how much that is, and clear it for one game or for all:
```
uvx game-assets kept
uvx game-assets kept --clear --project path/to/game
```

**The art too big for your repo, or a file deleted by mistake?** `game-assets.json` is enough to get the same files again, for a teammate or on another computer:
```
uvx game-assets restore --project path/to/game
```
A file is written only when it is the same as the one that was placed. Files that are there are left alone, and your own final art has to come from you. In Unity, keep the `.meta` files in the repo.

### Optional lower-detail models

Use this for heavy models seen at a distance, especially in web games. Skip it when the engine already
handles LODs. At 5,000 triangles or fewer, `asset_lod` gives a hint about the likely benefit. It still tries
to simplify the model, since a game might show many copies at once.

Install the optional [glTF Transform CLI](https://gltf-transform.dev/cli) with `npm install --global @gltf-transform/cli`
and make sure `gltf-transform` is on the MCP server's PATH. Then ask your agent for a lighter copy of a model, or call `asset_lod(project=..., slot="tree-oak", ratio=0.5)`
on a GLB placeholder or a final model recorded by `asset_finalize`. This generates one `tree-oak.lod1.glb` beside `tree-oak.glb`.
The default ratio is `0.5`. Keep using the original up close and load the simplified file farther away.

For several distances, use `ratios` in place of `ratio` and give the fractions in descending order.

```python
asset_lod(project=..., slot="tree-oak", ratios=[0.75, 0.5, 0.25], compare=True)
```

Each level starts from the original. The tool skips any target that saves no more triangles than the
last saved level. It numbers the remaining copies consecutively from `.lod1.glb` and reports the target,
triangle count and file size for each. A successful call replaces the whole set, so requesting one level
again removes the higher numbered copies. If generation fails or no target helps, the previous set stays in place.

**Generate copies when placing art.** This is off by default. To try one 50% copy for GLBs with more
than 5,000 triangles, pass `lod="auto"` to `asset_place`. To set that preference for future placements
and final art across the project, use `project_style(project=..., lod="auto")`. Changing the preference
leaves existing files alone.

```python
asset_place(project=..., asset_id=..., slot="knight", lod=[0.75, 0.5])
asset_place(project=..., asset_id=..., slot="door", lod="off")
```

A list requests those ratios even on small models. With `slots`, the setting applies to every model in
the batch, including placements in a style option. `asset_finalize` uses the slot's explicit setting or,
if omitted at placement, the current project preference. Pass `lod` to `asset_finalize` to override it.
If the CLI is missing, a model is unsupported or an export fails, the new full-detail art and credits
stay in place. The reply explains what was skipped. Retry with `asset_lod` once the problem is fixed.

In web games, `asset-paths.json` keeps `"tree-oak": ["models/tree-oak.glb"]` and adds
`"tree-oak.lod1": ["models/tree-oak.lod1.glb"]`, then `tree-oak.lod2` and so on for any further copies.
For a style option, read that option's list.
Use the original when the extra key is absent. For Three.js, the optional [web helper](docs/web-lod.md)
can switch the geometry of a static model or an animated character by screen size or distance.
It keeps the original meshes, rig and animation player in the scene.

For repeated static props, [GPU instancing in Three.js](docs/web-instancing.md) can draw a whole
row of fences or shelves together. It saves draw calls. Use lighter models to reduce triangles.

With Blender installed, pass `compare=True` to see the original and simplified models side by side
in one pose, with the same camera and scale. For a closer look, ask for a visual check on one or more levels.

```python
asset_lod(project=..., slot="knight", ratios=[0.75, 0.5, 0.25], quality_check=True, retry=True)
```

With `quality_check=True`, Blender reopens the exports from three angles and samples two poses for
animated models. The reply shows a comparison for each completed check. Look for changes to the outline,
skin showing through a helmet or trouser colors spreading into a shirt. Each level gets a `quality` entry
in the manifest. A `checked` level passed these samples, a `flagged` level needs review and an `unchecked`
level could not be compared. Missing Blender still leaves you the simplified files.

Add `retry=True` to try keeping more triangles once per flagged level. For a single 0.5 target the retry
uses 0.75. It replaces the flagged copy only if it passes the check and fits between levels. Otherwise
the flagged copy is saved for review. The reply recommends a checked, more detailed level or the original.
[How the check works and what it can miss](docs/lod-quality.md).

The glTF Transform error limit is `0.01` for static models and `0.015` for models with skins or
animation clips. This limit can leave more triangles than the requested ratio. The tool reports the
actual count and writes nothing if it cannot simplify the mesh. Morph targets and external data are unsupported.

For animated GLBs, the copy keeps the original skeleton, clips and materials. Each retained vertex
must match a source vertex in the same part, including its UVs, joints and weights. Skins need a
single set of up to four influences per vertex. The tool skips a result that loses a weighted joint.
The triangles between vertices can still change. Play the clips in your engine and check bending
joints, faces and clothing at the intended distance.

For FBX, place a GLB in a separate slot with `asset_place(format="glb", ...)` and check its textures
and clips before making an LOD. Converting FBX can lose texture links. The game must be able to
load the new slot's `.lod1.glb` path. The original FBX and its path stay as they are.

`KHR_texture_transform` is fine, whether optional or required. Before saving, the tool checks
each transformed map's offset, rotation, scale and UV sets against the original. If the simplifier changes
or drops a transform, it leaves any previous copy in place. Texture atlasing still skips this extension.

All copies share the original's license record. Replacing, finalizing or removing a slot removes its old copies.
If automatic generation is off, run `asset_lod` again after finalizing. The tool leaves your source file and credits alone.
If a copy goes missing, `asset_restore` tells you which ratios to pass to `asset_lod` after restoring the original.
Keep the original attribution where required, and note the mesh simplification when distributing that derivative.

### Optional texture atlases

Call `asset_atlas(project=..., slot="market-stall")` to pack the textures of a static GLB placeholder.
It reports the GLB size in bytes and estimated draw calls before and after. If either improves, it writes
`market-stall.atlas.glb` beside `market-stall.glb`. Otherwise it leaves any previous copy in place and writes nothing.
Load the copy to try it. The original, its credits and
the paths the game uses stay the same. You can make both an atlas and a lower-detail copy from the original.

The model needs at least two different sets of embedded PNG or JPEG pictures, each with a base color.
The tool packs base color, normal, metallic-roughness, occlusion and emissive maps into separate pictures
with the same layout. If two materials share a base color but have different normal maps, each gets its own tile.
Occlusion can still share a picture with metallic-roughness when they already use the same pictures and sampler.

UVs must be between 0 and 1. Each kind of map needs matching samplers across materials. Within each material,
the map must use the same UV set and dimensions as its base color. If a secondary map is missing or incompatible,
that kind of map keeps its original pictures and UVs. If there is no free UV set to do this safely, the tool stops.

Each atlas is up to 4096 × 4096. When all base colors are JPEG, the base color atlas is recompressed as JPEG,
which can lose some detail. All other atlases use lossless PNG. A one-pixel border and a filter without mipmaps
keep neighboring colors apart. Check the result at a distance.

Materials that become identical apart from their names share the first name. Within a mesh, compatible triangle
primitives using the same atlas material are joined. Blended primitives stay separate. The estimate counts one draw
per primitive per mesh instance in the default scene (or the first scene), before engine batching or extra passes.
With no scenes, each mesh is counted once. Tiled UVs, skins, animation, morph targets and texture transforms are unsupported.

By default each mesh stays on its own node. When joining meshes could save more draws, the tool reports how many,
even if it skips writing the copy. For a fixed prop, try `asset_atlas(project=..., slot="market-stall", join_meshes=True)`.
This applies the node transforms and combines compatible triangles at the scene root. **Joined parts can no longer
move separately in the copy.** Leave this off for a door that opens or any part the game moves, hides or replaces.
A copy with fewer draws can still be larger.

Cross-mesh joining needs a single scene. It skips meshes used by multiple nodes, meshes with incompatible or blended
primitives, custom vertex attributes, and transforms that collapse an axis. Unmatched geometry stays on its own nodes.

If the copy goes missing, run `asset_atlas` again with the same settings. Replacing, finalizing or removing the placeholder removes the copy.
Keep any required credit and mention the texture atlas when you distribute the copy.

## In the scene you have open
"Put three barrels by the door." With the game open in Unity, Godot or Unreal, or a scene in Blender, your agent can do that too:

1. Install the panel for your editor ([Set up](#set-up)) and switch on **Let my AI agent work in this scene** in it (in Unreal: in the **Tools** menu). It is off each time the editor starts.
2. Ask. `scene_look` shows the agent what is in the open scene, where and how big, with a picture. `scene_add` puts placed art at the spots it picks, as many copies as you want, a surface on the things it names, or a sky around it all. `scene_change` moves, turns, scales or takes out what it added. When the placed models get heavy to draw, `scene_look` says so and names the ones that cost the most.

To see [how far the scene is over budget and what could help](docs/scene-budgets.md), use
`scene_look(project=..., budget=True)`. Set your own limits with
`project_style(project=..., draw_budget=400, triangle_budget=1000000)`.

Your view turns to what it added, and the editor says what that was, where and how big, whatever tab you have open. Everything it does is a step that undo takes back, and it never saves your scene. It adds only art that is in your game already and never moves or removes what you made yourself. Only a surface or a sky you ask for replaces the one that was there. It can't run code in your editor. The panel and the agent pass each other small files in `~/.game-assets/editors`, so nothing listens on the network. While the switch is on, your agent, and so the AI service behind it, can see the names of the things in the open scene and a picture of it.

In Unreal, still models get collision that follows their shape, so you can walk through a door frame. Whether a sound loops depends only on the name of its slot. It does with one of these words in it: `ambient`, `ambience`, `music`, `loop`, `wind`, `rain`, `hum`, `drone`, `campfire`, `river` or `waterfall`. It plays once if `win`, `won`, `lose`, `lost`, `over`, `victory` or `up` comes after that as a word of its own. So `music-cave` loops and `music-victory` doesn't. To change it, use **Looping** on the sound itself.

For a static mesh or a character with lower-detail GLBs, the optional [Unreal LOD plugin](docs/unreal-lod.md) switches the native mesh level during play. This extra plugin needs a C++ build.

## Without an agent
The same tool works in a terminal:
```
uvx game-assets search "barrel" --kind model
uvx game-assets preview kenney3d:pirate-kit:barrel kenney3d:food-kit:barrel -o barrels.png
uvx game-assets place kenney3d:pirate-kit:barrel barrel --project path/to/game --engine web
```
To look through the art instead, open a page in your browser:
```
uvx game-assets browse --project path/to/game --engine web
```
Search everything or one site, turn models around, see surfaces in 3D, stand inside a sky, play animations and sprite sheets, pick single pieces out of a sheet or draw around the one you want, turn its frames into animations, listen to sounds, look inside packs, see what else goes with a piece, and press a button to place what you like in the game. Leave `--project` out just to look. Only your own computer can open the page, and Ctrl+C stops it.

`uvx game-assets sources` lists the sources, and `--help` after any command shows what else it takes.

## Common questions
### Claude Code makes my game with plain colored boxes. How do I get real art in it?
[Add game-assets to Claude Code](#set-up) and ask it to swap the boxes. It searches free models, sprites, textures and sounds, looks at pictures of them next to your game, and puts the ones that fit in your project.

### How do I get Cursor to add free 3D models to my game?
Add game-assets to Cursor with its [install link](#set-up), then ask for what you need in plain words, like "add three barrels and a crate". Cursor finds models that match, and the license is checked before a file goes in.

### I'm making a game with AI but I can't draw. Where do I get the art?
Your AI agent can find it for you. There is a lot of good art that people share for free. Say what your game is about and what look you like, and the agent picks pieces that go together.

### Can Claude Code find free sprites and sounds for my game by itself?
Yes, once game-assets is added. It finds sprites, tilesets, 3D models, music, sound effects, fonts and more, and saves them in your game's folder. There is nothing to download by hand first.

### Can Claude Code or another AI put models right in my Unity, Godot or Unreal scene?
Yes. With our free add-on [switched on](#in-the-scene-you-have-open), your agent can place, move and turn art in the scene you have open. It works in Blender too. You don't need a second tool or an engine MCP.

### Why does the art in my AI-made game not match?
Usually because each piece was picked on its own, from a different artist. game-assets remembers the look, the view and the size your game uses, puts art that fits first, and shows the choices next to your game so the agent can compare them.

### Can I sell a game that uses this free art?
Yes. By default it only uses art that is free for any use (CC0). If you say credit is fine, it can also use art that only asks you to name the maker, and it writes those credit lines for you. This is not legal advice, so look twice at anything that resembles a known brand or game.

### How do I know if a free asset is really free to use?
Look for the license where the maker published it. game-assets does that for every file and writes down the source and the license. If the license is unclear, or doesn't allow normal use in games, the file is refused.

### Do I have to use AI-made art?
No. game-assets finds art, it doesn't make any. Some of the art people share was made with AI. It is marked when the maker says so, and you can tell your agent to leave marked art out. Your agent says which pieces it used are AI-made. For a store that asks, like Steam, say "what in my game was made with AI?" and you get the list, going by what the makers say.

### How do I get a character that walks and attacks?
Ask for one by its moves, like "a knight that can walk, attack and die". Characters that have those moves come first. If a 3D character with two arms and two legs, or an animal on four legs, doesn't have them, it can take them from a free animation library. A still animal that stands on four legs gets a skeleton for that, so "make this cow walk" works. So does a still person whose arms are away from the body.

### Where do I find free music and sound effects for my game?
Ask your agent for them the same way as for art, like "a calm town song, footsteps and a sword hit". It can also make sounds from different makers equally loud.

### Can I use free art now and put in my own art later?
Yes, that is what it was made for. Every piece gets a fixed place in your project. When your own art is ready it goes in at the same place, so the code stays the same. It also lists what is still a stand-in. If your 3D model has a side you can look through or a small hole, it says so and can mend it.

### Does it work for browser games, like Three.js or Phaser?
Yes. It can make files smaller so the game loads faster, and it writes a list of the art that your game's code can read. The test games on [ga.rare-works.com](https://ga.rare-works.com/) were made with it, and most of them run in the browser.

### Can I use it without an AI agent?
Yes. There are [panels](#set-up) for Unity, Godot, Blender and VS Code where you search and click, and a page that opens in your browser. It also works [from the command line](#without-an-agent).

### I don't know what an MCP is. Can I still use this?
Yes. An MCP server is an add-on that gives an AI app new abilities. You add it once, with one line in Claude Code or a link for Cursor and VS Code. After that you just ask for what your game needs.

### Does it cost anything?
No. game-assets is free and open source, and you don't need an account. Two of the places it can search, Poly Pizza and Sketchfab, ask for a [free key](#api-keys) of your own. Everything else works without one.

## Sources
| Source | What | License proof, checked at every placement |
|---|---|---|
| [Poly Haven](https://polyhaven.com) | realistic models, textures, skies; whole site | its license page |
| [ambientCG](https://ambientcg.com) | textures and skies; whole site | its license page |
| [LazyTextures](https://www.lazytextures.com) | 390 materials, 62 overlays (dust, grunge, window light, sci-fi panels), 9 skies and 297 models (buildings, rooms, streets, nature). Its maps start at 4k and are scaled down to the size you ask for; the models come as FBX, or as GLB when Blender is installed | its license statement, read on every placement |
| [TextureCan](https://www.texturecan.com) | 643 materials: walls, tiles, wood, fabric, metal, ground, food | its terms page, read on every placement |
| [cgbookcase](https://www.cgbookcase.com/textures) | 572 textures from photos: walls, wood, stone, metal, cloth, bark, wet and patched roads, road markings, single leaves with both sides, fingerprints and stains, at 1k or 2k. An agent can't download them there, so we did, and keep a checked copy in [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack#the-textures), with every change written down | what the site says, as kept with the copy, and a checksum for every file |
| [Poly Pizza](https://poly.pizza), PSX Pizza | low-poly models, and PS1-style ones when you ask for psx, ps1 or retro; CC0 and CC-BY (needs a key) | the model's own record |
| [OpenAssets](https://openvfx.ai/assets/) | over 180,000 files: sprites, icons, UI, backgrounds, textures, models, music and sounds, most of it AI-made | the notice in its repository |
| [Mint](https://mint.gg/free-3d-models) | over 8,500 models, AI-made | the catalog's license file |
| [Open Source Avatars](https://www.opensourceavatars.com) | rigged characters; the CC0 collections | the collection's record |
| [Smithsonian](https://3d.si.edu) | 3D scans of museum objects; the CC0 ones | the object's record |
| [Cleveland Museum of Art](https://www.clevelandart.org/open-access) | its CC0 images: paintings and prints (as backgrounds), textiles (as textures), photos of objects | the object's record, read again on every placement |
| [3dassets.dev](https://3dassets.dev) (`3dassets`) | models in real-world size, made with AI and checked by people | the model's record, read again on every placement |
| [Spritefetch](https://spritefetch.com) | sprites, sprite sheets and tilesets, with their frame sizes | the asset's record, read again on every placement |
| [Free Game 3D Assets](https://3d.freegameui.net) (`freegame3d`) | models, materials, decals, matcaps and sky pictures. The site doesn't say how its art is made | the asset's record, read again on every placement |
| [Polyfork](https://polyfork.dev) | its free low-poly models in real-world size, AI-made as code; some are rigged. Shown when you allow credit (CC-BY 4.0). Its paid models are never read | the model's record, read again on every placement |
| [Grab3D](https://grab3d.com) | over 3,800 models in real-world size, some rigged: built by AI-written code, and the ones made by an AI model are marked | the model's record, read again on every placement |
| [Icosa Gallery](https://icosa.gallery) (`icosa`) | over 100,000 models people uploaded, many from Google Poly. Nearly all show when you allow credit (CC-BY 3.0 or 4.0); the ones that allow no changes are left out | the model's record, read again on every placement |
| [Sketchfab](https://sketchfab.com) | its CC0 models, and the CC-BY ones when you allow credit, live (needs your own token). Models tagged NoAI are never shown or downloaded, and the ones tagged as made with AI are marked. Anyone could upload, so look twice at what resembles a known game | the model's record, read again on every placement |
| [The Met](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access) (`themet`) | The Metropolitan Museum of Art's CC0 images: armor, weapons, paintings and prints (as backgrounds), textiles (as textures) and other objects | the object's record, read again on every placement |
| [Quaternius](https://quaternius.com) | 33 low-poly packs, files from `trebeljahr/quaternius-showcase` | the pack's page on quaternius.com |
| [KayKit](https://github.com/KayKit-Game-Assets), [Superpowers](https://github.com/sparklinlabs/superpowers-asset-packs) | low-poly packs; pixel-art packs | the repo's license file |
| 2D sets made with AI | [Pixel RPG](https://github.com/psy88620/game-assets) (heroes, villagers and monsters that walk four ways and fight, effects, tiles, sounds), [OpenKit](https://github.com/GrokCodeReliant/OpenKit) (outlined props, icons, tiles), [SpriteCook](https://github.com/SpriteCook/spritecook-free-game-assets) (animated characters, spell icons), [stickers](https://github.com/SabrinaBedjera/sticker-library), [clay icons](https://github.com/tuki0918/clay-icons), [portraits](https://github.com/oreo-design/human-avatar), [SpriteAI kits](https://github.com/spriteai-org/free-cc0-pixel-game-kits) (farm, forge, Christmas). Marked as AI-made | the repo's license file (CC0) |
| [HoaKit](https://github.com/hoa-git/cc0-game-assets) | 1,451 pieces in 16 packs: interface, 8-bit and PS1 horror sounds, pixel effects and spells, item icons, button prompts, textures, PS1-style props in real size and two animated monsters. Drawn by code the maker wrote with an AI assistant, and marked so. Only what the repo gives away: the full packs are sold | the repo's license file (CC0) |
| Kenney 3D kits (`kenney3d`) | all 4,451 models of Kenney's 46 3D kits (castle, city, space, food, furniture, nature and more), as plain glb. Read from the [codepawl copy](https://huggingface.co/datasets/codepawl/kenney-glb) on Hugging Face, pinned to a commit, each file checked against its checksum | the copy's license file (Kenney, CC0 1.0) |
| Google Poly (`googlepoly`) | 9,971 models, mostly low-poly, that people shared on Google Poly before it closed. Shown when you allow credit (CC-BY 3.0). Read from the [codepawl copy](https://huggingface.co/datasets/codepawl/google-poly-glb), pinned and checked like Kenney's, as are the eight below | the model's own line in the copy's license list |
| Objaverse (`objaverse`) | 6,015 models people shared on Sketchfab, [sorted out by CodePawl](https://huggingface.co/datasets/codepawl/objaverse-clean-glb): characters, props, vehicles, scenes. 39 are CC0, the rest show when you allow credit (CC-BY 4.0). Anyone could upload, so look twice at what resembles a known game | the model's own line in the copy's license list |
| Products and scans (`abo`, `simready`, `scannedobjects`) | realistic: 7,953 products from [Amazon Berkeley Objects](https://huggingface.co/datasets/codepawl/abo-glb), 2,595 props from [NVIDIA SimReady](https://huggingface.co/datasets/codepawl/simready-glb), 1,033 household things from [Google Scanned Objects](https://huggingface.co/datasets/codepawl/scanned-objects-glb); real sizes for the first and last. They can show real brands, and the results say so. Shown when you allow credit (CC-BY 4.0) | the license each copy states |
| 100STYLE (`motion100`) | [810 motion-captured clips](https://huggingface.co/datasets/codepawl/100style-glb): walks, runs and idles in 100 styles, on a rigged character. Shown when you allow credit (CC-BY 4.0) | the license the copy states |
| World Fish, Pixel Atlas (`worldfish`, `pixelatlas`) | [121 fish of real species](https://huggingface.co/datasets/codepawl/world-fish-glb); [6,194 small voxel items](https://huggingface.co/datasets/codepawl/pixel-atlas-glb) made from AI-made pixel art, marked AI-made | the license each copy states (CC0) |
| More Quaternius (`quaternius3d`) | [233 models](https://huggingface.co/datasets/codepawl/quaternius-glb) from kits the `quaternius` source doesn't have: cars, spaceships, turrets, animated people and more | the license the copy states (CC0) |
| [game-icons.net](https://game-icons.net) | over 4,000 SVG icons (weapons, spells, items, creatures), one pack per artist. Most ask for credit (CC-BY 3.0), two artists are CC0. Read from [its GitHub repo](https://github.com/game-icons/icons) | the repo's license file, line by artist |
| [Iconify](https://github.com/iconify/icon-sets) | 96,000 SVG icons in 68 sets: interface, maps, weather, flags, emoji, logos. Only the sets under CC0 or CC-BY; most show when you allow credit. Sets of logos say that they can show a real brand | Iconify's license list, read again on every placement |
| [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack) (`superrare`) | 87 packs that 68 makers gave away on itch.io: low-poly and PS1-style models, pixel characters, tilesets, food and item icons, textures, music, voices and sounds. We checked each license, took out what a game can't use, repaired what was broken and [wrote down what we changed](https://github.com/Rare-Works/super-rare-asset-pack/blob/main/CHANGES.md). 45 packs are CC0, 42 show when you allow credit (CC-BY 4.0). Credits name the maker and link to their own page. You make art yourself? [Add yours](https://github.com/Rare-Works/super-rare-asset-pack/blob/main/CONTRIBUTING.md) | the pack's license file |
| [Khronos sample models](https://github.com/KhronosGroup/glTF-Sample-Assets) (`khronos`) | 85 models and test scenes for checking how an engine draws glTF; about half show when you allow credit (CC-BY 4.0) | the model's own metadata file |
| [FSD50K](https://zenodo.org/records/4060432) | 43,361 recorded sounds in a [copy on Hugging Face](https://huggingface.co/datasets/Fhrozen/FSD50k): effects, animals, nature, machines, instruments and voices. 27,600 come with what the person who recorded them wrote, and search reads that too. 19,870 are CC0, the rest show when you allow credit | the clip's own license in the collection's list |
| [Purple Maple](https://bgm.ai-purplemaple.com/) (`purplemaple`) | 60 pieces of game music (battle, boss, town, visual novel, chiptune, cyberpunk, mystery), each whole and as a loop alone, made with AI and marked that way. 40 are CC0, the other 20 show when you allow credit (CC-BY 4.0). Read from its [set on Hugging Face](https://huggingface.co/datasets/AI-Purple-maple/purplemaple-anime-game-bgm), pinned to a commit, each file checked against its checksum | the license of the piece in the set's own list |
| FreePD (`freepd`) | 158 pieces of music from freepd.com, which closed in 2025: comedy, epic, horror, romantic, world and calm, many by Kevin MacLeod, all CC0. Read from a [copy on Hugging Face](https://huggingface.co/datasets/Youmiel/FreePD-Data), pinned to a commit. Two musicians who sell licenses for the same songs elsewhere are left out | the song's line in the site's own list, kept with the copy |
| Light maps (`lightmaps`) | 2,087 CC0 light maps from BlenderKit, CGEES and Open HDRI: coasts, landscapes, rooms, cities and studios. They are 1024 x 512 pixels: right for light and reflections, coarse as a sky you look at. They arrive as `.hdr`, so Unreal takes them too. Read from a [collection on Hugging Face](https://huggingface.co/datasets/leodriesch/open-hdri-1k), pinned to a commit. Its Poly Haven and ambientCG ones are left out, because we read those sites themselves | the map's own line in the collection's list |
| [Pixel Grove](https://goemon-labs.github.io/pixel-grove/) (`pixelgrove`) | 30,000 animated pixel sprites: 6,000 characters, monsters, animals, items, buildings, vehicles, effects and icons, each in 5 styles (16-bit, 8-bit, 1-bit, very detailed, isometric), CC0, made with AI and marked that way. The maker keeps them as drawing code; we drew every one into a [sheet](https://github.com/Rare-Works/super-rare-asset-pack/tree/main/pixel-grove) beforehand, so none of that code runs on your computer. Pinned to a commit, each file checked against its checksum | the license file of the maker's repo, at the commit the sheets were drawn from |
| [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app) (`mesh2motion`) | 38 CC0 models with a skeleton and the 333 clips made for them: a fox, dog, panda, horse, birds, dragon, T-Rex, spider, snake, shark and whale with every move of their kind, retro people, and 15 sets of clips: 249 for people (walking, fighting, farming, dancing, magic) and the rest for animals on four legs. The models there that ask for credit are not in it. Read from its GitHub repo, pinned to a commit | the repo's license file |
| [AutoSprite](https://www.autosprite.io/free) (`autosprite`) | its free library, CC0, made with its own AI tool and marked that way: 13 animated characters (two of them drawn from five sides, enough for eight directions when the game mirrors them), 50 animated items, weapons, props, plants and spell effects, and 20 3D models, 8 of them rigged with clips. Its makers ask not to resell the art by itself as an asset pack. Some models have nearly 500,000 triangles: results say so, and `asset_lod` makes a lighter copy | the license page of its library, read again on every placement |
| [Scenario](https://huggingface.co/datasets/scenario-labs/3d-collection) | 311 models from many AI generators, all marked AI-made. Shown when you allow credit (CC-BY 4.0) | the license the collection states |
| [Lowpoly World](https://huggingface.co/datasets/daftAI2026/lowpoly-world-assets) (`lowpolyworld`) | 2,000 low-poly models by daftAI, built by scripts: buildings and their parts, household, clothes, vehicles, machines, food, plants, animals. Vehicles, machines, landscapes, fruit and vegetables have a scale of their own, the rest is about life size. Shown when you allow credit (CC-BY 4.0) | the license the set states |
| [Scandi Home](https://huggingface.co/datasets/TuTao/scandi-home-lowpoly) (`scandihome`) | 527 low-poly pieces by Tao for a whole house, garage and garden in one light wood look, in real-world size. Shown when you allow credit (CC-BY 4.0) | the license the set states |
| [Gobkit](https://gobkit.com/freebies) (`gobkit`) | the 453 models of its free packs: people of many jobs, soldiers, knights, orcs, robots, animals, dinosaurs and insects, rigged with clips like walk, attack and die, and a nature kit. Each pack has its own scale, so results say how high a model is in its file. What people upload to its community page is not in it | the model's own line in its list, read again on every placement |
| [Sint](https://github.com/inhabitants/sint-3d) (`sint`) | 91 detailed models, all marked AI-made: little worlds, buildings, vehicles, creatures, weapons and army gear, each in a light version and a full one. Shown when you allow credit (CC-BY 4.0) | what its README states |
| [Poly by Hoze](https://poly.hoze.studio) (`hoze`) | 4,810 plain low-poly models in one flat-shaded look and real-world size, each under 500 faces, sorted into places like a bank, farm, castle, train station or toy store. Its list also has them in other sizes and colors; those are left out. Its pictures are dimly lit: in a game the colors are brighter. The site doesn't say how its art is made | the maker's own notes for agents (`llms.txt`) |
| [GameAssets.co](https://gameassets.co) (`gameassetsco`) | 114 realistic North American street props in real-world size: lamps, signs, benches, roadworks, a gas station, a playground. These are its free web versions with textures of 512 pixels; its paid versions and characters are never read | the prop's record, read again on every placement |
| [Horrd](https://horrd.com) (`horrd`) | 1,402 very detailed models in real-world size, all marked AI-made: furniture, kitchens, bathrooms, food, tools, offices, street props, shops and buildings. Typically 30,000 to 100,000 triangles each, so ask for lighter copies in a web game. A model is only fetched when you place it, so a preview shows its picture and not its other sides. Horrd gives 100 a day to one internet address | the model's record, read again on every placement |
| GitHub | 92 art repos kept by their makers: Duelyst, Pirate Nation, Polygonal Mind's worlds, Kenney's starter kits, button prompts, icons, fonts, sounds, instruments, street signs, garden plants, pictures for children's games ([Kids Game UI](https://github.com/Happyazondekon/kids-game-ui), CC-BY 4.0) and more | the repo's license file or README |
| [OpenGameArt](https://opengameart.org) | 13,600 packs its uploaders marked CC0, Kenney's 2D packs included: tilesets, sprites, music, sounds, models. Read from the [zuujis-cc0](https://github.com/zuujis-cc0/cc0-mirror) mirror on GitHub, and searched by the tags and descriptions in the [nyuuzyou copy](https://huggingface.co/datasets/nyuuzyou/OpenGameArt-CC0) too | the uploader's CC0 mark as the mirror recorded it; a text in the pack that names another license blocks it |
| OpenGameArt CC-BY (`opengameart_by`) | about 9,600 entries under CC-BY 3.0, CC-BY 4.0 or OGA-BY 3.0: sprites, tilesets, music, sounds, models. Shown when you allow credit. Read from the [nyuuzyou copies](https://huggingface.co/nyuuzyou) on Hugging Face (April 2025), only the files you pick | the uploader's license as the copy recorded it; a text in the pack that refuses or names another license blocks it |
| [Godot's Asset Store](https://store.godotengine.org) (`godotstore`) | 47 CC0 art packs, for any engine: Quaternius' MegaKits, rocks, food, furniture, swords, pixel effects, UI, icons, sounds. Code and tools are left out | the license the store states now; a pack whose own text says otherwise is refused |
| Library | optional: packs you already have: zips, folders and Unity packages in `~/.game-assets/library`, or in a folder you add with `uvx game-assets folder D:/Art` (it is only read, and `--remove` after it stops that). `library_note` writes down a pack's look, author and license when its files don't say, and `remove=true` deletes that note | the license file in the pack |

`asset_sources` with a source name lists its packs. `find="tileset"` searches GitHub for more CC0 repos, and `source_add` adds one for all your projects (`remove=true` takes it out again). It also suggests other sites with free art from the [Free Game Dev Assets](https://github.com/TMHSDigital/Free-Game-Dev-Assets) catalog (176 CC0 and CC-BY sites, with the license as the catalog read it): the tool can't download from those, so you download a pack in a browser and put it in the library folder. GitHub packs are pinned to a commit and every file is checked against its checksum.

**Do you make art yourself?** It can be in this list: see [the guide for artists](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md).

## What it runs, fetches and writes
- It runs on your computer, and starts Blender only to draw a model that has no picture, to draw one from behind, to compare a model with its LOD, or to turn one into GLB. If you installed glTF Transform, it starts that to make a [lower-detail copy](#optional-lower-detail-models).
- It sends your search words to Poly Haven, ambientCG, Poly Pizza, the Smithsonian, the Cleveland Museum of Art, 3dassets.dev, Spritefetch, Free Game 3D Assets, Polyfork, Icosa Gallery, Sketchfab (when you saved a token), the Metropolitan Museum of Art and GitHub (`asset_sources` with `find`), and downloads lists, pictures and files from the sources above. Once a day it asks PyPI for its own newest version ([you can turn that off](#staying-up-to-date)). Nothing else leaves your computer: no tracking, no project files, no accounts. What your agent sees goes to the AI service you use it with, as always.
- It writes to the asset folder and the two record files in your game, and to `~/.game-assets`.

## What to expect
The tool does not judge taste. It lists what is there, and you and your agent decide what is good. Art whose maker says it is AI-made is marked, because stores like Steam ask about it.

**CC0, unless you say credit is fine.** By default only CC0 gets in. Tell your agent "credit is fine" (`project_style(credit=true)`) and art under CC-BY (2.0 to 4.0) or OGA-BY 3.0 gets in too: those ask only that you credit the maker. The tool writes each credit line (title, author, link, license) in `ASSET_CREDITS.md` under "Credits the game must show", and `asset_audit` lists them, so they make it into your credits screen. When the final art replaces a placeholder, its credit line goes away.

Share-alike (BY-SA), GPL, non-commercial (NC) and no-derivatives (ND) licenses are always refused: their terms reach too far or rule out normal game use. Anything unclear or mixed is refused too. A license check can only read what the owner wrote, so look twice at art that resembles a known brand or game. This is not legal advice.

**Left out on purpose:**
- The sites kenney.nl and opengameart.org block AI agents in their robots.txt, so the tool never contacts them. It reads a public GitHub mirror of the CC0 art, a Hugging Face copy of Kenney's 3D kits and the Hugging Face copies of the CC-BY art instead. For a pack that isn't there, download it yourself and put it in the library folder.
- Openverse, Freesound and Wikimedia Commons block agents too. itch.io and the Unity Asset Store have no public way to fetch assets; for itch.io the agent can list the packs you own (see [API keys](#api-keys)).
- [SFXMint](https://sfxmint.com) has 12,000 CC0 sounds and its own MCP server; its downloads need an account, so add that one beside this if you want it.

## Development
```sh
uv run pytest                    # no network
uv run pytest -m live -n 8       # real sources, through a real MCP client; Poly Pizza's tests need its key
uv run python -m scripts.make_packs   # rebuild the pack list; needs the GitHub CLI
uv run python -m scripts.make_animations   # rebuild the clip list of the animation libraries
uv run python -m scripts.make_bodies       # rebuild the list of which characters have which skeleton
```
Everything it keeps lives in `~/.game-assets` (move it with `GAME_ASSETS_HOME`). `cache/` in there is safe to delete, and the tool keeps it tidy itself: once a day it takes out copies nobody used for 30 days, and the longest unused ones when the folder is over 2 GB. A session that sits idle for 15 minutes lets go of its lists in memory.

**You make art?** There are two ways to get it into the tool, and [the guide for artists](https://github.com/Rare-Works/game-assets/blob/main/docs/artists.md) puts them side by side:
- **As a source of its own.** It stays in your GitHub repo and the tool reads it there. [Send the link](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml).
- **In our asset pack.** Your pack goes into [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack), with your name on it. Good for art that is on itch.io or your own site. [Send the link](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml), or [add it yourself](https://github.com/Rare-Works/super-rare-asset-pack/blob/main/CONTRIBUTING.md).

To suggest someone else's, open an issue with a link to the art and to the maker's CC0 statement. Want to change the code? See [CONTRIBUTING.md](CONTRIBUTING.md).

## Support the project
The tool is free and stays free. If it saved you some time, you can [buy us a coffee](https://buymeacoffee.com/rareworks). None of the tips are used for personal gain: they go to testing and to the services we use to build and provide the tool. A star, a bug report or a pull request helps just as much.

Made something with it? [Show us on Discord](https://discord.gg/wACuQ84bZr). We'd love to see it.

## Credits
**People who sent code.** Thank you! [Yours is welcome too](https://github.com/Rare-Works/game-assets/blob/main/CONTRIBUTING.md).
- [@DeBrie](https://github.com/DeBrie): optional lower-detail models, `asset_lod`, and games that switch between them ([#217](https://github.com/Rare-Works/game-assets/pull/217), [#232](https://github.com/Rare-Works/game-assets/pull/232), [#234](https://github.com/Rare-Works/game-assets/pull/234), [#235](https://github.com/Rare-Works/game-assets/pull/235), [#248](https://github.com/Rare-Works/game-assets/pull/248), [#260](https://github.com/Rare-Works/game-assets/pull/260), [#266](https://github.com/Rare-Works/game-assets/pull/266), [#270](https://github.com/Rare-Works/game-assets/pull/270), [#271](https://github.com/Rare-Works/game-assets/pull/271), [#272](https://github.com/Rare-Works/game-assets/pull/272)), FLAC sounds and GIF pictures ([#263](https://github.com/Rare-Works/game-assets/pull/263)), texture atlases, `asset_atlas` ([#219](https://github.com/Rare-Works/game-assets/pull/219), [#227](https://github.com/Rare-Works/game-assets/pull/227), [#229](https://github.com/Rare-Works/game-assets/pull/229)), and reports on texture memory and scene budgets ([#317](https://github.com/Rare-Works/game-assets/pull/317), [#319](https://github.com/Rare-Works/game-assets/pull/319))

All the artists above, who gave their work away. The related words for searching were made with [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) by Minish (MIT), and the names in other languages come from [Wikidata](https://www.wikidata.org) (CC0). The preview camera setup comes from [jbcom/game-asset-mcp](https://github.com/jbcom/game-asset-mcp) (MIT). The code here is under the [MIT license](LICENSE); the art it finds is CC0, or CC-BY and OGA-BY when you allow credit.

The town in the demo is made of models by [Kenney](https://kenney.nl) (CC0), with ["Ferris wheel"](https://poly.pizza/m/cvRs_bHUF59) and ["Hot Air Balloon"](https://poly.pizza/m/ascrGCCFjFx) by jeremy, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), resized. The vehicles shown to choose from are by Kenney, Quaternius, GGBotNet and AliceCassie.
