"""Loopback only. No model endpoints on the demo server."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import errno
import json
from .domain import dump
from .storage import load
from .stories import replay_story as run


def pilot_feed(root=Path("runs/live")):
    active = False
    if (root / "active").exists():
        import os

        try:
            os.kill(int((root / "active").read_text()), 0)
            active = True
        except (ValueError, OSError):
            pass
    frames = [
        load(p)
        for t in (10, 9)
        for method in ("B1", "E")
        if (p := root / f"pilot-{t}-{method}.json").exists()
    ]
    return dict(active=active, records=frames)


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'",
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path
        if path in ("/", "/replay.html"):
            source = "reports/dispatch/demo.html" if path == "/" else "reports/replay.html"
            data = Path(source).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/pilot":
            if self.headers.get("Host") not in (
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            ):
                return self.send_error(403)
            return self.respond(dump(pilot_feed()).encode(), "application/json")
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path in ("/frontier.svg", "/deadline.svg", "/recheck.svg"):
            return self.respond(Path("reports" + path).read_bytes(), "image/svg+xml")
        if path not in ("/index.html", "/ui.js", "/style.css"):
            return self.send_error(404)
        self.respond(
            Path("app" + path).read_bytes(),
            {"html": "text/html", "js": "text/javascript", "css": "text/css"}[path.split(".")[-1]],
        )

    def do_POST(self):
        if self.path != "/run" or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 32768:
                raise ValueError
            result = run(json.loads(self.rfile.read(n)))
            self.respond(dump(result).encode(), "application/json")
        except (ValueError, KeyError, TypeError, IndexError, OverflowError) as error:
            self.respond(dump({"error": str(error)[:160]}).encode(), "application/json")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        print(f"端口 {args.port} 已占用，已自动选择空闲端口。", flush=True)
    print(f"AisleGuard http://127.0.0.1:{server.server_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
