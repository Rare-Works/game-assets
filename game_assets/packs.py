"""The packs a user already has: zips, plain folders and Unity packages, all read the way a zip is read."""
import hashlib
import os
import posixpath
import tarfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

from . import CACHE, AssetError, net

KINDS = (".zip", ".unitypackage")
_NOISE = {"node_modules", "__pycache__", "__MACOSX", "$RECYCLE.BIN", "System Volume Information"}
_walked = {}  # folder -> (when, {name: (size, changed)}); one search asks for the same folder thousands of times


def files_in(folder):
    """-> {path inside the folder: (size, changed)}, without hidden folders and links."""
    when, found = _walked.get(folder, (0, {}))
    if when and time.monotonic() - when < 2:
        return found
    found, todo = {}, [("", str(folder))]
    while todo:
        inside, path = todo.pop()
        try:
            with os.scandir(path) as entries:
                for e in entries:
                    name = f"{inside}{e.name}"
                    if e.name.startswith(".") or e.name in _NOISE or e.is_symlink() or e.is_junction():
                        continue
                    if e.is_dir():
                        todo.append((f"{name}/", e.path))
                    elif e.is_file():
                        found[name] = (e.stat().st_size, e.stat().st_mtime_ns)
        except OSError:  # a folder this user may not open must not hide the rest
            continue
    _walked[folder] = (time.monotonic(), found)
    return found


def changed(path):
    """Something that is different after the pack changed."""
    if path.is_dir():
        return hashlib.sha256(repr(sorted(files_in(path).items())).encode()).hexdigest()
    return path.stat().st_mtime_ns


class Folder:
    """A folder with the few parts of ZipFile that are used here. Only files it lists can be read, so no name leads out of it."""
    def __init__(self, path):
        self.path, self.files = path, files_in(path)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def namelist(self):
        return sorted(self.files)

    def getinfo(self, name):
        return SimpleNamespace(file_size=self.files[name][0])  # KeyError when it isn't there, like a zip

    def read(self, name):
        self.files[name]
        return (self.path / name).read_bytes()


def _unity(path, max_member):
    """A Unity package is a tar.gz that keeps each file under an id, with its real path in a file beside it. -> the same files as a zip in the cache."""
    key, state = hashlib.sha256(str(path).encode()).hexdigest()[:16], path.stat()
    out = CACHE / "unity" / f"{key}-{state.st_mtime_ns}-{state.st_size}.zip"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    with net.locked(out):
        if out.exists():
            return out
        part = out.with_suffix(".part")
        try:
            with tarfile.open(path, "r:gz") as tar, zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                members = {m.name.removeprefix("./"): m for m in tar if m.isfile()}
                taken = set()
                for name, m in members.items():
                    folder, _, last = name.rpartition("/")
                    if last != "pathname" or not (art := members.get(f"{folder}/asset")) or art.size > max_member or m.size > 4096:
                        continue
                    real = posixpath.normpath(tar.extractfile(m).read().decode("utf-8", "replace").split("\n")[0].strip().replace("\\", "/"))
                    if real.startswith(("/", "..")) or ":" in real or real in taken:
                        continue
                    taken.add(real)
                    with z.open(zipfile.ZipInfo(real), "w", force_zip64=True) as to, tar.extractfile(art) as of:
                        while chunk := of.read(2**20):
                            to.write(chunk)
        except (tarfile.TarError, EOFError, OSError, zipfile.BadZipFile) as e:
            part.unlink(missing_ok=True)
            raise AssetError(f"Can't open {path}: {e}") from e
        part.replace(out)
        for old in out.parent.glob(f"{key}-*.zip"):  # from before the package changed
            if old != out:
                old.unlink(missing_ok=True)
    return out


def opened(path, max_member):
    """The pack, to be used in a with block like a ZipFile."""
    if path.is_dir():
        return Folder(path)
    return zipfile.ZipFile(_unity(path, max_member) if path.suffix.lower() == ".unitypackage" else path)


def find(library, added, is_art):
    """-> {name: path} of every pack in the library folder and in the folders the user added. is_art tells whether a file makes a folder a pack."""
    found = {}

    def add(key, path):
        while key in found:
            key += "-2"
        found[key] = path
    for root, whole in [(library, False), *((f, True) for f in added)]:
        if not root.is_dir():
            continue
        inside = files_in(root)
        before = f"{root.name or 'folder'}/" if whole else ""
        for name in sorted(inside):
            if name.lower().endswith(KINDS):
                add(before + name.rsplit(".", 1)[0], root / name)
        loose = {name for name in inside if is_art(name)}
        if whole and any("/" not in name for name in loose):  # files right in it: one pack
            add(root.name or "folder", root)
            continue
        for child in sorted({name.partition("/")[0] for name in loose if "/" in name}):
            if before + child not in found:  # else it is the unpacked copy of a zip that is there too
                add(before + child, root / child)
    return found
