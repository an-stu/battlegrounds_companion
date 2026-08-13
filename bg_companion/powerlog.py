from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Iterable

from .card_db import CardDatabase, default_database
from .models import Entity


PREFIX = "PowerTaskList.DebugPrintPower() - "
FULL_CREATE_RE = re.compile(r"FULL_ENTITY - Creating ID=(?P<id>\d+) CardID=(?P<card>\S*)")
ENTITY_RE = re.compile(r"(?:FULL_ENTITY|SHOW_ENTITY|CHANGE_ENTITY).*?\bid=(?P<id>\d+).*?(?:CardID|cardId)=(?P<card>[^\]\s]*)", re.I)
TAG_RE = re.compile(r"TAG_CHANGE Entity=(?P<entity>.+?) tag=(?P<tag>\S+) value=(?P<value>.*?)(?:\s+DEF_CHANGE|\s*$)")
INLINE_TAG_RE = re.compile(r"^\s*tag=(?P<tag>\S+) value=(?P<value>.*)$")
PLAYER_RE = re.compile(r"Player EntityID=(?P<entity>\d+) PlayerID=(?P<player>\d+) GameAccountId=\[hi=(?P<hi>\d+) lo=(?P<lo>\d+)\]")
NAMED_ENTITY_RE = re.compile(r"\[entityName=(?P<name>.*?) id=(?P<id>\d+)")


class PowerLogState:
    def __init__(self, cards: CardDatabase | None = None):
        self.cards = cards or default_database()
        self.entities: dict[int, Entity] = {}
        self.local_player_id = 0
        self.local_player_entity = 0
        self.seen = Counter()
        self._seen_entities: set[int] = set()
        self._current_entity: int | None = None
        self.lines = 0
        self.reconnect_snapshots = 0

    def reset_game(self) -> None:
        self.entities.clear()
        self.seen.clear()
        self._seen_entities.clear()
        self._current_entity = None

    def consume(self, lines: Iterable[str]) -> None:
        for raw_line in lines:
            self.consume_line(raw_line)

    def consume_line(self, raw_line: str) -> None:
        if PREFIX not in raw_line:
            return
        content = raw_line.split(PREFIX, 1)[1].rstrip("\r\n")
        self.lines += 1
        if content.strip() == "CREATE_GAME":
            if self.entities:
                self.reconnect_snapshots += 1
            self.reset_game()
            return

        player = PLAYER_RE.search(content)
        if player:
            entity_id = int(player.group("entity"))
            player_id = int(player.group("player"))
            entity = self.entities.setdefault(entity_id, Entity(entity_id))
            entity.tags["PLAYER_ID"] = str(player_id)
            if int(player.group("hi")) != 0:
                self.local_player_id = player_id
                self.local_player_entity = entity_id
            self._current_entity = entity_id
            return

        matched = FULL_CREATE_RE.search(content) or ENTITY_RE.search(content)
        if matched:
            entity_id = int(matched.group("id"))
            card_id = matched.group("card")
            entity = self.entities.setdefault(entity_id, Entity(entity_id))
            if card_id:
                entity.card_id = card_id
                card = self.cards.get(card_id)
                if card:
                    entity.name = card.get("name", "")
                if entity_id not in self._seen_entities and card_id in self.cards.by_id:
                    self.seen[card_id] += 1
                    self._seen_entities.add(entity_id)
            name_match = NAMED_ENTITY_RE.search(content)
            if name_match and not entity.name:
                entity.name = name_match.group("name")
            self._current_entity = entity_id
            return

        change = TAG_RE.search(content)
        if change:
            entity_id = self._resolve_entity(change.group("entity"))
            if entity_id is not None:
                self.entities.setdefault(entity_id, Entity(entity_id)).tags[change.group("tag")] = change.group("value").strip()
            self._current_entity = entity_id
            return

        inline = INLINE_TAG_RE.match(content)
        if inline and self._current_entity is not None:
            self.entities.setdefault(self._current_entity, Entity(self._current_entity)).tags[inline.group("tag")] = inline.group("value").strip()

    def _resolve_entity(self, value: str) -> int | None:
        value = value.strip()
        if value.isdigit():
            return int(value)
        bracket = NAMED_ENTITY_RE.search(value)
        if bracket:
            return int(bracket.group("id"))
        for entity in self.entities.values():
            if entity.name == value:
                return entity.entity_id
        return None

    def board(self, controller: int | None = None) -> list[dict]:
        wanted = self.local_player_id if controller is None else controller
        board = []
        for entity in self.entities.values():
            card = self.cards.get(entity.card_id)
            if not card or entity.integer("CONTROLLER") != wanted:
                continue
            if entity.tags.get("ZONE") != "PLAY" or entity.integer("ZONE_POSITION") <= 0:
                continue
            if int(card.get("card_type", 4)) != 4:
                continue
            damage = entity.integer("DAMAGE")
            item = dict(card)
            item.update(
                {
                    "entity_id": entity.entity_id,
                    "attack": entity.integer("ATK", int(card.get("attack", 0))),
                    "health": max(1, entity.integer("HEALTH", int(card.get("health", 1))) - damage),
                    "position": entity.integer("ZONE_POSITION"),
                    "controller": wanted,
                }
            )
            keywords = set(item.get("keywords", []))
            for log_tag, keyword in {
                "TAUNT": "taunt",
                "DIVINE_SHIELD": "divine_shield",
                "POISONOUS": "poisonous",
                "VENOMOUS": "venomous",
                "WINDFURY": "windfury",
                "MEGA_WINDFURY": "mega_windfury",
                "REBORN": "reborn",
            }.items():
                if entity.integer(log_tag):
                    keywords.add(keyword)
            item["keywords"] = sorted(keywords)
            board.append(item)
        return sorted(board, key=lambda item: item["position"])

    def snapshot(self) -> dict:
        seen = []
        for card_id, count in self.seen.most_common():
            card = self.cards.get(card_id) or {"card_id": card_id, "name": card_id}
            seen.append({**card, "count": count})
        controllers = sorted(
            {
                entity.integer("CONTROLLER")
                for entity in self.entities.values()
                if entity.integer("CONTROLLER") > 0
            }
        )
        boards = {str(controller): self.board(controller) for controller in controllers}
        return {
            "local_player_id": self.local_player_id,
            "local_player_entity": self.local_player_entity,
            "board": self.board(),
            "boards": boards,
            "seen": seen,
            "entity_count": len(self.entities),
            "parsed_lines": self.lines,
            "reconnect_snapshots": self.reconnect_snapshots,
            "card_build": self.cards.build,
        }


def newest_power_log(log_root: Path = Path("/Applications/Hearthstone/Logs")) -> Path | None:
    candidates = list(log_root.glob("Hearthstone_*/Power.log"))
    return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None


def parse_power_log(path: Path | str, cards: CardDatabase | None = None) -> PowerLogState:
    state = PowerLogState(cards)
    with Path(path).open("r", encoding="utf-8", errors="replace") as handle:
        state.consume(handle)
    return state
