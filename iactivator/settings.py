"""Saved Wi-Fi networks, last-used form values and program preferences.

Network names and options live in settings.json; passwords go to the OS password
store (Keychain on macOS, Credential Manager on Windows) via keyring, with a local
file fallback when the keychain refuses an unsigned build (see _kr_set below).
export_data()/import_data() move all of it to another computer in one JSON file.
"""
from __future__ import annotations

import base64
import functools
import json
import locale
import re
import subprocess
import sys
import threading
from datetime import datetime

import keyring

from . import __version__, history
from .core import app_data_dir
from .i18n import t


@functools.lru_cache(maxsize=1)
def system_lang() -> str:
    """The OS display language mapped to one of our UI languages (ru/uk/en).

    Used as the default on first launch: a Russian system gets Russian, a
    Ukrainian system Ukrainian, anything else English.
    """
    code = ""
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=3).stdout
            m = re.search(r'"([a-zA-Z]{2})', out)
            code = m.group(1) if m else ""
        elif sys.platform == "win32":
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = locale.windows_locale.get(lcid, "")
    except Exception:
        pass
    if not code:
        try:
            code = locale.getdefaultlocale()[0] or ""
        except Exception:
            code = ""
    code = code.lower()
    if code.startswith("uk"):
        return "uk"
    if code.startswith("ru"):
        return "ru"
    return "en"

SERVICE = "iActivator Wi-Fi"

# Wi-Fi password storage.
# First choice is the OS password store (Keychain / Credential Manager) via keyring. But an
# unmanaged macOS build is not code-signed, and the Keychain then refuses access with
# errSecAuthFailed (-67030, "make sure executable is signed") — so set/get/delete all fail and
# the user cannot save a Wi-Fi password at all. When that happens we fall back to a local file
# in the data folder (0600, lightly obfuscated — not strong encryption, just not plain text),
# so the feature keeps working on an unsigned build. The keychain is still preferred whenever
# it answers; the file is only a backstop.
_SECRETS_FILE = "wifi_secrets.json"
_sec_lock = threading.Lock()


def _secrets_path():
    return app_data_dir() / _SECRETS_FILE


def _obfus(s: str) -> str:
    return base64.b64encode((s or "").encode("utf-8")).decode("ascii")


def _deobfus(s: str) -> str:
    try:
        return base64.b64decode((s or "").encode("ascii")).decode("utf-8")
    except Exception:
        return ""


def _file_load() -> dict:
    try:
        d = json.loads(_secrets_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _file_save(d: dict) -> None:
    import os
    p = _secrets_path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for f in (tmp, None):
        try:
            os.chmod(tmp if f is tmp else p, 0o600)
        except Exception:
            pass
        if f is tmp:
            tmp.replace(p)


def _kr_set(ssid: str, password: str) -> None:
    """Store a Wi-Fi password: keychain if it works, otherwise the local fallback file."""
    try:
        keyring.set_password(SERVICE, ssid, password)
        with _sec_lock:  # keychain took it — drop any stale file copy so the two can't disagree
            d = _file_load()
            if d.pop(ssid, None) is not None:
                _file_save(d)
        return
    except Exception:
        pass
    with _sec_lock:
        d = _file_load()
        d[ssid] = _obfus(password)
        _file_save(d)


def _kr_get(ssid: str) -> str:
    try:
        v = keyring.get_password(SERVICE, ssid)
        if v:
            return v
    except Exception:
        pass
    with _sec_lock:
        return _deobfus(_file_load().get(ssid, ""))


def _kr_del(ssid: str) -> None:
    try:
        keyring.delete_password(SERVICE, ssid)
    except Exception:
        pass
    with _sec_lock:
        d = _file_load()
        if d.pop(ssid, None) is not None:
            _file_save(d)


THEMES = ("auto", "light", "dark", "night", "mint", "graphite")
CLEANUP_DAYS = (0, 30, 90, 180, 365)  # 0 = keep everything
LANGS = ("ru", "en", "uk")
EXPORT_KIND = "iActivator settings"
_lock = threading.Lock()


def _path():
    return app_data_dir() / "settings.json"


def load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("networks", [])
    data.setdefault("last", {})
    data.setdefault("ui", {})
    data["ui"].setdefault("theme", "auto")
    data["ui"].setdefault("lang", system_lang())
    data["ui"].setdefault("notify", True)
    data["ui"].setdefault("lite", False)
    data["ui"].setdefault("anim", True)
    data["ui"].setdefault("glass", False)
    data["ui"].setdefault("gpu_accel", False)
    data["ui"].setdefault("start_top", False)
    data["ui"].setdefault("confirm_run", True)
    data["ui"].setdefault("cleanup_days", 0)
    data["ui"].setdefault("shop", {"name": "", "phone": "", "address": "", "warranty_months": 0})
    data.setdefault("presets", {})
    data.setdefault("star", {})
    data.setdefault("projects", {})
    return data


def projects_status() -> dict:
    """Whether to show the 'my other projects' banner — once after the app is updated to a new
    version (never on a first install). On the very first run it just records the current version
    as a baseline and shows nothing; it reappears after each later version change."""
    from . import __version__
    data = load()
    s = data.setdefault("projects", {})
    prev = s.get("shown_version")
    if prev is None:  # first run on this install: remember the version, show nothing yet
        s["shown_version"] = __version__
        _save(data)
        return {"due": False, "version": __version__}
    return {"due": prev != __version__, "version": __version__}


def mark_projects() -> None:
    """Remember the projects banner was shown for this version, so it doesn't repeat until the
    next update."""
    from . import __version__
    data = load()
    data.setdefault("projects", {})["shown_version"] = __version__
    _save(data)


def star_status() -> dict:
    """Whether to invite the user to star the project on GitHub. Shown once per new
    version (e.g. right after an update) and never again once they've starred."""
    from . import __version__
    s = load().get("star", {})
    due = not s.get("starred") and s.get("shown_version") != __version__
    return {"due": due, "version": __version__}


def mark_star(starred: bool = False) -> None:
    """Remember that the star invite was shown for this version; starred=True hides it for good."""
    from . import __version__
    data = load()
    s = data.setdefault("star", {})
    s["shown_version"] = __version__
    if starred:
        s["starred"] = True
    _save(data)


def _save(data: dict) -> None:
    tmp = _path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_path())


def save_network(ssid: str, password: str, security: str, hidden: bool, nomac: bool) -> None:
    ssid = ssid.strip()
    with _lock:
        data = load()
        nets = [n for n in data["networks"] if n["ssid"] != ssid]
        nets.insert(0, {"ssid": ssid, "security": security, "hidden": hidden, "nomac": nomac})
        data["networks"] = nets
        _save(data)
    if password:
        _kr_set(ssid, password)


def get_password(ssid: str) -> str:
    return _kr_get(ssid) or ""


def delete_network(ssid: str) -> None:
    with _lock:
        data = load()
        data["networks"] = [n for n in data["networks"] if n["ssid"] != ssid]
        _save(data)
    _kr_del(ssid)


PRESET_KEYS = ("language", "region", "timezone", "h24", "activate", "skip_setup", "supervise",
               "organization", "ssid", "auto")
PRESET_MAX = 30
NAME_MAX = 40


def save_last(values: dict) -> None:
    """Remember non-secret form values (language, region, …) for the next launch."""
    with _lock:
        data = load()
        data["last"] = {k: values[k] for k in PRESET_KEYS if k in values}
        _save(data)


def save_preset(name: str, values: dict) -> str | None:
    """A named setup the user can apply with one click (language, region, Wi-Fi name, mode…).
    No Wi-Fi password is stored here — the network keeps its own. Returns the saved name, or
    None if the name is empty."""
    name = (name or "").strip()[:NAME_MAX]
    if not name:
        return None
    with _lock:
        data = load()
        data["presets"][name] = {k: values[k] for k in PRESET_KEYS if k in values}
        # Keep the newest PRESET_MAX if somehow over the limit.
        if len(data["presets"]) > PRESET_MAX:
            for extra in list(data["presets"])[:-PRESET_MAX]:
                del data["presets"][extra]
        _save(data)
    return name


def delete_preset(name: str) -> None:
    with _lock:
        data = load()
        if data["presets"].pop(name, None) is not None:
            _save(data)


def save_ui(values: dict) -> None:
    """Program preferences (theme, …)."""
    with _lock:
        data = load()
        if values.get("theme") in THEMES:
            data["ui"]["theme"] = values["theme"]
        if values.get("lang") in LANGS:
            data["ui"]["lang"] = values["lang"]
        if isinstance(values.get("notify"), bool):
            data["ui"]["notify"] = values["notify"]
        if isinstance(values.get("lite"), bool):
            data["ui"]["lite"] = values["lite"]
        if isinstance(values.get("anim"), bool):
            data["ui"]["anim"] = values["anim"]
        if isinstance(values.get("glass"), bool):
            data["ui"]["glass"] = values["glass"]
        if isinstance(values.get("festive"), bool):
            data["ui"]["festive"] = values["festive"]
        if isinstance(values.get("pinned"), bool):
            data["ui"]["pinned"] = values["pinned"]
        if isinstance(values.get("a11y"), bool):
            data["ui"]["a11y"] = values["a11y"]
        if isinstance(values.get("wide"), bool):
            data["ui"]["wide"] = values["wide"]
        if isinstance(values.get("actcard_w"), (int, float)) and not isinstance(values.get("actcard_w"), bool):
            w = int(values["actcard_w"])
            data["ui"]["actcard_w"] = w if 240 <= w <= 640 else 0
        if isinstance(values.get("gpu_accel"), bool):
            data["ui"]["gpu_accel"] = values["gpu_accel"]
        if isinstance(values.get("start_top"), bool):
            data["ui"]["start_top"] = values["start_top"]
        if isinstance(values.get("confirm_run"), bool):
            data["ui"]["confirm_run"] = values["confirm_run"]
        if values.get("cleanup_days") in CLEANUP_DAYS:
            data["ui"]["cleanup_days"] = values["cleanup_days"]
        if isinstance(values.get("labels"), dict):
            from .labels import options  # checks every value; unknown ones are dropped
            data["ui"]["labels"] = options({"labels": {**data["ui"].get("labels", {}), **values["labels"]}})
        if isinstance(values.get("shop"), dict):
            shop = {**data["ui"].get("shop", {}), **values["shop"]}
            data["ui"]["shop"] = {
                "name": str(shop.get("name", ""))[:80], "phone": str(shop.get("phone", ""))[:40],
                "address": str(shop.get("address", ""))[:120],
                "warranty_months": int(shop["warranty_months"]) if str(shop.get("warranty_months", "")).strip().isdigit() else 0,
            }
        _save(data)


def save_window(geom: dict) -> None:
    """Remember the window size and position so it reopens where the user left it."""
    with _lock:
        data = load()
        win = dict(data["ui"].get("window", {}))
        for k in ("w", "h", "x", "y"):
            if isinstance(geom.get(k), (int, float)):
                win[k] = int(geom[k])
        data["ui"]["window"] = win
        _save(data)


def get_window() -> dict:
    return load()["ui"].get("window", {})


def _keybag():
    return app_data_dir() / "supervision_keybag.pem"


def export_data(secrets: bool, include_history: bool) -> dict:
    data = load()
    nets = []
    for n in data["networks"]:
        n = dict(n)
        if secrets:
            n["password"] = get_password(n["ssid"])
        nets.append(n)
    out = {"kind": EXPORT_KIND, "version": __version__, "exported": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
           "networks": nets, "last": data["last"], "ui": data["ui"]}
    if secrets and _keybag().exists():
        out["supervision_keybag"] = base64.b64encode(_keybag().read_bytes()).decode()
    if include_history:
        out["history"] = history.export()
    return out


def import_data(src: dict) -> list[str]:
    """Merge an exported file into this computer's settings; returns what was done, for the journal."""
    if not isinstance(src, dict) or src.get("kind") != EXPORT_KIND:
        raise ValueError(t("Это не файл настроек iActivator"))
    done = []
    nets = [n for n in src.get("networks", []) if isinstance(n, dict) and str(n.get("ssid", "")).strip()]
    for n in reversed(nets):  # save_network puts each at the top; keep the file's order
        save_network(n["ssid"], n.get("password", ""), n.get("security", "Any"), bool(n.get("hidden")), bool(n.get("nomac", True)))
    if nets:
        with_pass = sum(1 for n in nets if n.get("password"))
        done.append(t("Сети Wi-Fi: {n}", n=len(nets)) + (t(" (с паролями: {n})", n=with_pass) if with_pass else t(" (без паролей)")))
    with _lock:
        data = load()
        if isinstance(src.get("last"), dict):
            data["last"] = src["last"]
            done.append(t("Язык, регион и режимы"))
        if isinstance(src.get("ui"), dict) and src["ui"].get("theme") in THEMES:
            data["ui"]["theme"] = src["ui"]["theme"]
        if isinstance(src.get("ui"), dict) and src["ui"].get("lang") in LANGS:
            data["ui"]["lang"] = src["ui"]["lang"]
            done.append(t("Тема оформления"))
        _save(data)
    if src.get("supervision_keybag"):
        key = base64.b64decode(src["supervision_keybag"])
        if not _keybag().exists():
            _keybag().write_bytes(key)
            done.append(t("Ключ контролируемого режима"))
        elif _keybag().read_bytes() != key:
            done.append(t("⚠ Ключ контролируемого режима не заменён: на этом компьютере уже есть свой"))
    if isinstance(src.get("history"), dict):
        done.append(t("История: устройств {n}", n=history.merge(src["history"])))
    return done
