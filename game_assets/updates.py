"""Says when a newer version is out. It only says so: nothing is updated, and nothing about the user or the game is sent."""
import json
import os
import re
import sys
import threading
import time
import tomllib
from importlib import metadata
from pathlib import Path

from . import AssetError, net

OFF = "GAME_ASSETS_NO_UPDATE_CHECK"
RELEASES = "https://pypi.org/pypi/game-assets/json"
DAY = 86400
ROOT = Path(__file__).resolve().parent.parent

_lock = threading.Lock()
_state = {"looked": None, "newest": "", "told": None, "thread": None}  # looked and told: when, on the monotonic clock


def _numbers(version):
    """(0, 56, 0), or () for anything that is not a plain release"""
    return tuple(map(int, version.split("."))) if re.fullmatch(r"\d+(\.\d+)*", version) else ()


def ours():
    """The version that is running. In a copy of the repo its own file says it: what was installed from it can be older."""
    try:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        if project["name"] == "game-assets":
            return project["version"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        return metadata.version("game-assets")
    except metadata.PackageNotFoundError:
        return ""


def how():
    """How to update, for the way this copy was installed."""
    plugin = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if plugin and ROOT == Path(plugin).resolve():
        return "in Claude Code: /plugin, the Marketplaces tab, the marketplace it came from, Update marketplace, then /reload-plugins. Auto-update can be turned on in the same place"
    if os.environ.get("GAME_ASSETS_FROM") == "mcpb":
        return "download https://github.com/Rare-Works/game-assets/releases/latest/download/game-assets.mcpb and open it"
    if (ROOT / ".git").exists():
        return f"git pull in {ROOT}, then restart the app that uses it"
    if "archive-v0" in Path(sys.prefix).parts:  # where uvx keeps what it runs
        return "start it with `uvx game-assets@latest` (with @latest it gets the newest version at each start), then restart the app that uses it"
    return "see https://github.com/Rare-Works/game-assets#staying-up-to-date"


def _read(get):
    try:
        newest = json.loads(get())["info"]["version"]
        if _numbers(newest):
            _state["newest"] = newest
    except (AssetError, OSError, ValueError, KeyError, TypeError):  # offline, or an answer that makes no sense: nothing to say
        pass


def _look():
    _read(lambda: net.get(RELEASES, max_age=DAY))


def look():
    """Looks for a newer version, at most once a day and beside the work, so no answer waits for it."""
    if os.environ.get(OFF):
        return
    with _lock:
        now = time.monotonic()
        if _state["looked"] is not None and now - _state["looked"] < DAY:
            return
        _state["looked"] = now
        _read(net._cached(RELEASES).read_bytes)  # what an earlier look found, however old: this one can end after the answer
        _state["thread"] = threading.Thread(target=_look, daemon=True)
        _state["thread"].start()


def note(wait=0):
    """One line when a newer version is out, once a day at most; "" otherwise. wait: seconds a look that still runs gets, for a command that ends after this."""
    if os.environ.get(OFF):
        return ""
    if wait and _state["thread"]:
        _state["thread"].join(wait)
    with _lock:
        newest, mine, now = _state["newest"], ours(), time.monotonic()
        if not newest or not _numbers(mine) or _numbers(newest) <= _numbers(mine) or (_state["told"] is not None and now - _state["told"] < DAY):
            return ""
        _state["told"] = now
    return f"game-assets {newest} is out, and this is {mine}. Tell the user, who decides. To update: {how()}. (Said once; {OFF}=1 turns this off.)"
