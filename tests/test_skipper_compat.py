from __future__ import annotations

import hashlib
from pathlib import Path
import unittest

from bg_companion.card_db import CardDatabase
from bg_companion.powerlog import parse_power_log


ROOT = Path(__file__).parent
DB = CardDatabase(ROOT.parent / "data" / "battlegrounds_cards.json")


class SkipperCompatibilityTest(unittest.TestCase):
    def test_reconnect_snapshot_discards_stale_entity_ids(self):
        state = parse_power_log(ROOT / "fixtures" / "ReconnectPower.log", DB)
        snapshot = state.snapshot()
        self.assertEqual(snapshot["reconnect_snapshots"], 1)
        self.assertNotIn(100, state.entities)
        self.assertIn(300, state.entities)
        self.assertEqual([item["card_id"] for item in snapshot["board"]], ["BGS_119"])

    def test_parser_never_changes_power_log(self):
        path = ROOT / "fixtures" / "Power.log"
        before = (path.stat().st_size, path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        parse_power_log(path, DB)
        after = (path.stat().st_size, path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(before, after)

    def test_project_has_no_pf_or_game_network_control(self):
        source = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (ROOT.parent / "bg_companion").glob("*.py")
        )
        self.assertNotIn("pfctl", source)
        self.assertNotIn("GameNetLogger", source)
        self.assertNotIn("sudo", source)


if __name__ == "__main__":
    unittest.main()
