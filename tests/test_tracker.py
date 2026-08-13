import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from bg_companion.tracker import LiveTracker


class PoolMemoryTest(unittest.TestCase):
    def test_current_races_are_saved_and_reused_as_previous_game(self):
        races = ["Beast", "Demon", "Murloc", "Naga", "Pirate"]
        with tempfile.TemporaryDirectory() as directory:
            memory = Path(directory) / "last-card-pool.json"
            with patch("bg_companion.tracker.POOL_MEMORY", memory):
                tracker = LiveTracker()
                self.assertEqual(tracker.snapshot()["pool_source"], "global")
                self.assertTrue(tracker.set_pool_races(races))
                self.assertEqual(tracker.snapshot()["pool_source"], "current_game")
                restored = LiveTracker()
                snapshot = restored.snapshot()
                self.assertEqual(snapshot["pool_races"], sorted(races))
                self.assertEqual(snapshot["pool_source"], "previous_game")

    def test_incomplete_race_list_does_not_replace_previous_pool(self):
        races = ["Beast", "Demon", "Murloc", "Naga", "Pirate"]
        with tempfile.TemporaryDirectory() as directory:
            memory = Path(directory) / "last-card-pool.json"
            with patch("bg_companion.tracker.POOL_MEMORY", memory):
                tracker = LiveTracker()
                self.assertTrue(tracker.set_pool_races(races))
                self.assertFalse(tracker.set_pool_races(races[:4]))
                self.assertEqual(tracker.snapshot()["pool_races"], sorted(races))


if __name__ == "__main__":
    unittest.main()
