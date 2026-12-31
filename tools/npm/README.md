# @rare-works/game-assets-mcp

**Free game art for AI agents.** Tell Claude, Cursor or another agent what your game needs. [game-assets](https://github.com/Rare-Works/game-assets) finds free models, sprites, textures, sounds and animations that fit your game's style, checks the license, and puts them in your game.

![A chat with an agent, beside a game. The user has a town of grey boxes and asks for vehicles. The agent shows numbered options, and the ones the user picks go into the game.](https://raw.githubusercontent.com/Rare-Works/game-assets/main/docs/demo.gif)

- **Safe to use:** CC0 art, and credit-only CC-BY if you say yes. The credits are written for you. Some of the art is AI-made: it's marked when the maker says so, and you can leave it out.
- **You choose:** let the agent pick, or mark the cards you like yourself.
- **Right in your scene:** free add-ons place art in your open Unity, Godot, Unreal or Blender scene.
- **Free and open source,** MIT license. No account needed to start.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). The tool itself is a Python package, and this npm package only starts it.

```
claude mcp add game-assets -- npx -y @rare-works/game-assets-mcp
```

Any other app that takes MCP servers:

```json
{"mcpServers": {"game-assets": {"command": "npx", "args": ["-y", "@rare-works/game-assets-mcp"]}}}
```

The direct way, without npm, does the same: `claude mcp add game-assets -- uvx game-assets@latest`

Then ask for something: "Find me low-poly trees and a campfire for my game."

## Links

- [Everything it can do, and the full guide](https://github.com/Rare-Works/game-assets#readme)
- [Games made with it, playable in your browser](https://ga.rare-works.com)
- [Discord](https://discord.gg/wACuQ84bZr)
- [Report a problem](https://github.com/Rare-Works/game-assets/issues)
- [Rare Works](https://rare-works.com)

This is the only npm package from Rare Works for game-assets.
