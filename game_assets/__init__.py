import os
from pathlib import Path

HOME = Path(os.environ.get("GAME_ASSETS_HOME") or Path.home() / ".game-assets")
CACHE = HOME / "cache"          # downloads and previews, safe to delete
LIBRARY = HOME / "library"      # optional: asset packs the user already has
FOLDERS = HOME / "folders.json"  # folders with packs somewhere else, added with `game-assets folder`
MY_REPOS = HOME / "repos.json"  # GitHub repos added with source_add
TASTES = HOME / "tastes.json"   # what the user likes, and the packs their games used
LABELS = HOME / "labels.json"   # looks, views and so on added with asset_label


class AssetError(Exception):
    """A problem the agent should read and act on."""
