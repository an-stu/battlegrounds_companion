import unittest

from bg_companion.simulator import simulate


class SimulatorTest(unittest.TestCase):
    def test_stronger_minion_always_wins_simple_combat(self):
        result = simulate(
            {
                "friendly": [{"name": "A", "attack": 10, "health": 10, "tier": 2}],
                "opponent": [{"name": "B", "attack": 1, "health": 1, "tier": 1}],
                "iterations": 500,
                "seed": 7,
            }
        )
        self.assertEqual(result["win"], 1.0)
        self.assertEqual(result["coverage"], 1.0)

    def test_same_stats_tie(self):
        result = simulate(
            {
                "friendly": [{"name": "A", "attack": 2, "health": 2}],
                "opponent": [{"name": "B", "attack": 2, "health": 2}],
                "iterations": 100,
            }
        )
        self.assertEqual(result["tie"], 1.0)


if __name__ == "__main__":
    unittest.main()
