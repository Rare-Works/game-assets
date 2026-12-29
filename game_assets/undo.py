"""Keeps the art a slot held before it was swapped, so a swap can be looked at again and turned around.
It lies on this computer and outside the game, so old art is never committed or shipped by accident."""
import hashlib
import io
import json
import shutil
import time
import zipfile
from contextlib import contextmanager

from . import HOME, AssetError, labels, net
from .sources import AUDIO_EXT, IMAGE_EXT, MODEL_EXT, Asset, Source

KEPT = HOME / "swapped"
MOST = 5  # for each slot
ROOM = 2 * 2**30  # bytes for all games together
AGE = 90 * 86400 * 10**9  # for placeholders, which can be fetched again. Final art has no time limit
_FILES = "files/"


def _folder(root, slot):
    return KEPT / hashlib.sha256(str(root).encode()).hexdigest()[:16] / slot.replace("/", ".")


def _when(path):
    return int(path.stem.partition("-")[0])


def _out_first(path):
    """Final art goes last: a placeholder can be fetched again, what someone made perhaps not."""
    return path.stem.endswith("-final"), _when(path)


def earlier(root, slot):
    """What the slot held before, the newest first."""
    return sorted(_folder(root, slot).glob("*.zip"), key=_when, reverse=True)


def read(path):
    """-> (its record in game-assets.json, {path in the game: bytes})"""
    try:
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read("record.json")), {n.removeprefix(_FILES): z.read(n) for n in z.namelist() if n.startswith(_FILES)}
    except (OSError, zipfile.BadZipFile, KeyError, ValueError) as e:
        raise AssetError(f"The art kept in {path} can't be read: {e}. Nothing was changed. Without that file, the others of this slot still work.") from e


def _same(entry, own):
    return sorted(entry["files"][rel] for rel in own)


def _holds(path, same):
    """Whether it is that art, or can't be read any more: neither is worth its room."""
    try:
        entry = read(path)[0]
    except AssetError:
        return True
    return _same(entry, entry["own"]) == same


def _drop(paths):
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:  # another session reads it right now: next time
            pass


def _make_room(new):
    _drop(sorted((p for p in new.parent.glob("*.zip") if p != new), key=_out_first)[:-(MOST - 1)])
    sizes = {p: p.stat().st_size for p in KEPT.glob("*/*/*.zip") if p.exists()}
    total = sum(sizes.values())
    for path in sorted(sizes.keys() - {new}, key=_out_first):
        if total <= ROOM:
            break
        total -= sizes[path]
        _drop([path])


@contextmanager
def keeping(root, slot, entry, own, contents, folder, taken=None):
    """Around a swap: keeps what the slot holds until now, and lets go of it again when the swap fails.
    own: the slot's own files, without copies that can be made again. contents: {path in the game: bytes} of all that is there.
    folder: where files of its kind are now, because a look that is picked moves. taken: the kept one that goes back into the game."""
    same = _same(entry, own)
    path = _folder(root, slot) / f"{time.time_ns()}{'-final' if entry['status'] == 'final' else ''}.zip"
    with zipfile.ZipFile(data := io.BytesIO(), "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        z.writestr("record.json", json.dumps(entry | {"own": own, "folder": folder, "game": str(root)}))
        for rel, content in contents.items():
            z.writestr(_FILES + rel, content)
    net.write_atomic(path, data.getvalue())
    try:
        yield
    except BaseException:
        _drop([path])
        raise
    _drop([p for p in earlier(root, slot) if p == taken or p != path and _holds(p, same)])  # the same art once
    try:
        _make_room(path)
    except OSError:  # another session took one out at the same time. The swap itself is done
        pass


def moved(root, slots):
    """{slot: its new name}: a look was picked or got another name, and what its slots held before goes along."""
    for old, new in slots.items():
        for path in earlier(root, old):
            try:
                (there := _folder(root, new)).mkdir(parents=True, exist_ok=True)
                path.replace(there / path.name)
            except OSError:  # the look has moved by now, and that is what counts
                pass


def too_old(now=None):
    """Takes out placeholders that were swapped long ago. Runs once a day, so also what a deleted game left behind goes."""
    _drop([p for p in KEPT.glob("*/*/*.zip") if not p.stem.endswith("-final") and (now or time.time_ns()) - _when(p) > AGE])


def games(root=None):
    """[(the game's folder, its kept files)], of one game or of all"""
    out = []
    for folder in [_folder(root, "x").parent] if root else sorted(KEPT.glob("*")):
        if files := sorted(folder.glob("*/*.zip"), key=_when):
            try:
                name = read(files[-1])[0].get("game", "")
            except AssetError:
                name = ""
            out.append((name or str(root or folder), files))
    return out


def clear(files):
    """-> how many are still there, because another program holds them"""
    _drop(files)
    for folder in {p.parent for p in files} | {p.parent.parent for p in files}:
        if folder.is_dir() and not any(p.is_file() for p in folder.rglob("*")):
            shutil.rmtree(folder, ignore_errors=True)
    return sum(p.exists() for p in files)


class Shelf(Source):
    """Art of one slot, as a source the preview can draw: what the game has now, and what it had before."""
    name = "swapped"

    def __init__(self):
        self.files = {}

    def add(self, entry, own, contents, said):
        files = {rel.rpartition("/")[2]: contents[rel] for rel in own if rel in contents}
        ext = {f.rpartition(".")[2].lower() for f in files}
        kind = "model" if ext & set(MODEL_EXT) else "audio" if ext & set(AUDIO_EXT) else "font" if ext & set(labels.FONT_EXT) else entry["kind"]
        if kind == "model" and len(files) == 1:
            files = {f"model.{next(iter(ext))}": next(iter(files.values()))}
        asset = Asset("swapped:" + hashlib.sha256("".join(_same(entry, own)).encode()).hexdigest()[:16], self.name, entry["title"], "sprite" if kind == "effect" else kind, entry["author"], "",
                      pack=said, formats=sorted(ext))
        self.files[asset.id] = files
        return self, asset

    def thumb(self, asset):
        files = self.files[asset.id]
        if asset.kind == "model":
            return None
        pictures = [f for f in files if asset.kind == "font" or f.lower().endswith((*IMAGE_EXT, "hdr", "exr"))]
        return files[min(pictures, key=lambda f: (not f.startswith("color."), f))] if pictures else next(iter(files.values()))

    def fetch(self, asset, fmt, resolution):
        return self.files[asset.id]
