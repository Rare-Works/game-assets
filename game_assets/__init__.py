import os
from pathlib import Path

HOME = Path(os.environ.get("GAME_ASSETS_HOME") or Path.home() / ".game-assets")
CACHE = HOME / "cache"          # downloads and previews, safe to delete
LIBRARY = HOME / "library"      # optional: asset zips the user already has
MY_REPOS = HOME / "repos.json"  # GitHub repos added with source_add
LABELS = HOME / "labels.json"   # looks, views and so on added with asset_label


class AssetError(Exception):
    """A problem the agent should read and act on."""
