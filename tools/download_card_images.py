#!/usr/bin/env python3
"""Download the current bundled Battlegrounds pool artwork into the app cache."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DESTINATION = Path.home() / "Library/Caches/Battlegrounds Companion/card-images"
SOURCES = {
    "tile": "https://art.hearthstonejson.com/v1/tiles/{card_id}.png",
    "normal": "https://art.hearthstonejson.com/v1/bgs/latest/zhCN/256x/{card_id}.png",
    "golden": "https://art.hearthstonejson.com/v1/256x/{card_id}.jpg",
}


def source_urls(kind: str, source_card_id: str) -> list[str]:
    return [SOURCES[kind].format(card_id=source_card_id)]


def image_dimensions(body: bytes) -> tuple[int, int]:
    if body.startswith(b"\x89PNG") and len(body) >= 24:
        return struct.unpack(">II", body[16:24])
    if body.startswith(b"\xff\xd8"):
        offset = 2
        while offset + 9 < len(body):
            if body[offset] != 0xFF:
                offset += 1
                continue
            marker = body[offset + 1]
            if marker in range(0xC0, 0xC4):
                height, width = struct.unpack(">HH", body[offset + 5:offset + 9])
                return width, height
            if offset + 4 > len(body):
                break
            length = struct.unpack(">H", body[offset + 2:offset + 4])[0]
            offset += max(length + 2, 2)
    return 0, 0


def metadata(kind: str, source_card_id: str, target: Path, body: bytes, url: str) -> dict:
    width, height = image_dimensions(body)
    return {
        "source_card_id": source_card_id,
        "source_url": url,
        "variant": "art" if kind == "golden" and width == height else "card",
        "width": width,
        "height": height,
        "sha256": hashlib.sha256(body).hexdigest(),
        "file": target.name,
    }


def download(item: tuple[str, str, str], destination: Path, prior: dict) -> tuple[str, str, bool, str, dict]:
    kind, card_id, source_card_id = item
    png_target = destination / kind / f"{card_id}.png"
    jpg_target = destination / kind / f"{card_id}.jpg"
    existing = next((target for target in (png_target, jpg_target) if target.is_file() and target.stat().st_size >= 100), None)
    prior_entry = prior.get(kind, {}).get(card_id, {})
    reusable = existing is not None and (
        kind != "golden"
        or prior_entry.get("source_card_id") == source_card_id
        and prior_entry.get("file") == existing.name
        and prior_entry.get("variant") in {"card", "art"}
    )
    if reusable:
        body = existing.read_bytes()
        entry = metadata(kind, source_card_id, existing, body, prior_entry.get("source_url", "cached"))
        return kind, card_id, False, "", entry
    png_target.parent.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for url in source_urls(kind, source_card_id):
        request = Request(url, headers={"User-Agent": "BattlegroundsCompanion/0.1 (+https://github.com/an-stu/battlegrounds_companion)"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=20) as response:
                    body = response.read(2_000_000)
                if len(body) < 100 or not (body.startswith(b"\x89PNG") or body.startswith(b"\xff\xd8")):
                    raise ValueError("invalid image response")
                target = jpg_target if body.startswith(b"\xff\xd8") else png_target
                temporary = target.with_suffix(f".{os.getpid()}.tmp")
                temporary.write_bytes(body)
                temporary.replace(target)
                alternate = jpg_target if target == png_target else png_target
                alternate.unlink(missing_ok=True)
                return kind, card_id, True, "", metadata(kind, source_card_id, target, body, url)
            except HTTPError as error:
                last_error = str(error)
                if error.code in {400, 403, 404}:
                    break
                time.sleep(0.4 * (attempt + 1))
            except (HTTPError, URLError, OSError, ValueError) as error:
                last_error = str(error)
                time.sleep(0.4 * (attempt + 1))
    return kind, card_id, False, last_error, {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    manifest_path = args.destination / "manifest.json"
    try:
        prior_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prior_manifest = {}
    payload = json.loads((ROOT / "data" / "battlegrounds_cards.json").read_text(encoding="utf-8"))
    cards = [card for card in payload["cards"] if card.get("card_id") and int(card.get("duos_exclusive", 0)) <= 0]
    work = []
    for kind in SOURCES:
        for card in cards:
            card_id = card["card_id"]
            source_card_id = card.get("golden_card_id") if kind == "golden" else card_id
            work.append((kind, card_id, source_card_id or card_id))
    downloaded = 0
    manifest: dict[str, dict[str, dict]] = {kind: {} for kind in SOURCES}
    failures: list[tuple[str, str, str]] = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, 12))) as executor:
        futures = {executor.submit(download, item, args.destination, prior_manifest): item for item in work}
        for index, future in enumerate(as_completed(futures), 1):
            kind, card_id, changed, error, entry = future.result()
            downloaded += int(changed)
            if error:
                failures.append((kind, card_id, error))
            if entry:
                manifest[kind][card_id] = entry
            if index % 100 == 0 or index == len(work):
                print(f"Checked {index}/{len(work)} images; downloaded {downloaded}; failed {len(failures)}", flush=True)
    for kind, card_id, error in failures:
        print(f"FAILED {kind}/{card_id}: {error}")
    args.destination.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
