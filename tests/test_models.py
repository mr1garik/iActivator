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


if __name__ == "__main__":
    unittest.main()
