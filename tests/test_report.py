"""The PDF report and the one-page device passport build without error and land in
the reports folder."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp())

# Stub the native device libraries so report (via core) imports without a phone stack.
for _name in ("pymobiledevice3", "pymobiledevice3.usbmux", "pymobiledevice3.ca", "pymobiledevice3.exceptions",
              "pymobiledevice3.lockdown", "pymobiledevice3.services", "pymobiledevice3.services.diagnostics",
              "pymobiledevice3.services.mobile_activation", "pymobiledevice3.services.mobile_config",
              "cryptography", "cryptography.x509", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization"):
    sys.modules.setdefault(_name, MagicMock())
for _exc in ("CloudConfigurationAlreadyPresentError", "MobileActivationException", "ProfileError"):
    if not isinstance(getattr(sys.modules["pymobiledevice3.exceptions"], _exc, None), type):
        setattr(sys.modules["pymobiledevice3.exceptions"], _exc, type(_exc, (Exception,), {}))

try:
    from iactivator import report
    _HAVE_FPDF = True
except Exception:  # fpdf2 genuinely missing
    _HAVE_FPDF = False

INFO = {
    "model_name": "iPhone 13", "model": "iPhone14,5", "serial": "ABCDEF123456",
    "imei": "350000000000001", "imei2": "350000000000002", "ios": "17.5", "build": "21F79",
    "capacity": "128 ГБ", "baseband": "1.0", "activation": "Activated",
    "battery": {"health": 91, "full_mah": 3100, "design_mah": 3240, "cycles": 150, "level": 80},
}
RESULTS = [
    {"name": "Локатор (блокировка активации)", "status": "ok", "detail": "Блокировки нет"},
    {"name": "Экран", "status": "ok", "detail": ""},
    {"name": "Аккумулятор", "status": "warn", "detail": "Износ"},
]


@unittest.skipUnless(_HAVE_FPDF, "fpdf2 not installed")
class Passport(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def _build(self, **kw):
        with patch.object(report, "reports_dir", return_value=self.tmp):
            return report.build_passport(INFO, RESULTS, lang=kw.get("lang", "ru"))

    def test_passport_is_a_pdf_in_the_reports_folder(self):
        path = self._build()
        self.assertTrue(path.exists())
        self.assertEqual(path.suffix, ".pdf")
        self.assertEqual(path.parent, self.tmp)
        self.assertGreater(path.stat().st_size, 1000)
        with open(path, "rb") as f:
            self.assertEqual(f.read(4), b"%PDF")

    def test_passport_works_without_results(self):
        with patch.object(report, "reports_dir", return_value=self.tmp):
            path = report.build_passport(INFO, None, lang="ru")
        self.assertTrue(path.exists())

    def test_passport_builds_in_english(self):
        path = self._build(lang="en")
        self.assertTrue(path.exists())

    def test_report_and_passport_both_build(self):
        with patch.object(report, "reports_dir", return_value=self.tmp):
            r = report.build_pdf(INFO, RESULTS, None, lang="ru")
            p = report.build_passport(INFO, RESULTS, lang="ru")
        self.assertNotEqual(r.name, p.name)
        self.assertTrue(r.exists() and p.exists())


if __name__ == "__main__":
    unittest.main()
