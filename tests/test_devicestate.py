"""Tests for the calm device-state hints. Run: python -m unittest discover tests"""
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

from iactivator import core, i18n  # noqa: E402


class DeviceStateHint(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("ru")

    def test_restore_mode_is_recognised(self):
        e = Exception("Incorrect mode returned. Got: {'Type': 'com.apple.mobile.restored', "
                      "'HardwareModel': 'V64sAP'}")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("восстановлен", hint.lower())

    def test_prohibited_read_is_treated_as_not_paired(self):
        e = Exception("lockdownd does not allow reading this value.")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("довер", hint.lower())

    def test_explicit_not_paired(self):
        self.assertIsNotNone(core.device_state_hint(Exception("Device is not paired.")))

    def test_real_error_gets_no_hint(self):
        self.assertIsNone(core.device_state_hint(Exception("totally unexpected failure")))

    def test_hint_is_translated(self):
        i18n.set_lang("en")
        hint = core.device_state_hint(Exception("Device is not paired."))
        self.assertIn("Trust This Computer", hint)


if __name__ == "__main__":
    unittest.main()
