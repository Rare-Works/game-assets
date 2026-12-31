# Set up in more agents

Each one starts the same program: `uvx game-assets@latest`. It needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12 or newer. The steps come from each agent's own docs, read on 2026-12-21. Is one wrong or missing? [Open an issue](https://github.com/Rare-Works/game-assets/issues).

No uv yet? One line installs it. Then open a new terminal.

Windows (PowerShell):
```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
macOS, Linux:
```
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Claude Code, Codex, Cursor, VS Code and Claude Desktop are in the [README](../README.md#set-up).

## One command
| Agent | In a terminal |
|---|---|
| Gemini CLI | `gemini mcp add -s user game-assets uvx game-assets@latest` |
| Copilot CLI | `copilot mcp add game-assets -- uvx game-assets@latest` |
| Cline CLI | `cline mcp add game-assets --yes -- uvx game-assets@latest` |
| Antigravity CLI | `agy mcp add game-assets -- uvx game-assets@latest` |

## The usual JSON
```json
{"mcpServers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```

| Agent | Where it goes |
|---|---|
| Antigravity | **Copy Config File Path** in the **MCP Servers** header, or `~/.gemini/config/mcp_config.json` |
| Cline in VS Code | the MCP settings JSON that the extension opens |
| Continue | a file `.continue/mcpServers/mcp.json` in the project; works in agent mode |
| JetBrains AI Assistant | **Settings > Tools > AI Assistant > Model Context Protocol (MCP)**, then **Add** |
| LM Studio | the **Program** tab, **Install > Edit mcp.json** |
| Warp | **Settings > Agents > MCP servers**, then **+ Add** |
| Windsurf, now Devin Desktop | `~/.config/devin/mcp_config.json`, or `.devin/mcp_config.json` in the project |

## Their own format
**OpenCode**, in `opencode.json`:
```json
{"mcp": {"servers": {"game-assets": {"type": "local", "command": ["uvx", "game-assets@latest"]}}}}
```

**Kilo Code**, in `kilo.jsonc`:
```json
{"mcp": {"game-assets": {"type": "local", "command": ["uvx", "game-assets@latest"], "enabled": true}}}
```

**Zed**, in its `settings.json`:
```json
{"context_servers": {"game-assets": {"command": "uvx", "args": ["game-assets@latest"]}}}
```

## The first start is slow?
The first time, uv downloads the package, which can take longer than some agents wait. Run `uvx game-assets@latest --help` once in a terminal, then restart the agent.
