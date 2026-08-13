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
        self.assertFalse(snapshot["board"][0]["golden"])
        self.assertTrue(snapshot["seen"])
        self.assertFalse(snapshot["game_complete"])

    def test_game_completion_is_exposed_to_overlay(self):
        state = parse_power_log(ROOT / "fixtures" / "Power.log", CardDatabase(ROOT.parent / "data" / "battlegrounds_cards.json"))
        state.consume_line("D 10:01:00 PowerTaskList.DebugPrintPower() -     TAG_CHANGE Entity=GameEntity tag=STATE value=COMPLETE")
        self.assertTrue(state.snapshot()["game_complete"])

    def test_tracks_last_seen_opponent_board_and_leaderboard(self):
        state = parse_power_log(ROOT / "fixtures" / "OpponentPower.log", CardDatabase(ROOT.parent / "data" / "battlegrounds_cards.json"))
        snapshot = state.snapshot()
        self.assertEqual(snapshot["leaderboard"][0]["hero_name"], "苔丝·格雷迈恩")
        history = snapshot["opponent_history"]["TB_BaconShop_HERO_50"]
        self.assertEqual(history["board"][0]["name"], "好斗的斥候")
        self.assertEqual(history["board"][0]["attack"], 5)


if __name__ == "__main__":
    unittest.main()
