"""Wi-Fi password storage falls back to a local file when the OS keychain refuses
(e.g. an unsigned macOS build: errSecAuthFailed -67030). Run: python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp())
for _name in ("pymobiledevice3", "pymobiledevice3.usbmux", "pymobiledevice3.ca", "pymobiledevice3.exceptions",
              "pymobiledevice3.lockdown", "pymobiledevice3.services", "pymobiledevice3.services.diagnostics",
              "pymobiledevice3.services.mobile_activation", "pymobiledevice3.services.mobile_config",
              "cryptography", "cryptography.x509", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization"):
    sys.modules.setdefault(_name, MagicMock())
for _exc in ("CloudConfigurationAlreadyPresentError", "MobileActivationException", "ProfileError"):
    if not isinstance(getattr(sys.modules["pymobiledevice3.exceptions"], _exc, None), type):
        setattr(sys.modules["pymobiledevice3.exceptions"], _exc, type(_exc, (Exception,), {}))
sys.modules.setdefault("keyring", MagicMock())
import shutil  # noqa: E402
from unittest import mock  # noqa: E402
from iactivator import settings  # noqa: E402


class WifiSecrets(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        for name in ("_path",):
            p = mock.patch.object(settings, name, lambda: self.dir / "settings.json")
            p.start(); self.addCleanup(p.stop)
        d = mock.patch.object(settings, "app_data_dir", lambda: self.dir)
        d.start(); self.addCleanup(d.stop)

    def _break_keychain(self):
        """Make every keyring call fail like an unsigned macOS app does."""
        err = Exception("Can't store password on keychain: (-67030, 'Security Auth Failure')")
        kr = mock.patch.object(settings, "keyring", MagicMock(
            set_password=MagicMock(side_effect=err),
            get_password=MagicMock(side_effect=err),
            delete_password=MagicMock(side_effect=err)))
        kr.start(); self.addCleanup(kr.stop)

    def test_fallback_roundtrip_when_keychain_refuses(self):
        self._break_keychain()
        settings.save_network("Gp", "12345678", "WPA2", False, True)
        # The password survives even though the keychain refused it.
        self.assertEqual(settings.get_password("Gp"), "12345678")
        # It landed in the fallback file, not in plain text, with tight permissions.
        sp = settings._secrets_path()
        self.assertTrue(sp.exists())
        self.assertNotIn("12345678", sp.read_text(encoding="utf-8"))
        if os.name == "posix":
            self.assertEqual(sp.stat().st_mode & 0o777, 0o600)
        # Deleting the network clears the stored password too.
        settings.delete_network("Gp")
        self.assertEqual(settings.get_password("Gp"), "")

    def test_keychain_preferred_when_it_works(self):
        kr = mock.patch.object(settings, "keyring", MagicMock(
            set_password=MagicMock(return_value=None),
            get_password=MagicMock(return_value="fromkeychain"),
            delete_password=MagicMock(return_value=None)))
        kr.start(); self.addCleanup(kr.stop)
        settings.save_network("Home", "realpass123", "WPA2", False, True)
        self.assertEqual(settings.get_password("Home"), "fromkeychain")
        # Keychain accepted it, so no fallback file entry is kept for this ssid.
        self.assertNotIn("Home", settings._file_load())


if __name__ == "__main__":
    unittest.main()
