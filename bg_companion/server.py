from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .card_db import default_database
from .simulator import simulate
from .tracker import LiveTracker


ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = ROOT / "web"


class CompanionServer(ThreadingHTTPServer):
    def __init__(self, address, handler, tracker: LiveTracker):
        super().__init__(address, handler)
        self.tracker = tracker


class Handler(BaseHTTPRequestHandler):
    server: CompanionServer

    def log_message(self, format: str, *args) -> None:
        return

    def _json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self._json(self.server.tracker.snapshot())
            return
        if parsed.path == "/api/cards":
            query = parse_qs(parsed.query)
            cards = default_database()
            self._json(
                {
                    "build": cards.build,
                    "cards": cards.search(
                        query.get("q", [""])[0],
                        int(query.get("tier", ["0"])[0] or 0),
                        query.get("race", [""])[0],
                    ),
                }
            )
            return
        relative = "index.html" if parsed.path == "/" else parsed.path.lstrip("/")
        target = (WEB_ROOT / relative).resolve()
        if WEB_ROOT not in target.parents and target != WEB_ROOT:
            self.send_error(403)
            return
        if not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/simulate":
            self.send_error(404)
            return
        try:
            length = min(1_000_000, int(self.headers.get("Content-Length", "0")))
            payload = json.loads(self.rfile.read(length))
            self._json(simulate(payload))
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self._json({"error": str(error)}, 400)


def run_server(host: str, port: int, log_path: Path | None = None) -> None:
    tracker = LiveTracker(log_path)
    tracker.start()
    server = CompanionServer((host, port), Handler, tracker)
    try:
        print(f"Battlegrounds Companion: http://{host}:{port}")
        print("只在本机读取 Power.log；按 Ctrl+C 退出。")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nBattlegrounds Companion 已退出。")
    finally:
        tracker.stop()
        server.server_close()
