"""System tray icon on Windows and a menu-bar menu on macOS.

Windows has no native tray in pywebview, so we use pystray in a background thread;
there, closing the window (X) hides it to the tray instead of quitting. macOS already
shows an app menu bar, so we just add our own items to it via pywebview's menu.
"""
from __future__ import annotations

import platform
import threading

from . import __version__
from .i18n import t

_IS_WIN = platform.system() == "Windows"
_quitting = threading.Event()
_icon = None


def _tray_image():
    """A small blue rounded icon with a lightning bolt — no asset file needed."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((6, 6, 58, 58), radius=14, fill=(10, 132, 255, 255))
    d.polygon([(37, 11), (21, 37), (31, 37), (27, 53), (45, 25), (34, 25)], fill="white")
    return img


def _show(window):
    window.show()
    window.restore()


def _run_bg(fn) -> None:
    """Run a menu/tray action off the GUI thread — it may read the device list (a few seconds),
    which must never freeze the tray icon or the macOS menu bar."""
    if fn is None:
        return
    threading.Thread(target=lambda: _safe(fn), daemon=True).start()


def _safe(fn) -> None:
    try:
        fn()
    except Exception:
        pass  # a menu action must never crash the tray / GUI


def start_windows_tray(window, on_activate=None):
    """Run the tray icon in a daemon thread (Windows only).

    `on_activate`, when given, adds an "Activate the connected iPhone" item so a tech can plug a
    phone in and start activation straight from the tray, without opening the window."""
    import pystray
    global _icon
    items = [pystray.MenuItem(t("Показать окно"), lambda icon, item: _show(window), default=True)]
    if on_activate is not None:
        items.append(pystray.MenuItem(t("Активировать подключённый iPhone"),
                                      lambda icon, item: _run_bg(on_activate)))
    items.append(pystray.MenuItem(t("Выход"), lambda icon, item: _quit(window)))
    _icon = pystray.Icon("iActivator", _tray_image(), f"iActivator {__version__}",
                         menu=pystray.Menu(*items))
    threading.Thread(target=_icon.run, daemon=True).start()


def _quit(window):
    _quitting.set()
    if _icon is not None:
        _icon.stop()
    window.destroy()


def on_closing(window) -> bool:
    """Window-close handler. On Windows, X hides to the tray instead of quitting
    (return False cancels the close). Elsewhere the close goes through."""
    if _IS_WIN and not _quitting.is_set():
        window.hide()
        return False
    return True


def mac_menu(window, on_activate=None):
    """Top menu-bar items for macOS; harmless (ignored) on other systems.

    `on_activate`, when given, adds an "Activate the connected iPhone" item so the tech can just
    plug a phone in and start activation from the menu bar. (The macOS menu is built once at start,
    so this is a single action on the connected phone rather than a live per-device list.)"""
    from webview.menu import Menu, MenuAction, MenuSeparator
    items = [MenuAction(t("Показать окно"), lambda: _show(window))]
    if on_activate is not None:
        items.append(MenuAction(t("Активировать подключённый iPhone"), lambda: _run_bg(on_activate)))
    items += [MenuSeparator(), MenuAction(t("Выход"), window.destroy)]
    return [Menu("iActivator", items)]
