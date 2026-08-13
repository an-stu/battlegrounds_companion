#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


KEYWORDS = {
    "TAUNT": "taunt",
    "DIVINE_SHIELD": "divine_shield",
    "POISONOUS": "poisonous",
    "VENOMOUS": "venomous",
    "WINDFURY": "windfury",
    "MEGA_WINDFURY": "mega_windfury",
    "REBORN": "reborn",
    "DEATHRATTLE": "deathrattle",
}


def localized(tag: ET.Element | None, locale: str) -> str:
    if tag is None:
        return ""
    node = tag.find(locale)
    if node is None:
        node = tag.find("enUS")
    if node is None:
        return ""
    text = "".join(node.itertext())
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("xml", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--overrides", type=Path, help="HSReplay Battlegrounds tag_overrides JSON")
    args = parser.parse_args()
    overrides: dict[int, dict[int, int]] = {}
    if args.overrides:
        for item in json.loads(args.overrides.read_text(encoding="utf-8")):
            overrides.setdefault(int(item["dbf_id"]), {})[int(item["tag"])] = int(item["value"])
    dbf_entities: dict[int, dict] = {}
    for _event, entity in ET.iterparse(args.xml, events=("end",)):
        if entity.tag == "Entity":
            tags = {tag.get("name", ""): tag for tag in entity.findall("Tag")}
            values = {
                name: int(tag.get("value", "0"))
                for name, tag in tags.items()
                if tag.get("value", "").lstrip("-").isdigit()
            }
            dbf_entities[int(entity.get("ID", "0"))] = {
                "card_id": entity.get("CardID", ""),
                "name": localized(tags.get("CARDNAME"), "zhCN"),
                "name_en": localized(tags.get("CARDNAME"), "enUS"),
                "text": localized(tags.get("CARDTEXT"), "zhCN"),
                "text_en": localized(tags.get("CARDTEXT"), "enUS"),
                "attack": values.get("ATK", 0),
                "health": values.get("HEALTH", 0),
            }
            entity.clear()
    cards = []
    context = ET.iterparse(args.xml, events=("end",))
    build = "unknown"
    for _event, entity in context:
        if entity.tag != "Entity":
            continue
        tags = {tag.get("name", ""): tag for tag in entity.findall("Tag")}
        values = {name: int(tag.get("value", "0")) for name, tag in tags.items() if tag.get("value", "").lstrip("-").isdigit()}
        entity_overrides = overrides.get(int(entity.get("ID", "0")), {})
        if 1440 in entity_overrides:
            values["TECH_LEVEL"] = entity_overrides[1440]
        if 1456 in entity_overrides:
            values["IS_BACON_POOL_MINION"] = entity_overrides[1456]
        if values.get("IS_BACON_POOL_MINION") != 1 or values.get("TECH_LEVEL", 0) <= 0:
            entity.clear()
            continue
        subsets = [name.removeprefix("BACON_SUBSET_").replace("_", " ").title() for name, value in values.items() if name.startswith("BACON_SUBSET_") and value]
        golden = dbf_entities.get(values.get("BACON_TRIPLE_UPGRADE_MINION_ID", 0), {})
        cards.append(
            {
                "card_id": entity.get("CardID", ""),
                "dbf_id": int(entity.get("ID", "0")),
                "name": localized(tags.get("CARDNAME"), "zhCN"),
                "name_en": localized(tags.get("CARDNAME"), "enUS"),
                "text": localized(tags.get("CARDTEXT"), "zhCN"),
                "text_en": localized(tags.get("CARDTEXT"), "enUS"),
                "attack": values.get("ATK", 0),
                "health": values.get("HEALTH", 0),
                "tier": values.get("TECH_LEVEL", 0),
                "golden_card_id": golden.get("card_id", ""),
                "golden_text": golden.get("text", ""),
                "golden_text_en": golden.get("text_en", ""),
                "golden_attack": golden.get("attack", values.get("ATK", 0) * 2),
                "golden_health": golden.get("health", values.get("HEALTH", 0) * 2),
                "duos_exclusive": values.get("IS_BACON_DUOS_EXCLUSIVE", 0),
                "card_type": values.get("CARDTYPE", 4),
                "race_id": values.get("CARDRACE", 0),
                "races": subsets or ([str(values["CARDRACE"])] if values.get("CARDRACE") else ["无种族"]),
                "keywords": [keyword for tag, keyword in KEYWORDS.items() if values.get(tag)],
            }
        )
        entity.clear()
    try:
        build = ET.parse(args.xml).getroot().get("build", "unknown")
    except ET.ParseError:
        pass
    cards.sort(key=lambda card: (card["tier"], card["name"], card["card_id"]))
    args.output.write_text(json.dumps({"build": build, "cards": cards}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(cards)} cards for build {build} to {args.output}")


if __name__ == "__main__":
    main()
