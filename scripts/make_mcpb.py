"""Builds game-assets.mcpb, the one-click file for Claude Desktop: a small wrapper that has uv install the released package.

    python scripts/make_mcpb.py [folder]
"""
import json
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent


def files():
    """-> {name in the file: its bytes}"""
    ours = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    manifest = {
        "manifest_version": "0.4", "name": plugin["name"], "display_name": plugin["displayName"], "version": ours["version"],
        "description": plugin["description"], "author": plugin["author"], "repository": {"type": "git", "url": plugin["repository"]},
        "homepage": plugin["homepage"], "license": plugin["license"], "keywords": plugin["keywords"], "icon": "icon.png",
        "server": {"type": "uv", "entry_point": "server.py", "mcp_config": {
            "command": "uv", "args": ["run", "--directory", "${__dirname}", "server.py"], "env": {"POLY_PIZZA_API": "${user_config.poly_pizza_key}", "GAME_ASSETS_FROM": "mcpb"}}},
        "user_config": {k: v | {"required": False} for k, v in plugin["userConfig"].items()},
        "compatibility": {"platforms": ["darwin", "win32", "linux"], "runtimes": {"python": ours["requires-python"]}}}
    project = f'[project]\nname = "game-assets-desktop"\nversion = "{ours["version"]}"\nrequires-python = "{ours["requires-python"]}"\ndependencies = ["game-assets=={ours["version"]}"]\n'
    return {"manifest.json": json.dumps(manifest, indent=2).encode(), "pyproject.toml": project.encode(),
            "server.py": b"from game_assets.server import mcp\n\nmcp.run()\n",
            "icon.png": (ROOT / ".claude-plugin" / "icon.png").read_bytes(), "LICENSE": (ROOT / "LICENSE").read_bytes()}


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "game-assets.mcpb"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files().items():
            z.writestr(name, data)
    print(f"{out}: {out.stat().st_size // 1024} KB")
