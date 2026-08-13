from __future__ import annotations

import json
import mimetypes
import re
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from .card_db import default_database
from .simulator import simulate
from .tracker import LiveTracker


ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = ROOT / "web"
IMAGE_CACHE = Path.home() / "Library/Caches/Battlegrounds Companion/card-images"
BUNDLED_IMAGE_ROOT = ROOT / "assets" / "card-images"
CARD_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")
IMAGE_KINDS = {
    "tile": "https://art.hearthstonejson.com/v1/tiles/{card_id}.png",
    "normal": "https://art.hearthstonejson.com/v1/bgs/latest/zhCN/256x/{card_id}.png",
    "golden": "https://art.hearthstonejson.com/v1/256x/{card_id}.jpg",
}
IMAGE_DOWNLOAD_LIMIT = threading.BoundedSemaphore(3)
IMAGE_FILE_LOCKS: dict[str, threading.Lock] = {}
IMAGE_FILE_LOCKS_GUARD = threading.Lock()


@lru_cache(maxsize=1)
def image_manifest() -> dict:
    for root in (BUNDLED_IMAGE_ROOT, IMAGE_CACHE):
        try:
            return json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def card_payload(card: dict) -> dict:
    payload = dict(card)
    payload["golden_image_variant"] = image_manifest().get("golden", {}).get(card.get("card_id", ""), {}).get("variant", "card")
    return payload


def image_file_lock(path: Path) -> threading.Lock:
    key = str(path)
    with IMAGE_FILE_LOCKS_GUARD:
        return IMAGE_FILE_LOCKS.setdefault(key, threading.Lock())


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

    def _card_image(self, card_id: str, kind: str) -> None:
        if not CARD_ID_RE.fullmatch(card_id) or kind not in IMAGE_KINDS:
            self.send_error(400)
            return
        bundled = next(
            (path for path in (BUNDLED_IMAGE_ROOT / kind / f"{card_id}.png", BUNDLED_IMAGE_ROOT / kind / f"{card_id}.jpg") if path.is_file()),
            None,
        )
        if bundled:
            try:
                body = bundled.read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg" if bundled.suffix == ".jpg" else "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            self.end_headers()
            self.wfile.write(body)
            return
        cache_dir = IMAGE_CACHE / kind
        png_target = cache_dir / f"{card_id}.png"
        jpg_target = cache_dir / f"{card_id}.jpg"
        try:
            with image_file_lock(png_target):
                target = next((path for path in (png_target, jpg_target) if path.is_file() and path.stat().st_size >= 100), None)
                if target is None:
                    cache_dir.mkdir(parents=True, exist_ok=True)
                    source_card_id = card_id
                    if kind == "golden":
                        card = default_database().get(card_id) or {}
                        source_card_id = card.get("golden_card_id") or card_id
                    urls = [IMAGE_KINDS[kind].format(card_id=source_card_id)]
                    body = b""
                    for url in urls:
                        try:
                            request = Request(url, headers={"User-Agent": "BattlegroundsCompanion/0.1 (+https://github.com/an-stu/battlegrounds_companion)"})
                            with IMAGE_DOWNLOAD_LIMIT:
                                with urlopen(request, timeout=12) as response:
                                    body = response.read(2_000_000)
                            if len(body) >= 100 and (body.startswith(b"\x89PNG") or body.startswith(b"\xff\xd8")):
                                break
                        except (HTTPError, URLError, OSError):
                            continue
                    if len(body) < 100 or not (body.startswith(b"\x89PNG") or body.startswith(b"\xff\xd8")):
                        raise ValueError("invalid image response")
                    target = jpg_target if body.startswith(b"\xff\xd8") else png_target
                    temporary = target.with_suffix(".tmp")
                    temporary.write_bytes(body)
                    temporary.replace(target)
            body = target.read_bytes()
        except (HTTPError, URLError, OSError, ValueError):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg" if target.suffix == ".jpg" else "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable")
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
                    "cards": [
                        card_payload(card) for card in cards.search(
                            query.get("q", [""])[0],
                            int(query.get("tier", ["0"])[0] or 0),
                            query.get("race", [""])[0],
                        ) if int(card.get("duos_exclusive", 0)) <= 0
                    ],
                }
            )
            return
        if parsed.path == "/api/card-pool":
            cards = default_database()
            state = self.server.tracker.snapshot()
            active_races = set(state.get("pool_races", []))

            def available(card: dict) -> bool:
                races = set(card.get("races", []))
                return not active_races or not races or bool(races & active_races) or bool(races & {"All", "无种族"})

            tiers = {
                str(tier): [
                    card_payload(card) for card in cards.cards
                    if int(card.get("tier", 0)) == tier
                    and int(card.get("duos_exclusive", 0)) <= 0
                    and available(card)
                ]
                for tier in range(1, 7)
            }
            self._json({"build": cards.build, "tiers": tiers, "races": sorted(active_races), "source": state.get("pool_source", "global")})
            return
        if parsed.path == "/api/card-image":
            query = parse_qs(parsed.query)
            self._card_image(query.get("card_id", [""])[0], query.get("kind", ["tile"])[0])
            return
        if parsed.path.startswith("/assets/"):
            static_root = ROOT / "assets"
            relative = parsed.path.removeprefix("/assets/")
        else:
            static_root = WEB_ROOT
            relative = "index.html" if parsed.path == "/" else parsed.path.lstrip("/")
        target = (static_root / relative).resolve()
        if static_root not in target.parents and target != static_root:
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
        path = urlparse(self.path).path
        if path not in {"/api/simulate", "/api/pool-races"}:
            self.send_error(404)
            return
        try:
            length = min(1_000_000, int(self.headers.get("Content-Length", "0")))
            payload = json.loads(self.rfile.read(length))
            if path == "/api/pool-races":
                if not self.server.tracker.set_pool_races(payload.get("races", [])):
                    self._json({"error": "expected exactly five known Battlegrounds races"}, 400)
                    return
                self._json({"ok": True})
                return
            self._json(simulate(payload))
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self._json({"error": str(error)}, 400)


def run_server(host: str, port: int, log_path: Path | None = None) -> None:
    tracker = LiveTracker(log_path)
    tracker.start()
    server = CompanionServer((host, port), Handler, tracker)
    actual_port = int(server.server_address[1])
    try:
        print(f"READY_PORT={actual_port}", flush=True)
        print(f"Battlegrounds Companion: http://{host}:{actual_port}", flush=True)
        print("只在本机读取 Power.log；按 Ctrl+C 退出。", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nBattlegrounds Companion 已退出。")
    finally:
        tracker.stop()
        server.server_close()
