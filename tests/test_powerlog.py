from pathlib import Path
import unittest

from bg_companion.card_db import CardDatabase
from bg_companion.powerlog import parse_power_log


ROOT = Path(__file__).parent


class PowerLogTest(unittest.TestCase):
    def test_tracks_local_board_and_seen_cards(self):
        state = parse_power_log(ROOT / "fixtures" / "Power.log", CardDatabase(ROOT.parent / "data" / "battlegrounds_cards.json"))
        snapshot = state.snapshot()
        self.assertEqual(snapshot["local_player_id"], 4)
        self.assertEqual(len(snapshot["board"]), 1)
        self.assertEqual(snapshot["board"][0]["attack"], 6)
        self.assertEqual(snapshot["board"][0]["health"], 4)
        self.assertTrue(snapshot["seen"])


if __name__ == "__main__":
    unittest.main()
