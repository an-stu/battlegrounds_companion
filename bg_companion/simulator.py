from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Any

from .models import BoardMinion


UNSUPPORTED_MARKERS = (
    "deathrattle",
    "亡语",
    "start of combat",
    "战斗开始时",
    "whenever",
    "每当",
    "after this attacks",
    "在本随从攻击后",
    "avenge",
    "复仇",
    "summon",
    "召唤",
    "adjacent",
    "相邻",
    "cleave",
)


@dataclass
class Unit:
    minion: BoardMinion
    health: int
    shield: bool
    reborn_used: bool = False

    @classmethod
    def create(cls, minion: BoardMinion) -> "Unit":
        return cls(minion=copy.deepcopy(minion), health=minion.health, shield=minion.divine_shield)

    @property
    def alive(self) -> bool:
        return self.health > 0


def _damage(target: Unit, amount: int, lethal: bool) -> None:
    if amount <= 0:
        return
    if target.shield:
        target.shield = False
        return
    target.health -= amount
    if lethal:
        target.health = 0


def _cleanup(board: list[Unit]) -> None:
    replacements: list[tuple[int, Unit]] = []
    for index, unit in enumerate(board):
        if unit.alive:
            continue
        if unit.minion.reborn and not unit.reborn_used:
            reborn = Unit.create(unit.minion)
            reborn.health = 1
            reborn.shield = False
            reborn.reborn_used = True
            replacements.append((index, reborn))
    board[:] = [unit for unit in board if unit.alive]
    for index, unit in replacements:
        board.insert(min(index, len(board)), unit)


def _target(board: list[Unit], rng: random.Random) -> Unit:
    taunts = [unit for unit in board if unit.minion.taunt]
    return rng.choice(taunts or board)


def _next_attacker(board: list[Unit], cursor: int) -> tuple[Unit | None, int]:
    if not board:
        return None, cursor
    index = cursor % len(board)
    return board[index], index


def _fight(friendly: list[BoardMinion], opponent: list[BoardMinion], rng: random.Random) -> tuple[str, int]:
    boards = [[Unit.create(item) for item in friendly], [Unit.create(item) for item in opponent]]
    if len(boards[0]) > len(boards[1]):
        side = 0
    elif len(boards[1]) > len(boards[0]):
        side = 1
    else:
        side = rng.randrange(2)
    cursors = [0, 0]
    actions = 0
    while boards[0] and boards[1] and actions < 200:
        attacker, index = _next_attacker(boards[side], cursors[side])
        if attacker is None:
            break
        strikes = 4 if attacker.minion.mega_windfury else 2 if attacker.minion.windfury else 1
        for _ in range(strikes):
            if not attacker.alive or not boards[1 - side]:
                break
            defender = _target(boards[1 - side], rng)
            _damage(defender, attacker.minion.attack, attacker.minion.poisonous or attacker.minion.venomous)
            _damage(attacker, defender.minion.attack, defender.minion.poisonous or defender.minion.venomous)
            _cleanup(boards[0])
            _cleanup(boards[1])
        cursors[side] = index + 1
        side = 1 - side
        actions += 1
    if boards[0] and not boards[1]:
        return "win", sum(unit.minion.tier for unit in boards[0])
    if boards[1] and not boards[0]:
        return "loss", sum(unit.minion.tier for unit in boards[1])
    return "tie", 0


def simulate(payload: dict[str, Any]) -> dict[str, Any]:
    friendly = [BoardMinion.from_mapping(item) for item in payload.get("friendly", [])][:7]
    opponent = [BoardMinion.from_mapping(item) for item in payload.get("opponent", [])][:7]
    iterations = min(50_000, max(100, int(payload.get("iterations", 5_000))))
    seed = int(payload.get("seed", 20260813))
    rng = random.Random(seed)
    counts = {"win": 0, "tie": 0, "loss": 0}
    damages = {"win": [], "loss": []}
    for _ in range(iterations):
        result, damage = _fight(friendly, opponent, rng)
        counts[result] += 1
        if result in damages:
            damages[result].append(damage)

    all_minions = friendly + opponent
    unsupported = sorted(
        {
            item.name
            for item in all_minions
            if any(marker in item.text.casefold() for marker in UNSUPPORTED_MARKERS)
        }
    )
    supported = len(all_minions) - len(unsupported)
    coverage = supported / len(all_minions) if all_minions else 1.0
    return {
        "iterations": iterations,
        "seed": seed,
        "win": counts["win"] / iterations,
        "tie": counts["tie"] / iterations,
        "loss": counts["loss"] / iterations,
        "average_damage_on_win": sum(damages["win"]) / len(damages["win"]) if damages["win"] else 0,
        "average_damage_on_loss": sum(damages["loss"]) / len(damages["loss"]) if damages["loss"] else 0,
        "coverage": coverage,
        "unsupported_cards": unsupported,
        "approximate": bool(unsupported),
        "supported_mechanics": ["基础攻击", "嘲讽", "圣盾", "剧毒/烈毒", "风怒/超级风怒", "复生"],
    }
