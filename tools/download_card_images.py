#!/usr/bin/env python3
"""Download the current bundled Battlegrounds pool artwork into the app cache."""

from __future__ import annotations

import argparse
import json
import os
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
    "golden": "https://art.hearthstonejson.com/v1/bgs/latest/zhCN/256x/{card_id}.png",
}


def source_urls(kind: str, source_card_id: str) -> list[str]:
    urls = [SOURCES[kind].format(card_id=source_card_id)]
    if kind == "golden":
        urls.extend(
            [
                f"https://art.hearthstonejson.com/v1/render/latest/zhCN/256x/{source_card_id}.png",
                f"https://art.hearthstonejson.com/v1/256x/{source_card_id}.jpg",
            ]
        )
    return urls


def download(item: tuple[str, str, str], destination: Path) -> tuple[str, str, bool, str]:
    kind, card_id, source_card_id = item
    png_target = destination / kind / f"{card_id}.png"
    jpg_target = destination / kind / f"{card_id}.jpg"
    if any(target.is_file() and target.stat().st_size >= 100 for target in (png_target, jpg_target)):
        return kind, card_id, False, ""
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
                return kind, card_id, True, ""
            except (HTTPError, URLError, OSError, ValueError) as error:
                last_error = str(error)
                time.sleep(0.4 * (attempt + 1))
    return kind, card_id, False, last_error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    payload = json.loads((ROOT / "data" / "battlegrounds_cards.json").read_text(encoding="utf-8"))
    cards = [card for card in payload["cards"] if card.get("card_id") and int(card.get("duos_exclusive", 0)) <= 0]
    work = []
    for kind in SOURCES:
        for card in cards:
            card_id = card["card_id"]
            source_card_id = card.get("golden_card_id") if kind == "golden" else card_id
            work.append((kind, card_id, source_card_id or f"{card_id}_triple"))
    downloaded = 0
    failures: list[tuple[str, str, str]] = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, 12))) as executor:
        futures = {executor.submit(download, item, args.destination): item for item in work}
        for index, future in enumerate(as_completed(futures), 1):
            kind, card_id, changed, error = future.result()
            downloaded += int(changed)
            if error:
                failures.append((kind, card_id, error))
            if index % 100 == 0 or index == len(work):
                print(f"Checked {index}/{len(work)} images; downloaded {downloaded}; failed {len(failures)}", flush=True)
    for kind, card_id, error in failures:
        print(f"FAILED {kind}/{card_id}: {error}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
