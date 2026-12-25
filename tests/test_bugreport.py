"""The bug report pre-fills the last error, so issues arrive with the real problem
instead of an empty template (see issue #18)."""
import os
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch, MagicMock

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

from iactivator import webui, applog, i18n  # noqa: E402


class SmartBugReport(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("ru")
        applog._entries.clear()
        # No device enumeration during tests; redaction has nothing to strip.
        p = patch.object(webui, "_device_identifiers", return_value=[])
        p.start()
        self.addCleanup(p.stop)

    def test_last_error_line_picks_the_most_recent_error(self):
        applog.add("✅ Готово")
        applog.add("❌ usbmuxd closed the connection.")
        self.assertIn("usbmuxd closed the connection", webui._last_error_line())

    def test_last_error_line_empty_without_errors(self):
        applog.add("✅ Всё хорошо")
        self.assertEqual(webui._last_error_line(), "")

    def test_issue_url_prefills_last_error_when_note_empty(self):
        applog.add("❌ usbmuxd closed the connection.")
        url = webui._github_issue_url("")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertIn("usbmuxd closed the connection", q["title"][0])   # not the generic title
        self.assertIn("usbmuxd closed the connection", q["body"][0])    # body carries the error

    def test_user_note_wins_over_auto_error(self):
        applog.add("❌ usbmuxd closed the connection.")
        url = webui._github_issue_url("Activation hangs at 50%")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertIn("Activation hangs at 50%", q["title"][0])
        self.assertNotIn("usbmuxd", q["body"][0])  # auto prefill skipped when the user wrote a note

    def test_report_text_shows_last_error_when_no_note(self):
        applog.add("❌ usbmuxd closed the connection.")
        text = webui._report_text("")
        self.assertIn("usbmuxd closed the connection", text)


if __name__ == "__main__":
    unittest.main()
