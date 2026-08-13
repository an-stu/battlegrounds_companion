from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CARD_DB = ROOT / "data" / "battlegrounds_cards.json"
DEFAULT_SOURCE = ROOT / "data" / "source.json"


class CardDatabase:
    def __init__(self, path: Path | str = DEFAULT_CARD_DB):
        self.path = Path(path)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.build = str(payload.get("build", "unknown"))
        self.cards: list[dict[str, Any]] = payload.get("cards", [])
        self.by_id = {card["card_id"]: card for card in self.cards}

    def get(self, card_id: str) -> dict[str, Any] | None:
        return self.by_id.get(card_id)

    def search(self, query: str = "", tier: int = 0, race: str = "") -> list[dict[str, Any]]:
        needle = query.casefold().strip()
        race_needle = race.casefold().strip()
        result = []
        for card in self.cards:
            haystack = " ".join(
                [card.get("card_id", ""), card.get("name", ""), card.get("name_en", ""), card.get("text", "")]
            ).casefold()
            if needle and needle not in haystack:
                continue
            if tier and int(card.get("tier", 0)) != tier:
                continue
            races = [str(value).casefold() for value in card.get("races", [])]
            if race_needle and race_needle not in races:
                continue
            result.append(card)
        return result


@lru_cache(maxsize=1)
def default_database() -> CardDatabase:
    return CardDatabase()
