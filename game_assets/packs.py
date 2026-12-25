"""The packs a user already has: zips, plain folders and Unity packages, all read the way a zip is read."""
import gzip
import hashlib
import os
import posixpath
import shutil
import tarfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

from . import CACHE, AssetError, net

KINDS = (".zip", ".unitypackage")
_NOISE = {"node_modules", "__pycache__", "__MACOSX", "$RECYCLE.BIN", "System Volume Information"}
SPARE = 2**30  # bytes that stay free on the drive
_walked = {}  # folder -> (when, {name: (size, changed)}, a hash of that); one search asks for the same folder thousands of times


def files_in(folder):
    """-> {path inside the folder: (size, changed)}, without hidden folders and links."""
    return _walk(folder)[1]


def _walk(folder):
    if (known := _walked.get(folder)) and time.monotonic() - known[0] < 2:
        return known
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
    known = _walked[folder] = (time.monotonic(), found, hashlib.sha256(repr(sorted(found.items())).encode()).hexdigest())
    return known


def changed(path):
    """Something that is different after the pack changed."""
    if path.is_dir():
        return _walk(path)[2]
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
        net.used(out)
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    with net.locked(out):
        if out.exists():
            return out
        part, plain = out.with_suffix(".part"), out.with_suffix(".tar")
        try:
            with gzip.open(path) as of, plain.open("wb") as to:  # unpacked first: a path comes after its file, and going back in a gz means starting over
                room = shutil.disk_usage(plain.parent).free // 2  # the zip made from it needs the other half
                while chunk := of.read(2**20):
                    if (room := room - len(chunk)) < SPARE:
                        raise AssetError(f"Not enough free space on the drive to open {path}.")
                    to.write(chunk)
            with tarfile.open(plain, "r:") as tar, zipfile.ZipFile(part, "w", compresslevel=1) as z:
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
                    info = zipfile.ZipInfo(real)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with z.open(info, "w", force_zip64=True) as to, tar.extractfile(art) as of:
                        shutil.copyfileobj(of, to, 2**20)
        except (tarfile.TarError, EOFError, OSError, zipfile.BadZipFile) as e:
            part.unlink(missing_ok=True)
            raise AssetError(f"Can't open {path}: {e}") from e
        finally:
            plain.unlink(missing_ok=True)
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
