"""Cleans up after the tool: copies on the disk that nobody used for a while, placeholders kept for undo that were swapped long ago, and the lists of all sources in the memory of a session that sits idle.
Only what can be fetched or made again. Art in a game, keys, labels, tastes and the user's own library are somewhere else and never touched."""
import gc
import os
import threading
import time

from . import CACHE, languages, net, packs, sources, undo

DAY = 86400
UNUSED = 30 * DAY
MOST = 2 * 2**30  # bytes in the cache folder; over it the longest unused go first, down to three quarters
IDLE = 15 * 60  # seconds without a tool
_state = {"busy": 0, "last": 0.0, "holds": False, "watched": False}
_lock = threading.Lock()


def disk(now=None):
    """-> bytes taken out. Leaves alone what was used in the last day: another session can be reading it."""
    now, files = now or time.time(), []
    for folder, _, names in os.walk(CACHE):
        for name in names:
            path = os.path.join(folder, name)
            try:
                s = os.stat(path)
            except OSError:  # another session was quicker
                continue
            files.append((max(s.st_atime, s.st_mtime), s.st_size, path))
    total, gone = sum(size for _, size, _ in files), 0
    over = total > MOST
    for used, size, path in sorted(files):
        if now - used < DAY or now - used < UNUSED and not (over and total - gone > MOST * 3 / 4):
            break
        try:
            os.unlink(path)
            gone += size
        except OSError:  # in use, or gone already
            pass
    return gone


def _daily():
    """The same once a day, for all sessions on this computer together."""
    done = CACHE.parent / "tidied"
    try:
        if done.exists() and time.time() - done.stat().st_mtime < DAY:
            return
        net.write_atomic(done, b"")  # first, so that no other session starts too
        disk()
        undo.too_old()
    except OSError:
        pass


def memory():
    """Lets go of every list the sources read. The next search reads them again."""
    for holder in (sources, packs, languages, *(type(s) for s in sources.SOURCES.values())):
        for name in dir(holder):
            if clear := getattr(getattr(holder, name), "cache_clear", None):
                clear()
    for s in sources.SOURCES.values():
        s.forget()
    net._lists.clear()
    packs._walked.clear()
    gc.collect()


def _watch():
    while True:
        _daily()  # each time round: a session can stay open for days
        time.sleep(60)
        with _lock:  # held while it lets go, so no search starts in the middle
            if _state["holds"] and not _state["busy"] and time.monotonic() - _state["last"] > IDLE:
                _state["holds"] = False
                memory()


class used:
    """Around every tool."""

    def __enter__(self):
        with _lock:
            _state["busy"] += 1
            _state["holds"] = True
            if not _state["watched"]:
                _state["watched"] = True
                threading.Thread(target=_watch, daemon=True).start()

    def __exit__(self, *_):
        with _lock:
            _state["busy"] -= 1
            _state["last"] = time.monotonic()
