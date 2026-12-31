# Contributing

Thanks for helping. Issues and pull requests are both welcome.

## Before you start
- **Open an issue first** for anything bigger than a small fix, or comment on an existing one, so we agree on the shape before you write code.
- **One change per pull request.** A new source, a new tool and a fix are three PRs.

## Setup
You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12 or newer.
```sh
git clone https://github.com/<you>/game-assets
cd game-assets
uv run pytest -n 6          # offline tests, no network
uv run pytest -m live -n 8  # real sources through a real MCP client (Poly Pizza's need its key)
```
To try your branch in a client, point it at your copy: `claude mcp add game-assets-dev -- uv run --directory /path/to/game-assets server.py` (the repo has no build step on purpose, so run `server.py`, not the `game-assets` command).

## Where things live
| File | What it does |
|---|---|
| `game_assets/server.py` | The MCP tools: their inputs, descriptions and hints |
| `game_assets/sources.py` | One class per art source; `SOURCES` lists them |
| `game_assets/project.py` | Everything that writes into a game: placing, replacing, removing, credits |
| `game_assets/licenses.py` | Reads and classifies licenses |
| `game_assets/preview.py`, `browse.py` | The preview sheets an agent looks at, and the browse page for people |
| `game_assets/glb.py`, `meshopt.py`, `motion.py`, `fourlegs.py`, `skeleton.py`, `twolegs.py`, `shape.py`, `blender_*.py` | Models: packing to .glb, unpacking compressed ones, putting animations on another character or animal, making a skeleton for a still animal or person, mending a shape, renders |
| `game_assets/sheets.py`, `joins.py`, `play.py` | Sprite sheets and tilesets: cutting them up, which piece goes where, animations for the engine |
| `game_assets/smaller.py`, `cube.py`, `feet.py`, `swap.py` | Smaller files for the web, six square pictures made of a wide sky, and sprites and models that stay on the ground when the art is swapped |
| `game_assets/undo.py` | Keeps what a slot held before a swap, outside the game, so it can be put back |
| `game_assets/lod.py`, `rig_lod.py`, `lod_quality.py` | Lower-detail GLBs, rig checks and optional visual comparisons with Blender |
| `game_assets/texture_memory.py` | Estimates the memory used by placed pictures and images inside GLBs |
| `game_assets/atlas.py` | Packing material maps into atlases with a shared UV layout |
| `game_assets/primitives.py` | Joining compatible atlas triangles, applying node transforms for optional cross-mesh joins and estimating draw calls |
| `game_assets/convert.py`, `exr.py`, `unity.py`, `fbx.py`, `fonts.py` | The user's own Blender, light maps from .exr to .hdr, Unity's materials, what an FBX costs to draw, and fonts that browsers refuse or that lack characters |
| `game_assets/choices.py`, `languages.py`, `alike.py`, `famous.py` | What a user can ask for, searches in other languages, how alike two pictures are, and names of known games |
| `game_assets/packs.py`, `updates.py` | Packs the user already has, and the word that a newer version is out |
| `game_assets/materials.py` | Turns the old kind of material in a model into today's |
| `README.zh-CN.md`, `README.ja.md`, `README.ko.md`, `README.fr.md`, `README.de.md`, `README.es.md`, `README.pt-BR.md`, `README.ru.md` | The README in eight other languages, shorter. Corrections are welcome |
| `game_assets/net.py`, `keys.py` | Every download goes through `net.py`; API keys are read and saved in `keys.py` |
| `game_assets/tidy.py` | Takes out old downloads, and lets go of memory when a session sits idle |
| `game_assets/tastes.py`, `labels.py` | What the user likes, and labels for art that doesn't state its look |
| `game_assets/scene.py`, `tools/` | Working in an open scene, and the add-ons for Unity, Godot, Unreal, Blender and VS Code |
| `scripts/` | Maintainer scripts that rebuild the bundled indexes |
| `tests/test_offline.py`, `tests/test_live.py`, `tests/godot/` | The tests; the last ones open the Godot add-on in Godot |

## Rules the code keeps
- **Licenses come first.** Only CC0 gets into a game, plus CC-BY and OGA-BY when the project allows credit. A license is read from the source with proof, never assumed. Don't add a path that copies art into a game without going through the license check.
- **Never change what the user placed.** New features that make files (lower-detail models, atlases and the like) are optional, write new files beside the originals, and leave the original files and their license records as they are.
- **Changes to a game are all or nothing.** If a step fails, the game is left as it was (see `all_or_nothing` in `project.py`).
- **Don't fetch from sites that block AI agents** (kenney.nl, opengameart.org). Use their public mirrors on GitHub or Hugging Face.
- **No new required dependency** without a word in the issue first; optional ones are easier to accept.
- Every new tool input gets a description, and every tool says whether it reads, changes or deletes files and whether it goes online (see the `tool(...)` decorator in `server.py`).

## Pull requests
- Add tests for what you change: offline tests for logic, a live test if you touch a source.
- Update the README, and the guide in `docs/` it belongs to, in the same PR: a new tool, input or file isn't done until it is written down. A test checks that every tool and every file is named. Does the change touch something the short READMEs in other languages say too? Then those change with it, all eight. You don't have to translate: say so in the PR and we do it. A test checks that they keep the same sections, commands, downloads and links.
- **Don't bump the version or edit CHANGELOG.md.** The maintainers do that when they release.
- Tick "Allow edits by maintainers" so small fixes can go straight onto your branch.
- Every PR gets an automatic review (Greptile) and the tests on Windows, macOS and Linux. Your first PR waits for a maintainer to start the checks.
- You get the credit: the commit keeps your name, and the changelog, the release notes and the README name you. Rather not? Just say so.
- We squash-merge, so the PR title becomes the commit message: say what changes for the user.

## Sharing your art
You make sprites, models or sounds? There are two ways to share them, and neither needs code:
- **As a source of its own:** the art stays in your GitHub repo, and the tool reads it there. [Send the link](https://github.com/Rare-Works/game-assets/issues/new?template=art.yml).
- **In our asset pack:** your pack goes into [super-rare-asset-pack](https://github.com/Rare-Works/super-rare-asset-pack), which the tool reads too. [Send the link](https://github.com/Rare-Works/super-rare-asset-pack/issues/new?template=pack.yml), or open a pull request there; [its rules](https://github.com/Rare-Works/super-rare-asset-pack/blob/main/CONTRIBUTING.md) are its own.

[The guide for artists](docs/artists.md) puts the two side by side, and says how to name the files and which licenses work.

## Sharing labels
You don't need to write code to help. Lots of free art doesn't say whether it is pixel art or painted, top-down or side view, or how big its tiles are. When your agent looks at some and labels it with `asset_label`, the reply gives the lines to add here, so everyone's searches know it too.

- Labels go in `game_assets/labels/<source>.json`, one file per source (`opengameart.json`, `kaykit.json`, ...). Each line is an asset id, or a pack id for a whole pack, with the labels: `look` (pixel, lowpoly, realistic, painted), `view` (3d, topdown, side, isometric, front), `kind` and `tile_px`.
- Keep the file sorted by id, with two spaces of indent, like the rest. The tests say exactly what is off.
- Only label what you saw. A pack label covers every picture in it, so use it only when they are all alike.
- The PR's checks make a preview sheet for every new label (the **label-sheets** download on the check's page). A maintainer looks at them, and once merged a label counts as known for everyone.
- Labels only change how results are ordered and filtered. The license is still checked every time art is placed, whatever the labels say.
- Once a week a check lists labels whose art has disappeared, in an issue, so they can be removed.

By contributing you agree your code is released under the project's [MIT license](LICENSE).
