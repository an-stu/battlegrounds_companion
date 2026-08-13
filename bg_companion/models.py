from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Entity:
    entity_id: int
    card_id: str = ""
    name: str = ""
    tags: dict[str, str] = field(default_factory=dict)

    def integer(self, tag: str, default: int = 0) -> int:
        try:
            return int(self.tags.get(tag, default))
        except (TypeError, ValueError):
            return default

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BoardMinion:
    card_id: str
    name: str
    attack: int
    health: int
    tier: int = 1
    taunt: bool = False
    divine_shield: bool = False
    poisonous: bool = False
    venomous: bool = False
    windfury: bool = False
    mega_windfury: bool = False
    reborn: bool = False
    golden: bool = False
    text: str = ""

    @classmethod
    def from_mapping(cls, item: dict[str, Any]) -> "BoardMinion":
        keywords = {str(value).lower() for value in item.get("keywords", [])}
        return cls(
            card_id=str(item.get("card_id", "")),
            name=str(item.get("name", item.get("card_id", "未知随从"))),
            attack=max(0, int(item.get("attack", 0))),
            health=max(1, int(item.get("health", 1))),
            tier=max(1, int(item.get("tier", 1))),
            taunt=bool(item.get("taunt", "taunt" in keywords)),
            divine_shield=bool(item.get("divine_shield", "divine_shield" in keywords)),
            poisonous=bool(item.get("poisonous", "poisonous" in keywords)),
            venomous=bool(item.get("venomous", "venomous" in keywords)),
            windfury=bool(item.get("windfury", "windfury" in keywords)),
            mega_windfury=bool(item.get("mega_windfury", "mega_windfury" in keywords)),
            reborn=bool(item.get("reborn", "reborn" in keywords)),
            golden=bool(item.get("golden", False)),
            text=str(item.get("text", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
