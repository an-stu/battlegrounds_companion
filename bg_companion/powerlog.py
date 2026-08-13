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
        self.game_complete = False
        self.opponent_history: dict[str, dict] = {}
        self._opponent_encounter_entity = 0
        self._opponent_encounter_size = 0

    def reset_game(self) -> None:
        self.entities.clear()
        self.seen.clear()
        self._seen_entities.clear()
        self._current_entity = None
        self.local_player_id = 0
        self.local_player_entity = 0
        self.game_complete = False
        self.opponent_history.clear()
        self._opponent_encounter_entity = 0
        self._opponent_encounter_size = 0

    def consume(self, lines: Iterable[str]) -> None:
        for raw_line in lines:
            self.consume_line(raw_line)
            if any(
                marker in raw_line
                for marker in (
                    "FULL_ENTITY", "SHOW_ENTITY", "CHANGE_ENTITY",
                    "tag=CONTROLLER", "tag=ZONE", "tag=ZONE_POSITION",
                    "tag=ATK", "tag=HEALTH",
                )
            ):
                self._capture_opponent_board()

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
            if change.group("tag") == "STATE":
                self.game_complete = change.group("value").strip().upper() in {"COMPLETE", "3"}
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
            if entity.integer("CONTROLLER") != wanted:
                continue
            if entity.tags.get("ZONE") != "PLAY" or entity.integer("ZONE_POSITION") <= 0:
                continue
            if card and int(card.get("card_type", 4)) != 4:
                continue
            if not card and not entity.card_id:
                continue
            card = card or {
                "card_id": entity.card_id,
                "name": entity.name or entity.card_id or "未知随从",
                "name_en": "",
                "tier": entity.integer("TECH_LEVEL", 1),
                "attack": entity.integer("ATK"),
                "health": max(1, entity.integer("HEALTH", 1)),
                "keywords": [],
                "races": [],
            }
            damage = entity.integer("DAMAGE")
            item = dict(card)
            item.update(
                {
                    "entity_id": entity.entity_id,
                    "attack": entity.integer("ATK", int(card.get("attack", 0))),
                    "health": max(1, entity.integer("HEALTH", int(card.get("health", 1))) - damage),
                    "position": entity.integer("ZONE_POSITION"),
                    "controller": wanted,
                    "golden": bool(entity.integer("PREMIUM")),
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

    def _local_tavern_tier(self) -> int:
        candidates = [
            entity.integer("PLAYER_TECH_LEVEL")
            for entity in self.entities.values()
            if entity.integer("CONTROLLER") == self.local_player_id
        ]
        return max(candidates or [0])

    def _leaderboard(self) -> list[dict]:
        heroes: dict[int, dict] = {}
        for entity in self.entities.values():
            place = entity.integer("PLAYER_LEADERBOARD_PLACE")
            if not 1 <= place <= 8 or not entity.card_id:
                continue
            item = {
                "place": place,
                "entity_id": entity.entity_id,
                "hero_card_id": entity.card_id,
                "hero_name": entity.name or entity.card_id,
                "tavern_tier": entity.integer("PLAYER_TECH_LEVEL"),
                "is_local": entity.integer("CONTROLLER") == self.local_player_id,
            }
            previous = heroes.get(place)
            if previous is None or item["is_local"] or entity.tags.get("ZONE") == "PLAY":
                heroes[place] = item
        return [heroes[place] for place in sorted(heroes)]

    def _capture_opponent_board(self) -> None:
        opponent_heroes = [
            entity
            for entity in self.entities.values()
            if entity.integer("CONTROLLER") != self.local_player_id
            and entity.integer("CONTROLLER") > 0
            and entity.tags.get("ZONE") == "PLAY"
            and entity.integer("ZONE_POSITION") == 0
            and "HERO" in entity.card_id.upper()
            and "BACONSHOPBOB" not in entity.card_id.upper()
        ]
        if not opponent_heroes:
            return
        hero = max(opponent_heroes, key=lambda item: item.entity_id)
        board = self.board(hero.integer("CONTROLLER"))
        if hero.entity_id != self._opponent_encounter_entity:
            self._opponent_encounter_entity = hero.entity_id
            self._opponent_encounter_size = 0
        if not board or len(board) < self._opponent_encounter_size:
            return
        self._opponent_encounter_size = len(board)
        self.opponent_history[hero.card_id] = {
            "hero_card_id": hero.card_id,
            "hero_name": hero.name or hero.card_id,
            "tavern_tier": hero.integer("PLAYER_TECH_LEVEL"),
            "last_seen_line": self.lines,
            "board": board,
        }

    def _current_opponent(self) -> dict | None:
        opponents = [
            item for item in self.opponent_history.values()
            if item.get("board")
        ]
        return max(opponents, key=lambda item: item.get("last_seen_line", 0), default=None)

    def _active_opponent(self) -> dict | None:
        active_boards = [
            (controller, self.board(controller))
            for controller in {
                entity.integer("CONTROLLER") for entity in self.entities.values()
                if entity.integer("CONTROLLER") > 0 and entity.integer("CONTROLLER") != self.local_player_id
            }
        ]
        active_boards = [(controller, board) for controller, board in active_boards if board]
        if not active_boards:
            return None
        current = self._current_opponent()
        if current and current.get("board"):
            return current
        controller, board = max(active_boards, key=lambda item: len(item[1]))
        return {"hero_name": "当前对手", "tavern_tier": 0, "board": board}

    def snapshot(self) -> dict:
        self._capture_opponent_board()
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
            "leaderboard": self._leaderboard(),
            "opponent_history": self.opponent_history,
            "current_opponent": self._current_opponent(),
            "active_opponent": self._active_opponent(),
            "local_tavern_tier": self._local_tavern_tier(),
            "seen": seen,
            "entity_count": len(self.entities),
            "parsed_lines": self.lines,
            "reconnect_snapshots": self.reconnect_snapshots,
            "game_complete": self.game_complete,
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
