"""A page in the user's own browser to look through art, listen to sounds and place what fits.

It listens on this computer only. Every request needs the secret the page was given when it started and the right Host, so another website
open in the same browser can neither read from it nor place anything. Only a tab of VS Code may show the page inside its own."""
import base64
import hashlib
import html
import io
import json
import mimetypes
import re
import secrets
import socketserver
import threading
import webbrowser
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import CACHE, AssetError, alike, labels, net, play, preview, sheets, sources

RULE = ("default-src 'self'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; img-src 'self' blob:; connect-src 'self' blob:; worker-src 'self' blob:; "
        "frame-ancestors vscode-webview: vscode-file:")
ALONE = "default-src 'none'; script-src 'unsafe-eval' 'wasm-unsafe-eval'"  # for ktx2_worker.js: may run text as code, may not load or send anything
PICTURES = CACHE / "browse"
LOOK = Path(__file__).parent / "look.min.js"  # the 3D view, built from tools/look
DECODERS = {f.name: f for f in (Path(__file__).parent / "decoders").glob("*_*")}  # for compressed models
# Names for the list of sites, where the first words of what asset_sources says about one are not its name.
_CALLED = {"opengameart_by": "OpenGameArt, asks for credit", "godotstore": "Godot's Asset Store", "kenney3d": "Kenney's 3D kits", "motion100": "100STYLE", "quaternius3d": "Quaternius, more kits",
           "iconify": "Iconify's icon sets", "github": "Art on GitHub", "library": "Your own packs", "themet": "The Met", "cleveland": "Cleveland Museum of Art"}
_drawing = threading.Lock()  # one Blender at a time


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # HTTPServer also looks up this computer's name, which can take a Mac half a minute
        self.server_name, self.server_port = self.server_address


def sites():
    """-> {source: its name for people}, by name"""
    names = {key: _CALLED.get(key) or re.split(r" \(|, |: | on Hugging|'s ", source.label)[0] for key, source in sources.SOURCES.items()}
    return dict(sorted(names.items(), key=lambda pair: pair[1].lower()))


def app(search, place, project=""):
    """search(words, kind, look, credit, no_ai, pack, like, page, source, color) -> dict; place(id, slot, replace, credit, cut, pieces, play) -> dict. Placing needs a project."""
    secret = secrets.token_urlsafe(24)
    page = (Path(__file__).parent / "browse.html").read_text(encoding="utf-8").replace("{{secret}}", secret).replace("{{project}}", "yes" if project else "")
    page = page.replace("{{sites}}", "".join(f'<option value="{html.escape(key)}">{html.escape(name)}</option>' for key, name in sites().items()))
    page = page.replace("{{colors}}", "".join(f"<option>{name.capitalize()}</option>" for name in alike.COLORS if name != "grey"))

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def answer(self, data, kind="application/json", status=200, rule=RULE):
            data = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, (dict, list)) else data
            self.send_response(status)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"),
                                ("Content-Security-Policy", rule)):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def allowed(self, given):
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}") and secrets.compare_digest(given.encode(), secret.encode())

        def do_GET(self):
            url = urlsplit(self.path)
            ask = {k: v[0] for k, v in parse_qs(url.query).items()}
            if not self.allowed(ask.get("key", "")):
                return self.answer({"error": "Open the address that game-assets printed."}, status=403)
            self.reply(lambda: self.get(url.path, ask))

        def do_POST(self):
            if not self.allowed(self.headers.get("X-Key", "")):
                return self.answer({"error": "Not allowed."}, status=403)
            if urlsplit(self.path).path != "/place" or not project:
                return self.answer({"error": "Start it with --project to place art."}, status=404)

            def put():
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size < 10_000:
                    raise AssetError("Nothing to place.")
                ask = json.loads(self.rfile.read(size))
                self.answer(place(str(ask["id"]), str(ask["slot"]).strip(), ask.get("replace") is True, ask.get("credit") is True, str(ask.get("cut", "")), str(ask.get("pieces", "")), str(ask.get("play", ""))))
            self.reply(put)

        def reply(self, work):
            try:
                work()
            except AssetError as e:
                self.answer({"error": str(e)}, status=400)
            except (KeyError, TypeError, ValueError):
                self.answer({"error": "That request makes no sense."}, status=400)
            except (BrokenPipeError, ConnectionError):  # the page was closed or searched again
                pass

        def get(self, path, ask):
            if path == "/":
                return self.answer(page.encode(), "text/html; charset=utf-8")
            if path == "/search":
                return self.answer(search(ask.get("words", ""), ask.get("kind", ""), ask.get("look", ""), ask.get("credit") == "yes", ask.get("no_ai") == "yes", ask.get("pack", ""), ask.get("like", ""), int(ask.get("page", 1)), ask.get("site", ""), ask.get("color", "")))
            if path == "/pictures":
                ids = json.loads(ask["ids"])
                if not isinstance(ids, list) or not 0 < len(ids) <= 8:
                    raise ValueError
                items, draw = [sources.find(str(i)) for i in ids], ask.get("draw") == "yes"
                with _drawing if draw else nullcontext():
                    made = preview.each(items, PICTURES, draw)
                return self.answer({i: {"picture": Path(m["picture"]).name} if "picture" in m else {"draw": True} if m["why"] == preview.TO_DRAW else m for i, m in made.items()})
            if path == "/picture":
                file = PICTURES / Path(ask["name"]).name
                return self.answer(file.read_bytes(), "image/png") if file.suffix == ".png" and file.is_file() else self.answer({"error": "No such picture."}, status=404)
            if path == "/sound":
                source, asset = sources.find(ask["id"])
                if asset.kind != "audio":
                    raise ValueError
                name, data = next(iter(source.fetch(asset, "", "1k").items()))
                kind = mimetypes.guess_type(name)[0] or ""
                return self.answer(data, kind if kind.startswith("audio/") else "application/octet-stream")
            if path == "/look.js":
                return self.answer(LOOK.read_bytes(), "text/javascript; charset=utf-8")
            if path == "/decoder":
                file = DECODERS[ask["name"]]
                return self.answer(file.read_bytes(), "application/wasm" if file.suffix == ".wasm" else "text/javascript; charset=utf-8", rule=ALONE if file.name == "ktx2_worker.js" else RULE)
            if path == "/surface":  # the maps of a surface, or a sky
                source, asset = sources.find(ask["id"])
                if asset.kind not in (*labels.PICTURES, "hdri"):  # a surface can be filed as another kind of picture
                    raise ValueError
                files = {Path(name).stem: (Path(name).suffix[1:].lower(), data) for name, data in source.fetch(asset, "", "2k" if asset.kind == "hdri" else "1k").items()
                         if Path(name).suffix[1:].lower() in (*sources.IMAGE_EXT, "hdr", "exr") and not name.endswith(".svg")}
                if files and asset.kind != "hdri" and not files.keys() & {"color", "matcap"}:  # one plain picture, whatever it is called
                    files = {"color": next(iter(files.values()))}
                if not files:
                    raise AssetError("there is no picture in it.")
                return self.answer({name: {"type": kind, "data": base64.b64encode(data).decode()} for name, (kind, data) in files.items()})
            if path == "/model":
                source, asset = sources.find(ask["id"])
                if asset.kind != "model":
                    raise ValueError
                with nullcontext() if "glb" in asset.formats else _drawing:  # others are turned into glb by Blender
                    files = sources.peek(source, asset, "glb", "1k")
                return self.answer(next(data for name, data in files.items() if name.endswith(".glb")), "model/gltf-binary")
            if path == "/sheet":
                source, asset = sources.find(ask["id"])
                files = play.from_gif(source.fetch(asset, "", "1k"))
                im, own = sheets.picture_in(files), sheets.stated(files)
                known = own[0] if own else sheets.hint(asset)
                cut = sheets.frame_of(im, known)
                if cut and cut[0] >= im.width and cut[1] >= im.height:
                    cut = None
                if how := " ".join(ask.get("cut", "").lower().split()):  # to pick pieces from it. auto: the way that seems right
                    size = cut or (asset.tile_px, asset.tile_px)
                    if how == "auto":
                        how = f"{size[0]}x{size[1]}" if all(size) else "drawings"
                    try:
                        found, take = sheets.cut_up(im, how, known)
                        said = {"cut": how, "pieces": found}
                        if "around" in how:
                            take(list(found)).save(data := io.BytesIO(), "PNG")
                            said["piece"] = base64.b64encode(data.getvalue()).decode()
                    except AssetError as e:  # the page still shows the picture, so the user can see what to ask for
                        said = {"cut": how, "pieces": {}, "why": str(e)}
                elif not cut:
                    raise AssetError("No frames found in this picture: it is one drawing, or they are not laid out evenly.")
                else:
                    said = {"frame": list(cut[:2]), "guess": not (own or asset.ref.get("frame"))}
                name = hashlib.sha256(f"{asset.id} whole".encode()).hexdigest()[:24] + ".png"
                im.save(data := io.BytesIO(), "PNG")
                PICTURES.mkdir(parents=True, exist_ok=True)
                net.write_atomic(PICTURES / name, data.getvalue())
                return self.answer(said | {"picture": name})
            self.answer({"error": "No such page."}, status=404)

    return Page, secret


def serve(search, place, project="", port=0, show=True):
    page, secret = app(search, place, project)
    try:
        server = Server(("127.0.0.1", port), page)
    except OSError as e:
        raise AssetError(f"Port {port} can't be used: {e.strerror}. Leave --port out to take a free one.") from e
    address = f"http://127.0.0.1:{server.server_address[1]}/?key={secret}"
    print(f"Look through the art at {address}\nOnly this computer can open it. Ctrl+C stops it.", flush=True)
    if show:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
