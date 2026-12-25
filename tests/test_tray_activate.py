"""Tray / menu-bar "Activate" shortcut and webui.activate_connected().

These exercise the Windows tray wiring and the activation helper at the code level (the live
native GUI can't run headless). Run: python -m unittest discover tests
"""
import os
import sys
import tempfile
import unittest
from unittest import mock
from unittest.mock import MagicMock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp())
for _name in ("pymobiledevice3", "pymobiledevice3.usbmux", "pymobiledevice3.ca", "pymobiledevice3.exceptions",
              "pymobiledevice3.lockdown", "pymobiledevice3.services", "pymobiledevice3.services.diagnostics",
              "pymobiledevice3.services.mobile_activation", "pymobiledevice3.services.mobile_config",
              "pymobiledevice3.services.mobile_image_mounter",
              "cryptography", "cryptography.x509", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization", "keyring"):
    sys.modules.setdefault(_name, MagicMock())
for _exc in ("CloudConfigurationAlreadyPresentError", "MobileActivationException", "ProfileError"):
    if not isinstance(getattr(sys.modules["pymobiledevice3.exceptions"], _exc, None), type):
        setattr(sys.modules["pymobiledevice3.exceptions"], _exc, type(_exc, (Exception,), {}))


# ---- a tiny fake pystray so the tray can be built without the real library / a display ----
class _FakeMenuItem:
    def __init__(self, text, action, default=False, **kw):
        self.text, self.action, self.default = text, action, default


class _FakeMenu:
    def __init__(self, *items):
        self.items = items


class _FakeIcon:
    last = None

    def __init__(self, name, image, title, menu=None):
        self.name, self.image, self.title, self.menu = name, image, title, menu
        _FakeIcon.last = self

    def run(self):
        pass

    def stop(self):
        pass


_fake_pystray = MagicMock()
_fake_pystray.Menu = _FakeMenu
_fake_pystray.MenuItem = _FakeMenuItem
_fake_pystray.Icon = _FakeIcon
sys.modules["pystray"] = _fake_pystray

# ---- a tiny fake webview.menu for the macOS menu builder ----
_fake_webview = MagicMock()
_menu_mod = MagicMock()


class _MMenu:
    def __init__(self, title, items):
        self.title, self.items = title, items


class _MAction:
    def __init__(self, text, action):
        self.text, self.action = text, action


class _MSep:
    pass


_menu_mod.Menu, _menu_mod.MenuAction, _menu_mod.MenuSeparator = _MMenu, _MAction, _MSep
sys.modules["webview"] = _fake_webview
sys.modules["webview.menu"] = _menu_mod

from iactivator import tray, webui  # noqa: E402


def _texts(items):
    return [getattr(i, "text", None) for i in items]


ACT = "Активировать подключённый iPhone"


class WindowsTray(unittest.TestCase):
    def setUp(self):
        # don't need Pillow for the icon image in a test
        self._p = mock.patch.object(tray, "_tray_image", lambda: None)
        self._p.start()
        self.addCleanup(self._p.stop)

    def test_activate_item_is_added_and_calls_the_callback(self):
        window = MagicMock()
        on_activate = MagicMock()
        # run the (normally threaded) action synchronously so we can assert on it
        with mock.patch.object(tray, "_run_bg", side_effect=lambda fn: fn()):
            tray.start_windows_tray(window, on_activate=on_activate)
            items = _FakeIcon.last.menu.items
            self.assertIn(ACT, _texts(items))
            item = next(i for i in items if i.text == ACT)
            item.action(None, item)  # pystray calls action(icon, item)
        on_activate.assert_called_once()

    def test_no_activate_item_without_a_callback(self):
        tray.start_windows_tray(MagicMock(), on_activate=None)
        self.assertNotIn(ACT, _texts(_FakeIcon.last.menu.items))

    def test_closing_hides_to_tray_on_windows(self):
        with mock.patch.object(tray, "_IS_WIN", True):
            tray._quitting.clear()
            window = MagicMock()
            self.assertFalse(tray.on_closing(window))   # close is cancelled
            window.hide.assert_called_once()


class MacMenu(unittest.TestCase):
    def test_activate_action_present(self):
        menu = tray.mac_menu(MagicMock(), on_activate=MagicMock())
        labels = [a.text for a in menu[0].items if isinstance(a, _MAction)]
        self.assertIn(ACT, labels)

    def test_no_activate_action_without_callback(self):
        menu = tray.mac_menu(MagicMock(), on_activate=None)
        labels = [a.text for a in menu[0].items if isinstance(a, _MAction)]
        self.assertNotIn(ACT, labels)


class ActivateConnected(unittest.TestCase):
    def _patches(self, serials):
        """Patch the pieces activate_connected touches; returns (run_or_queue, notify) mocks."""
        roq = MagicMock(return_value=0)
        notif = MagicMock()
        return (
            mock.patch.object(webui.STATE, "run", return_value=serials),
            mock.patch.object(webui.core, "connected_serials", MagicMock()),
            mock.patch.object(webui.STATE, "run_or_queue", roq),
            mock.patch.object(webui.settings, "load", lambda: {"ui": {}, "last": {}}),
            mock.patch.object(webui.notify, "simple", notif),
            roq, notif,
        )

    def test_one_device_is_activated(self):
        p1, p2, p3, p4, p5, roq, notif = self._patches(["F2LWJ7K3Q1GC"])
        with p1, p2, p3, p4, p5:
            webui.activate_connected()
        self.assertEqual(roq.call_count, 1)
        self.assertEqual(roq.call_args.args[1], "F2LWJ7K3Q1GC")  # (job, serial)
        notif.assert_not_called()

    def test_several_devices_are_all_queued(self):
        p1, p2, p3, p4, p5, roq, notif = self._patches(["A", "B", "C"])
        with p1, p2, p3, p4, p5:
            webui.activate_connected()
        self.assertEqual(roq.call_count, 3)
        self.assertEqual([c.args[1] for c in roq.call_args_list], ["A", "B", "C"])

    def test_no_device_notifies_and_does_nothing(self):
        p1, p2, p3, p4, p5, roq, notif = self._patches([])
        with p1, p2, p3, p4, p5:
            webui.activate_connected()
        roq.assert_not_called()
        notif.assert_called_once()

    def test_explicit_serial_skips_the_device_scan(self):
        roq = MagicMock(return_value=0)
        run = MagicMock()
        with mock.patch.object(webui.STATE, "run", run), \
             mock.patch.object(webui.STATE, "run_or_queue", roq), \
             mock.patch.object(webui.settings, "load", lambda: {"ui": {}, "last": {}}), \
             mock.patch.object(webui.notify, "simple", MagicMock()):
            webui.activate_connected("SERIAL123")
        run.assert_not_called()                      # no device scan when a serial is given
        self.assertEqual(roq.call_args.args[1], "SERIAL123")


if __name__ == "__main__":
    unittest.main()
