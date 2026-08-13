import unittest

from bg_companion import server


class CardImageCacheTest(unittest.TestCase):
    def test_rejects_unsafe_card_ids(self):
        self.assertIsNone(server.CARD_ID_RE.fullmatch("../../Power.log"))
        self.assertIsNotNone(server.CARD_ID_RE.fullmatch("BG26_135"))

    def test_image_kinds_use_hstracker_compatible_sources(self):
        self.assertIn("/tiles/", server.IMAGE_KINDS["tile"])
        self.assertIn("/bgs/latest/zhCN/256x/", server.IMAGE_KINDS["normal"])
        self.assertEqual(server.IMAGE_KINDS["golden"], server.IMAGE_KINDS["normal"])
        self.assertEqual(server.IMAGE_DOWNLOAD_LIMIT._initial_value, 3)


if __name__ == "__main__":
    unittest.main()
