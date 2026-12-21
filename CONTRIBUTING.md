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
| `game_assets/glb.py`, `preview.py`, `blender_render.py` | Models: packing to .glb, preview sheets, renders |
| `scripts/` | Maintainer scripts that rebuild the bundled indexes |
| `tests/test_offline.py`, `tests/test_live.py` | The tests |

## Rules the code keeps
- **Licenses come first.** Only CC0 gets into a game, plus CC-BY and OGA-BY when the project allows credit. A license is read from the source with proof, never assumed. Don't add a path that copies art into a game without going through the license check.
- **Never change what the user placed.** New features that make files (lower-detail models, atlases and the like) are optional, write new files beside the originals, and leave the original files and their license records as they are.
- **Changes to a game are all or nothing.** If a step fails, the game is left as it was (see `all_or_nothing` in `project.py`).
- **Don't fetch from sites that block AI agents** (kenney.nl, opengameart.org). Use their public mirrors on GitHub or Hugging Face.
- **No new required dependency** without a word in the issue first; optional ones are easier to accept.
- Every new tool input gets a description, and every tool says whether it reads, changes or deletes files and whether it goes online (see the `tool(...)` decorator in `server.py`).

## Pull requests
- Add tests for what you change: offline tests for logic, a live test if you touch a source.
- **Don't bump the version or edit CHANGELOG.md.** The maintainers do that when they release.
- Tick "Allow edits by maintainers" so small fixes can go straight onto your branch.
- Every PR gets an automatic review (Greptile) and the tests on Windows, macOS and Linux. Your first PR waits for a maintainer to start the checks.
- We squash-merge, so the PR title becomes the commit message: say what changes for the user.

By contributing you agree your code is released under the project's [MIT license](LICENSE).
