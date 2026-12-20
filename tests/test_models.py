"""Model-name and region-code lookups. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from iactivator import models  # noqa: E402


class ModelName(unittest.TestCase):
    def test_known_model(self):
        self.assertEqual(models.model_name("iPhone17,1"), "iPhone 16 Pro")

    def test_unknown_model_keeps_identifier(self):
        self.assertEqual(models.model_name("iPhone99,9"), "iPhone99,9")

    def test_none_is_safe(self):
        self.assertEqual(models.model_name(None), "iPhone")


class Region(unittest.TestCase):
    def test_usa(self):
        self.assertEqual(models.region_name("LL/A"), "USA")

    def test_code_without_slash(self):
        self.assertEqual(models.region_name("ZP"), "Hong Kong / Macao")

    def test_case_insensitive(self):
        self.assertEqual(models.region_name("ch/a"), "China (mainland)")

    def test_multi_country_variation(self):
        self.assertEqual(models.region_name("NF/A"), "Belgium / France / Luxembourg")
        self.assertEqual(models.region_name("QN/A"), "Denmark / Finland / Norway / Sweden")

    def test_added_single_country(self):
        self.assertEqual(models.region_name("E/A"), "Mexico")
        self.assertEqual(models.region_name("PO/A"), "Portugal")

    def test_unknown_code_returns_none(self):
        self.assertIsNone(models.region_name("QQ/A"))  # caller falls back to the raw code

    def test_missing_is_none(self):
        self.assertIsNone(models.region_name(None))
        self.assertIsNone(models.region_name(""))


class DeviceArt(unittest.TestCase):
    def test_known_models_map_to_a_silhouette(self):
        self.assertEqual(models.device_art("iPhone16,1"), "iphone-14-pro-15-pro")  # 15 Pro
        self.assertEqual(models.device_art("iPhone17,3"), "iphone-16")
        self.assertEqual(models.device_art("iPhone18,1"), "iphone-17-pro")
        self.assertEqual(models.device_art("iPhone8,4"), "iphone-5")  # SE 1st gen

    def test_unknown_or_ipad_is_none(self):
        self.assertIsNone(models.device_art("iPhone99,9"))  # UI falls back to a generic outline
        self.assertIsNone(models.device_art("iPad13,1"))
        self.assertIsNone(models.device_art(None))
        self.assertIsNone(models.device_art(""))


if __name__ == "__main__":
    unittest.main()
