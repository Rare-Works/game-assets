"""Every download goes through here: HTTPS, named hosts only, size capped, cached."""
import email.utils
import hashlib
import http.client
import json
import math
import os
import selectors
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from contextlib import contextmanager

from . import CACHE, HOME, AssetError, keys

if os.name == "nt":
    import msvcrt
else:
    import fcntl

# Poly Haven's API terms ask for a user agent that names the software.
USER_AGENT = "game-assets-mcp (MCP server that finds CC0 game assets, used by AI agents)"
ALLOWED = {
    "api.polyhaven.com", "dl.polyhaven.org", "cdn.polyhaven.com", "polyhaven.com",
    "ambientcg.com", "docs.ambientcg.com", "acg-media.struffelproductions.com", "acg-download.struffelproductions.com",
    "api.github.com", "codeload.github.com", "raw.githubusercontent.com", "media.githubusercontent.com", "quaternius.com", "api.poly.pizza", "static.poly.pizza",
    "openassets.antgames.ai", "openvfx.ai", "mint.gg", "cdn.mint.gg", "api.si.edu", "3d-api.si.edu", "ids.si.edu",
    "arweave.net", "dweb.link", "gateway.pinata.cloud", "huggingface.co",
    "openaccess-api.clevelandart.org", "openaccess-cdn.clevelandart.org",
    "3dassets.dev", "cdn.3dassets.dev", "api.spritefetch.dev", "3d-api.freegameui.net", "polyfork.dev",
    "grab3d.com", "gobkit.com", "api.icosa.gallery", "s3.us-east-005.backblazeb2.com", "web.archive.org",  # Icosa keeps its files on the last two
    "store.godotengine.org", "fra1.digitaloceanspaces.com",  # Godot's store and where it keeps its files
    "github.com", "release-assets.githubusercontent.com",  # files of a release, and where GitHub keeps them
    "lazytextures.net", "www.lazytextures.com", "www.texturecan.com",
    "api.itch.io", "api.sketchfab.com", "media.sketchfab.com", "sketchfab-prod-media.s3.amazonaws.com",
    "www.autosprite.io", "pub-63ab27389d044634a73e89c1a0c6d4a6.r2.dev",  # AutoSprite's pages and where it keeps its files
    "horrd.com", "poly.hoze.studio", "assets.hoze.studio", "gameassets.co",  # Hoze keeps its files on the second one
    "pypi.org",  # only to see whether a newer version of this tool is out
    "collectionapi.metmuseum.org", "images.metmuseum.org", "images2.metmuseum.org",
}
# These send every file from a subdomain named after its content; Hugging Face sends its files from its own CDN.
ALLOWED_PARENTS = (".arweave.net", ".ipfs.dweb.link", ".hf.co")
# robots.txt on both sites names and blocks AI agents (read 2026-12-19). Do not add them to ALLOWED.
REFUSED = {"kenney.nl", "opengameart.org"}
# host: (environment variable, header, key used when none is set, what the header says before the key)
KEYED = {"api.poly.pizza": ("POLY_PIZZA_API", "x-auth-token", "", ""), "static.poly.pizza": ("POLY_PIZZA_API", "x-auth-token", "", ""),
         "api.si.edu": ("SMITHSONIAN_API", "x-api-key", "DEMO_KEY", ""), "api.sketchfab.com": ("SKETCHFAB_API", "Authorization", "", "Token "),
         "api.itch.io": ("ITCH_API", "Authorization", "", "Bearer ")}
MAX_BYTES = 400 * 1024 * 1024
_light = threading.local()  # .now: what light() allows in this thread, as {"left": bytes, "end": time.monotonic()}


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in REFUSED):
        raise AssetError(f"{host} does not allow AI agents. A person can download the pack in a browser and put the zip in the library folder.")
    if parts.scheme != "https" or not (host in ALLOWED or host.endswith(ALLOWED_PARENTS)):
        raise AssetError(f"Refused to fetch from {host or url}: not an approved source.")


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


NEXT_TRY, GIVE_UP = 0.3, 20  # seconds until another try begins beside the ones that don't answer yet, and until all have had their time


def _connect(address, timeout, source_address=None):
    """The first try that gets an answer, as browsers do it: an address can be dead, and in a burst of searches a single try can get lost.
    Waiting for that one alone took 4 seconds each time, and made good sites look slow."""
    found = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    first = [a for a in found if a[0] == found[0][0]]
    other = [a for a in found if a[0] != found[0][0]]
    in_turn = [a for n in range(max(len(first), len(other))) for a in (*first[n:n + 1], *other[n:n + 1])]
    todo, why = iter((in_turn * 4)[:max(4, len(in_turn))]), None  # every address, and at least four tries
    end, more = time.monotonic() + GIVE_UP, True
    with selectors.DefaultSelector() as waiting:
        try:
            while more or waiting.get_map():
                if more and (one := next(todo, None)):
                    sock = socket.socket(*one[:3])
                    try:
                        sock.setblocking(False)
                        if source_address:
                            sock.bind(source_address)
                        sock.connect_ex(one[4])
                        waiting.register(sock, selectors.EVENT_WRITE)
                    except OSError as e:
                        why = e
                        sock.close()
                        continue
                else:
                    more = False
                left = end - time.monotonic()
                if left <= 0:
                    break
                for key, _ in waiting.select(min(NEXT_TRY, left) if more else left):
                    waiting.unregister(sock := key.fileobj)
                    if not (code := sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)):
                        sock.settimeout(timeout)
                        return sock
                    why = OSError(code, os.strerror(code))
                    sock.close()
        finally:
            for key in list((waiting.get_map() or {}).values()):
                key.fileobj.close()
    raise why or TimeoutError(f"{address[0]} does not answer")


class _Connection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Connection, req)


_opener = urllib.request.build_opener(_Redirects, _Https)


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        for wait in (0.05, 0.2, 0.5, 1, 0):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: another agent's server has the file open right now
                if not wait:
                    raise
                time.sleep(wait)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _try_lock(file):
    try:
        if os.name == "nt":
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


@contextmanager
def locked(what):
    """One change at a time to a game or a file: an agent can make several calls at once, and a second agent has its own server. The system frees it after a crash."""
    path = HOME / "locks" / hashlib.sha256(str(what).encode()).hexdigest()[:16]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        end = time.monotonic() + 60
        while not _try_lock(f):
            if time.monotonic() > end:
                raise AssetError(f"Another change to {what} is still running. Try again in a moment.")
            time.sleep(0.05)
        yield  # closing the file frees the lock


def _cached(url):
    return CACHE / "http" / hashlib.sha256(url.encode()).hexdigest()


def kept(url, max_age=None):
    """Whether get() would answer from its cache."""
    path = _cached(url)
    return path.exists() and (max_age is None or (max_age > 0 and time.time() - path.stat().st_mtime < max_age))


def used(path):
    """Notes that a copy was used today, for tidy.py. Windows doesn't keep that by itself. When it was written stays as it is: max_age goes by that."""
    try:
        s = path.stat()
        if time.time() - max(s.st_atime, s.st_mtime) > 43200:
            os.utime(path, ns=(time.time_ns(), s.st_mtime_ns))
    except OSError:  # it can be read-only, or gone since
        pass


@contextmanager
def light(most, end):
    """What is downloaded in here is only looked at: together no more than this many bytes, and not after end (time.monotonic())."""
    _light.now = {"left": most, "end": end}
    try:
        yield
    finally:
        _light.now = None


def _read(r, url, most):
    """At most this many bytes and one more, or less within light()."""
    now = getattr(_light, "now", None)
    if not now:
        return r.read(most + 1)
    if int(r.headers.get("Content-Length") or 0) > now["left"]:
        raise AssetError(f"{url} is too big to only look at.")
    parts, got = [], 0
    while got <= most and (part := r.read(min(2**18, most + 1 - got))):
        parts.append(part)
        got += len(part)
        now["left"] -= len(part)
        if now["left"] < 0 or time.monotonic() > now["end"]:
            raise AssetError(f"{url} is too big or too slow to only look at.")
    return b"".join(parts)


class Later(AssetError):
    """The site was asked too often and said how long to wait."""
    def __init__(self, url, wait):
        self.wait = math.ceil(wait)
        long = f"{self.wait} seconds" if wait < 120 else f"{math.ceil(wait / 60)} minutes" if wait < 7200 else f"{math.ceil(wait / 3600)} hours"
        super().__init__(f"Download failed: {url}: HTTP Error 429: {urllib.parse.urlsplit(url).hostname} gives no more for now. It says to try again in {long}.")


LONGEST_WAIT = 25 * 3600  # a limit for a day ends within one


def _rest_note(url):
    """Where it is kept how long a site asked to be left alone. A limit on models says nothing about pictures and lists, so each ending has its own."""
    parts = urllib.parse.urlsplit(url)
    return CACHE / "rest" / f"{parts.hostname}{os.path.splitext(parts.path)[1][:8].lower()}"


def _left_alone(url):
    try:
        until = float(_rest_note(url).read_text())
    except (OSError, ValueError):
        return
    if 0 < (wait := until - time.time()) <= LONGEST_WAIT:
        raise Later(url, wait)


def _asks_to_wait(url, e):
    """Later, when the site's answer says how long to wait. It is written down: the next command is a run of its own."""
    says = (e.headers.get("Retry-After") or "").strip() if getattr(e, "code", 0) == 429 and e.headers else ""
    try:
        wait = float(says) if says.isdigit() else email.utils.parsedate_to_datetime(says).timestamp() - time.time()
    except ValueError:
        return None
    if wait <= 0:
        return None
    wait = min(wait, LONGEST_WAIT)
    write_atomic(_rest_note(url), str(time.time() + wait).encode())
    return Later(url, wait)


def _failed(url, e):
    return _asks_to_wait(url, e) or AssetError(f"Download failed: {url}: {e}")


def get(url, max_age=None, keep=True):
    """Bytes at url. max_age: seconds a cached copy stays good; None keeps it for good. keep=False never reads or writes a copy, for links that are only good for a moment."""
    check_url(url)
    path = _cached(url)
    # max_age=0 never reads the cache: on Windows a file written a moment ago can look newer than time.time()
    if keep and kept(url, max_age):
        data = path.read_bytes()
        used(path)
        return data
    _left_alone(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if keyed := KEYED.get(urllib.parse.urlsplit(url).hostname):
        name, header, default, before = keyed
        if key := keys.get(name) or default:
            request.add_unredirected_header(header, before + key)  # never sent on to another host
    if urllib.parse.urlsplit(url).path.endswith(".json"):  # a catalog can be 35 MB, and a tenth of that packed
        request.add_header("Accept-Encoding", "gzip")
    try:
        with _opener.open(request, timeout=60) as r:
            data, size, packed = _read(r, url, MAX_BYTES), int(r.headers.get("Content-Length") or 0), r.headers.get("Content-Encoding") == "gzip"
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
        raise _failed(url, e) from e
    if len(data) > MAX_BYTES:
        raise AssetError(f"{url} is over {MAX_BYTES // 2**20} MB. Pick a lower resolution.")
    if len(data) < size:
        raise AssetError(f"Download cut off: {url}. Try again.")
    if packed:
        data = _unpacked(data, url)
    if keep:
        write_atomic(path, data)
    return data


def _unpacked(data, url):
    """What a site sent as gzip, never more than MAX_BYTES of it."""
    try:
        unzip = zlib.decompressobj(31)
        out = unzip.decompress(data, MAX_BYTES + 1)
    except zlib.error as e:
        raise AssetError(f"Damaged download: {url}. Try again.") from e
    if len(out) > MAX_BYTES:
        raise AssetError(f"{url} is over {MAX_BYTES // 2**20} MB.")
    if not unzip.eof:
        raise AssetError(f"Download cut off: {url}. Try again.")
    return out


def get_range(url, start, size, known_as=""):
    """size bytes of the file at url from start, by a range request: one file out of a zip of gigabytes. Kept for good, so url must name a fixed version.
    known_as: the name of that version, when the url is a link that is only good for a moment."""
    check_url(url)
    if size > MAX_BYTES:
        raise AssetError(f"{url} part is over {MAX_BYTES // 2**20} MB.")
    path = _cached(f"{known_as or url}#{start}+{size}")
    if path.exists():
        used(path)
        return path.read_bytes()
    _left_alone(url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={start}-{start + size - 1}"})
    try:
        with _opener.open(request, timeout=60) as r:
            if r.status != 206:
                raise AssetError(f"{url} does not send part of a file.")
            data = _read(r, url, size)
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
        raise _failed(url, e) from e
    if len(data) != size:
        raise AssetError(f"Download cut off: {url}. Try again.")
    write_atomic(path, data)
    return data


def size(url, known_as=""):
    """How long the file at url is, asked with a range request of one byte: a signed link for reading refuses a HEAD request."""
    check_url(url)
    path = _cached(f"{known_as or url}#size")
    if path.exists():
        used(path)
        return int(path.read_bytes())
    _left_alone(url)
    try:
        with _opener.open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"}), timeout=60) as r:
            total = (r.headers.get("Content-Range") or "").rpartition("/")[2]
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
        raise _failed(url, e) from e
    if not total.isdigit():
        raise AssetError(f"{url} does not send part of a file.")
    write_atomic(path, total.encode())
    return int(total)


def side_by_side(work, items, at_once, seconds=None):
    """[work(item), ...] with this many at a time. Unlike an executor's threads, these never keep a finished command open.
    seconds: how long all of them together may take. What is not there by then is None, and no more are begun."""
    items = list(items)
    out, errors, left = [None] * len(items), [], iter(range(len(items)))
    lock, end = threading.Lock(), time.monotonic() + seconds if seconds else math.inf
    limit = getattr(_light, "now", None)

    def run():
        _light.now = limit
        while not errors and time.monotonic() < end:
            with lock:
                n = next(left, None)
            if n is None:
                return
            try:
                out[n] = work(items[n])
            except Exception as e:
                errors.append(e)
    threads = [threading.Thread(target=run, daemon=True) for _ in range(min(at_once, len(items)))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0, end - time.monotonic()) if seconds else None)
    if errors:
        raise errors[0]
    return list(out)


def get_json(url, max_age=None, keep=True):
    try:
        return json.loads(get(url, max_age) if keep else get(url, keep=False))
    except ValueError as e:
        _cached(url).unlink(missing_ok=True)
        raise AssetError(f"{url} did not answer with data. Try again later.") from e


_lists = {}  # {url: (when its copy was written, what is in it)}


def get_list(url, max_age):
    """get_json for the whole list of a site, which every search goes through: read from the disk once, not for each word. Don't change what it gives."""
    path = _cached(url)
    if url in _lists and kept(url, max_age) and _lists[url][0] == path.stat().st_mtime_ns:
        return _lists[url][1]
    data = get_json(url, max_age)
    if path.exists():
        _lists[url] = path.stat().st_mtime_ns, data
    return data
