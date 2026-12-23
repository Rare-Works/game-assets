"""A page in the user's own browser to look through art, listen to sounds and place what fits.

It listens on this computer only. Every request needs the secret the page was given when it started and the right Host, so another website
open in the same browser can neither read from it nor place anything. Only a tab of VS Code may show the page inside its own."""
import json
import mimetypes
import secrets
import socketserver
import threading
import webbrowser
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import CACHE, AssetError, preview, sources

PICTURES = CACHE / "browse"
_drawing = threading.Lock()  # one Blender at a time


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # HTTPServer also looks up this computer's name, which can take a Mac half a minute
        self.server_name, self.server_port = self.server_address


def app(search, place, project=""):
    """search(words, kind, look, credit, no_ai, pack, page) -> dict; place(id, slot, replace, credit) -> dict. Placing needs a project."""
    secret = secrets.token_urlsafe(24)
    page = (Path(__file__).parent / "browse.html").read_text(encoding="utf-8").replace("{{secret}}", secret).replace("{{project}}", "yes" if project else "")

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def answer(self, data, kind="application/json", status=200):
            data = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, (dict, list)) else data
            self.send_response(status)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"),
                                ("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self'; frame-ancestors vscode-webview: vscode-file:")):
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
                self.answer(place(str(ask["id"]), str(ask["slot"]).strip(), ask.get("replace") is True, ask.get("credit") is True))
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
                return self.answer(search(ask.get("words", ""), ask.get("kind", ""), ask.get("look", ""), ask.get("credit") == "yes", ask.get("no_ai") == "yes", ask.get("pack", ""), int(ask.get("page", 1))))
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
