"""Browser UI: a small local HTTP server (127.0.0.1 only) + one HTML page.

Used instead of Tkinter because the system Tk shipped with macOS is deprecated and
renders blank windows on recent versions; a browser works the same everywhere.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import json
import platform
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, applog, autostart, core, devicetext, documents, driver, history, i18n, notify, report, settings, single, tray, update
from .i18n import t

# Set by main.py before main() runs: the moment the process started, before the program's
# modules (notably the device library) were imported. Used only for startup timing.
PROCESS_START = None

# The iPhone's language and region. Shown the same in every program language: each language
# by its own name (endonym), each region by its English name. So the lists need no translation
# and a Pole looking for Polish sees "Polski".
LANGUAGES = [
    ("Українська", "uk"), ("Русский", "ru"), ("English (US)", "en"), ("English (UK)", "en-GB"),
    ("Polski", "pl"), ("Deutsch", "de"), ("Français", "fr"), ("Español", "es"), ("Italiano", "it"),
    ("Português (Brasil)", "pt-BR"), ("Türkçe", "tr"), ("Română", "ro"), ("Čeština", "cs"),
    ("Slovenčina", "sk"), ("Magyar", "hu"), ("Қазақша", "kk"), ("עברית", "he"), ("العربية", "ar"),
    ("中文 (简体)", "zh-Hans"), ("中文 (繁體)", "zh-Hant"), ("日本語", "ja"), ("한국어", "ko"),
]

REGIONS = [
    ("Ukraine", "UA", "Europe/Kyiv"), ("Poland", "PL", "Europe/Warsaw"),
    ("Germany", "DE", "Europe/Berlin"), ("Czechia", "CZ", "Europe/Prague"),
    ("Moldova", "MD", "Europe/Chisinau"), ("Romania", "RO", "Europe/Bucharest"),
    ("Kazakhstan", "KZ", "Asia/Almaty"), ("Georgia", "GE", "Asia/Tbilisi"),
    ("Türkiye", "TR", "Europe/Istanbul"), ("United Kingdom", "GB", "Europe/London"),
    ("France", "FR", "Europe/Paris"), ("Italy", "IT", "Europe/Rome"),
    ("Spain", "ES", "Europe/Madrid"), ("Israel", "IL", "Asia/Jerusalem"),
    ("UAE", "AE", "Asia/Dubai"), ("United States", "US", "America/New_York"),
    ("Canada", "CA", "America/Toronto"), ("China", "CN", "Asia/Shanghai"),
]

ACTIVATION = {"Activated": "активирован", "Unactivated": "не активирован"}

# Shown on the About page. Wallets: (coin and network, address).
INSTAGRAM = "https://www.instagram.com/perminov.george"
PANIC_READER = "https://github.com/mr1garik/ios-panic-reader"
IFLASHER = update.IFLASHER_URL
REPO = "https://github.com/mr1garik/iActivator"
# Links the About page is allowed to open in the browser via /api/open-url.
OPEN_URL_ALLOWED = {INSTAGRAM, PANIC_READER, IFLASHER, REPO}
WALLETS: list[tuple[str, str]] = [("USDT (TRC20)", "TQKtZpsdz7pm9cuXWPE3ZQEboPHva4Uuas")]

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")


_wallet_qr_cache: dict = {}


def _wallets_with_qr() -> list:
    """Each wallet as [name, address, qr_rows] where qr_rows is the QR matrix ('0101' strings)
    so the About page can draw a scannable code. Built once and cached."""
    out = []
    for name, addr in WALLETS:
        rows = _wallet_qr_cache.get(addr)
        if rows is None:
            try:
                import segno
                rows = ["".join("1" if c else "0" for c in row) for row in segno.make(addr, error="m").matrix]
            except Exception:
                rows = []
            _wallet_qr_cache[addr] = rows
        out.append([name, addr, rows])
    return out


def _about() -> dict:
    try:
        from importlib.metadata import version
        pmd3 = version("pymobiledevice3")
    except Exception:
        pmd3 = "—"
    return {
        "version": __version__,
        "system": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "pymobiledevice3": pmd3,
        "data_dir": str(core.app_data_dir()),
        "instagram": INSTAGRAM,
        "repo": REPO,
        # Empty at startup; the update check reports whether iFlasher has a published release
        # yet and the page enables the promo from /api/update (update.IFLASHER_URL).
        "iflasher": "",
        "wallets": _wallets_with_qr(),
        "autostart_supported": autostart.supported(),
        "driver_supported": driver.supported(),
        "autostart": autostart.is_enabled(),
        "windows": sys.platform == "win32",
        # True when the native window was created transparent: only with the "glass" look on, and
        # only where it's supported (macOS vibrancy / Windows — not packaged Linux, which has no
        # window). The page then makes its background see-through. The window is created from the
        # same setting at launch, so this is consistent until the next restart.
        "transparent": sys.platform in ("win32", "darwin") and settings.load()["ui"].get("glass") is True,
    }


def _size(n: int) -> str:
    if n < 1024 * 1024:
        return t("{n} КБ", n=max(1, round(n / 1024)) if n else 0)
    return t("{n} МБ", n=f"{n / 1024 / 1024:.1f}")


def open_url(url: str) -> bool:
    """Open a link in the default browser through the OS, not Python's webbrowser.

    In a packaged build (PyInstaller, and a macOS .app) webbrowser.open often does nothing:
    the frozen app has no console and a minimal environment, so it finds no browser. The
    system opener (`open`, `start`/os.startfile, `xdg-open`) always works. webbrowser stays
    as a last resort."""
    try:
        if sys.platform == "win32":
            import os
            os.startfile(url)  # noqa: S606 - opens the default browser for an http(s) URL
        elif sys.platform == "darwin":
            subprocess.Popen(["open", url])
        else:
            subprocess.Popen(["xdg-open", url])
        return True
    except Exception:
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False


def _open_folder(path: str) -> None:
    if sys.platform == "win32":
        import os
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class State:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.lock = threading.Lock()
        self.busy = False
        self.current = ""  # serial of the phone the running job works on
        self.queue: list[dict] = []  # phones waiting in auto mode: {"serial", "make"}
        self.labels: dict[str, str] = {}
        self.last_device_error = ""
        self.steps: list[dict] = []  # live activation checklist shown in the UI
        self.applelogin = None  # an owner Apple ID sign-in in progress (core.AppleIDActivation)
        self.activation_lock = ""  # serial of a phone whose activation just hit Activation Lock
        self.web_focus_ts = 0.0  # monotonic time the open window last reported it has focus

    def log(self, msg: str, serial: str = "", level: str = "") -> None:
        applog.add(msg, serial, level)

    def set_steps(self, names: list) -> None:
        self.steps = [{"name": n, "status": "pending", "detail": ""} for n in names]

    def set_step(self, name: str, status: str, detail: str = "") -> None:
        for s in self.steps:
            if s["name"] == name:
                s["status"], s["detail"] = status, detail
                return

    def fail_running_steps(self, detail: str = "") -> None:
        for s in self.steps:
            if s["status"] in ("run", "pending"):
                s["status"], s["detail"] = ("error", detail) if s["status"] == "run" else ("skipped", "")

    def run(self, coro, timeout: float = 120):
        """Run a coroutine on the device loop and wait for its result, at most `timeout` seconds.

        Without a limit, an iPhone or Apple service that stops answering would leave the request
        thread waiting forever, and the window polls every few seconds: threads would pile up.
        On timeout the operation is cancelled (its connection is closed) and an error is raised."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return fut.result(timeout)
        except concurrent.futures.TimeoutError:
            fut.cancel()
            raise TimeoutError(t("Нет ответа от iPhone или службы Apple за {n} с", n=int(timeout))) from None

    def short_label(self, serial: str) -> str:
        label = self.labels.get(serial, "")
        model = label.split(" · ")[0] if label else "iPhone"
        return f"{model} …{serial[-4:]}" if serial else model

    def run_or_queue(self, make_coro, serial: str) -> int:
        """Start now (returns 0) or put the phone in line (returns its place). A phone already
        running or waiting is not added twice."""
        with self.lock:
            if self.busy:
                if serial == self.current:
                    return -1
                for i, item in enumerate(self.queue, 1):
                    if item["serial"] == serial:
                        return i
                self.queue.append({"serial": serial, "make": make_coro})
                return len(self.queue)
        return 0 if self.run_job(make_coro, serial) else self.run_or_queue(make_coro, serial)

    async def _start_next(self) -> None:
        """After a job: start the next phone in line that is still plugged in."""
        while True:
            with self.lock:
                if not self.queue or self.busy:
                    return
                item = self.queue.pop(0)
            try:
                connected = await core.connected_serials()
            except Exception:
                connected = []
            if item["serial"] not in connected:
                self.log(t("Очередь: {label} отключён — пропускаю", label=self.short_label(item["serial"])),
                         item["serial"], "warn")
                continue
            if not self.run_job(item["make"], item["serial"]):
                with self.lock:
                    self.queue.insert(0, item)  # someone started a job meanwhile; it starts us when done
            return

    def run_job(self, make_coro, serial: str = "") -> bool:
        """Start a long job in the background; its progress goes to the log."""
        with self.lock:
            if self.busy:
                return False
            self.busy = True
            self.current = serial
            self.activation_lock = ""  # a fresh run clears any previous lock offer

        async def job():
            try:
                await make_coro()
            except core.ActivationLockError as e:
                # Not a failure to hide: the phone is iCloud-locked. Flag it so the UI can offer
                # the legitimate owner sign-in (Apple ID or passcode) right where the run ended.
                self.log(f"❌ {e}", serial)
                self.fail_running_steps(str(e))
                self.activation_lock = serial
            except core.UserFacingError as e:
                self.log(f"❌ {e}", serial)
                self.fail_running_steps(str(e))
            except Exception as e:
                hint = core.device_state_hint(e)
                if hint is not None:
                    # An expected device state (managed/supervised, booting, not trusted),
                    # not a crash: a calm explanation instead of a scary traceback.
                    self.log(f"⚠ {hint}", serial, "warn")
                    self.fail_running_steps(hint)
                else:
                    self.log(t("❌ Ошибка: ") + core.short_error(e), serial)
                    applog.exception(e, serial)
                    self.fail_running_steps(core.short_error(e))
            finally:
                with self.lock:
                    self.busy = False
                    self.current = ""
                await self._start_next()
        asyncio.run_coroutine_threadsafe(job(), self.loop)
        return True


STATE = State()


async def _with_activator(serial, fn, action, detail=""):
    act = core.Activator(serial, lambda m: STATE.log(m, serial), step=STATE.set_step)
    STATE.log(t("▶ {action}: {detail}", action=t(action), detail=detail) if detail
              else t("▶ {action}", action=t(action)), serial)
    started = time.monotonic()
    await core.CONNECTIONS.drop(serial)  # the job changes the phone (activation, erase): start clean
    try:
        await fn(act)
        history.add_event(serial, action, "ok", detail)
        STATE.log(t("✅ {action}: готово за {secs} с", action=t(action), secs=f"{time.monotonic() - started:.0f}"), serial)
        # When the window is open and focused the UI plays its own chime, so skip the OS sound
        # (the tray toast still shows). When minimised / in the tray, the OS sound is the only cue.
        focused = (time.monotonic() - STATE.web_focus_ts) < 4
        notify.phone_done(STATE.short_label(serial), action, True, sound=not focused)
    except Exception as e:
        reason = str(e) if isinstance(e, core.UserFacingError) else (core.device_state_hint(e) or core.short_error(e))
        history.add_event(serial, action, "error", reason)
        focused = (time.monotonic() - STATE.web_focus_ts) < 4
        notify.phone_done(STATE.short_label(serial), action, False, reason, sound=not focused)
        raise
    finally:
        await act.close()
        await core.CONNECTIONS.drop(serial)


async def _auto_ready(serial: str) -> bool:
    """Auto mode runs only on a phone that still needs activation and is not locked."""
    async with core.device(serial) as lockdown:
        if lockdown.all_values.get("ActivationState") != "Unactivated":
            STATE.log(t("Авто-режим: {label} уже активирован — пропускаю", label=STATE.short_label(serial)), serial)
            return False
        checks = await core.lock_checks(lockdown, core._own_cert(), True)
    bad = [c for c in checks if c["status"] == "bad"]
    if bad:
        reason = f"{bad[0]['name']}: {bad[0]['detail']}"
        STATE.log(t("⛔ Авто-режим остановлен: {reason}", reason=reason), serial, "error")
        history.add_event(serial, "Активация", "error", reason)
        return False
    return True


def _parts_checks(serial: str, parts: dict) -> list:
    """Compare the parts with the first check of this iPhone, then remember any new ones."""
    if "serials" not in parts:
        return []  # diagnostics were not readable (locked iPhone): nothing to say about parts
    baseline, since = history.parts_baseline(serial)
    when = None
    if since:
        try:
            when = datetime.strptime(since, "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y")
        except ValueError:
            when = since
    checks = core.parts_checks(parts["serials"], baseline, when)
    history.record_parts(serial, parts["serials"])
    return checks


def _record_checks(serial: str, action: str, results: list) -> None:
    bad = [r for r in results if r["status"] == "bad"]
    warn = [r for r in results if r["status"] == "warn"]
    for r in results:
        level = {"bad": "error", "warn": "warn", "ok": "ok"}.get(r["status"], "info")
        STATE.log(f"{t(action)} · {r['name']}: {r['detail']}", serial, level if level != "ok" else "debug")
    STATE.log(f"{t(action)}: " + (t("неисправностей {bad}, замечаний {warn}", bad=len(bad), warn=len(warn)) if bad or warn else t("без замечаний")),
              serial, "error" if bad else "warn" if warn else "ok")
    if bad or warn:
        detail = "; ".join(f"{r['name']}: {r['detail']}" for r in bad + warn)
        history.add_event(serial, action, "error" if bad else "warn", detail)
    else:
        history.add_event(serial, action, "ok", t("Без замечаний"))


def _wifi(d: dict):
    if not d.get("ssid"):
        return None
    return core.WifiOptions(
        ssid=d["ssid"],
        password=d.get("password", ""),
        security=d.get("security", "Any"),
        hidden=bool(d.get("hidden")),
        disable_mac_randomization=bool(d.get("nomac", True)),
    )


def _options(d: dict) -> core.SetupOptions:
    return core.SetupOptions(
        language=d.get("language", "uk").strip(),
        region=d.get("region", "UA").strip().upper(),
        timezone=d.get("timezone", "Europe/Kyiv").strip(),
        use_24h=bool(d.get("h24", True)),
        activate=bool(d.get("activate", True)),
        skip_setup=bool(d.get("skip_setup", True)),
        supervise=bool(d.get("supervise", False)),
        organization=(d.get("organization") or "iActivator").strip(),
        wifi=_wifi(d),
    )


def activate_connected(serial: str = "") -> None:
    """Start activation for the connected iPhone(s) straight from the tray / menu bar, using the
    settings last used in the window — so the tech can plug a phone in and hit "Activate" without
    opening the window. With no serial it acts on every connected phone (one runs, the rest queue).

    Safe to call from the tray / GUI thread: it only schedules work on the background loop and
    never raises. Shows a system notification when there's nothing to do, since the window may be
    hidden in the tray at the time."""
    try:
        serials = [serial] if serial else STATE.run(core.connected_serials(), timeout=10)
    except Exception as e:
        STATE.log(t("⚠ Активация из меню: не удалось прочитать устройства: {e}", e=e), level="warn")
        notify.simple(t("iActivator"), t("Не удалось прочитать подключённые устройства."), ok=False)
        return
    serials = [s for s in serials if s]
    if not serials:
        STATE.log(t("Активация из меню: нет подключённого iPhone"), level="debug")
        notify.simple(t("iActivator"), t("Нет подключённого iPhone. Подключите кабель и нажмите «Доверять»."), ok=False)
        return

    d = (settings.load().get("last") or {})
    opts = _options(d)
    action = "Активация" if opts.activate else "Настройка"
    detail = f"{opts.language}, {opts.region}" + (f", Wi-Fi «{opts.wifi.ssid}»" if opts.wifi else "")
    names = ([core.STEP_ACTIVATE] if opts.activate else []) + [core.STEP_LANG]
    names += [core.STEP_SKIP] if opts.skip_setup else []
    names += [core.STEP_WIFI] if opts.wifi else []

    def make_job(s: str):
        async def job():
            STATE.set_steps(names)  # only once it really starts, not while another phone runs
            await _with_activator(s, lambda a: a.run(opts), action, detail)
        return job

    started = 0
    for s in serials:
        place = STATE.run_or_queue(make_job(s), s)
        if place == 0:
            started += 1
    label = STATE.short_label(serials[0]) if len(serials) == 1 else f"{len(serials)} × iPhone"
    STATE.log(t("▶ Активация из меню: {label}", label=label))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code: int, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8") if isinstance(body, str) \
            else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # the window was reloaded or closed before the answer: nothing to do

    def _after_applelogin(self, res: dict, serial: str = ""):
        """Finish an Apple ID sign-in step: pass a form on to the UI, or, on success, record it
        and drop the sign-in. Credentials are never part of res."""
        if res.get("activated"):
            login, STATE.applelogin = STATE.applelogin, None
            who = serial or (login.serial if login else "")
            if login is not None:
                try:
                    STATE.run(login.close(), timeout=20)
                except Exception:
                    pass
            if who:
                history.add_event(who, "Активация", "ok", t("Вход владельца Apple ID"))
                STATE.log(t("✅ Блокировка активации снята входом владельца."), who, "ok")
            STATE.activation_lock = ""  # the lock is gone — stop offering the sign-in
        return res

    def _fail(self, e: Exception, serial: str, what: str):
        hint = core.device_state_hint(e)
        if hint is not None:
            # An expected device state (booting / restore mode / not trusted), not a
            # crash: show a calm hint without the scary traceback, and don't raise an
            # error toast over it.
            STATE.log(f"⚠ {t(what)}: {hint}", serial, "warn")
            return self._send(200, {"error": hint})
        STATE.log(f"❌ {t(what)}: {core.short_error(e)}", serial)
        applog.exception(e, serial)
        return self._send(200, {"error": core.short_error(e)})

    def _safely(self, handler) -> None:
        """No request may take the server down or leave the window without an answer."""
        try:
            handler()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            applog.exception(e)
            try:
                self._send(500, {"error": core.short_error(e)})
            except Exception:
                pass

    def do_GET(self):
        self._safely(self._do_get)

    def do_POST(self):
        self._safely(self._do_post)

    def _do_get(self):
        if self.path == "/api/report":
            return self._send(200, {"text": _report_text()})
        if self.path.startswith("/api/labels/preview"):
            # The sticker as it will print, with the saved settings: the latest phone in the
            # history, or a sample phone. Shown in Settings; nothing is saved.
            from . import labels
            try:
                devices = history.summary()["devices"]
                layout = labels.preview(labels.options(settings.load()["ui"]), devices[0] if devices else None)
            except Exception as e:
                applog.exception(e)
                return self._send(200, {"error": t("Не удалось сделать наклейку: {e}", e=core.short_error(e))})
            return self._send(200, layout)
        if self.path == "/api/history":
            return self._send(200, history.summary())
        if self.path == "/api/stats":
            return self._send(200, history.stats_report())
        if self.path == "/api/files/usage":
            u = devicetext.usage()
            return self._send(200, {**u, "size": _size(u["bytes"]), "devices": len(history.export())})
        if self.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/api/meta":
            return self._send(200, {
                "languages": [[n, c] for n, c in LANGUAGES], "regions": [[n, c, tz] for n, c, tz in REGIONS],
                "security": [[t(k), v] for k, v in core.WIFI_SECURITY.items()],
                "lang": i18n.get_lang(),
                "about": _about(),
            })
        if self.path == "/api/update/progress":
            return self._send(200, update.install_progress())
        if self.path.startswith("/api/update"):
            return self._send(200, update.status(force="force" in self.path))
        if self.path == "/api/star":
            return self._send(200, {**settings.star_status(), "url": REPO})
        if self.path == "/api/projects":
            return self._send(200, settings.projects_status())
        if self.path.startswith("/api/log"):
            if "focus=1" in self.path:  # the window is open and focused: the UI plays its own chime
                STATE.web_focus_ts = time.monotonic()
            entries, total = applog.since(int(self.path.partition("since=")[2] or 0))
            steps = [{**s, "name": t(s["name"]), "detail": t(s["detail"])} for s in STATE.steps]
            with STATE.lock:
                current = STATE.short_label(STATE.current) if STATE.busy and STATE.current else ""
                waiting = [STATE.short_label(q["serial"]) for q in STATE.queue]
            return self._send(200, {"entries": entries, "next": total, "busy": STATE.busy, "steps": steps,
                                    "current": current, "queue": waiting,
                                    "activation_lock": STATE.activation_lock})
        if self.path == "/api/driver":
            return self._send(200, _driver_status())
        if self.path.startswith("/api/devices"):
            # Polled every few seconds: cheap usbmux listing, full labels only for new devices
            # or when the page asks for a refresh.
            try:
                serials = STATE.run(core.connected_serials(), timeout=10)
                if "full=1" in self.path or any(s not in STATE.labels for s in serials):
                    STATE.labels = {d.serial: d.label() for d in STATE.run(core.list_devices(), timeout=30)}
                STATE.last_device_error = ""
                return self._send(200, [{"serial": s, "label": STATE.labels.get(s, s)} for s in serials])
            except Exception as e:
                msg = t("Не удалось получить список устройств: {e}", e=core.short_error(e))
                if msg != STATE.last_device_error:  # polled every 3 s: log a failure once, not every time
                    STATE.log("⚠ " + msg)
                    applog.exception(e)
                STATE.last_device_error = msg
                return self._send(200, {"error": msg})
        self._send(404, {"error": "not found"})

    def _do_post(self):
        # Only accept requests from our own page (blocks other websites from poking the API).
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{self.server.server_port}"):
            return self._send(403, {"error": "forbidden"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            d = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(d, dict):
                raise ValueError("not an object")
        except ValueError:
            return self._send(400, {"error": "bad request"})

        if self.path == "/api/settings":
            return self._send(200, settings.load())
        if self.path == "/api/network/password":
            return self._send(200, {"password": settings.get_password(d.get("ssid", ""))})
        if self.path == "/api/network/save":
            if not d.get("ssid", "").strip():
                return self._send(400, {"error": t("Введите имя сети")})
            settings.save_network(d["ssid"], d.get("password", ""), d.get("security", "Any"),
                                  bool(d.get("hidden")), bool(d.get("nomac", True)))
            STATE.log(t("Сеть «{ssid}» сохранена (защита {security}{hidden})", ssid=d['ssid'].strip(),
                        security=d.get('security', 'Any'), hidden=(t(", скрытая") if d.get("hidden") else "")))
            return self._send(200, settings.load())
        if self.path == "/api/network/delete":
            settings.delete_network(d.get("ssid", ""))
            STATE.log(t("Сеть «{ssid}» удалена", ssid=d.get('ssid', '')))
            return self._send(200, settings.load())
        if self.path == "/api/settings/autostart":
            on = autostart.set_enabled(bool(d.get("on")))
            STATE.log(t("Автозапуск с Windows: {state}", state=t("включён") if on else t("выключен")))
            return self._send(200, {"autostart": on})
        if self.path == "/api/window/pin":
            on = bool(d.get("on"))
            applied = _set_pinned(on)
            settings.save_ui({"pinned": on})
            STATE.log(t("Закреплённый активатор: {state}", state=t("включён") if on else t("выключен")), level="debug")
            return self._send(200, {"pinned": on, "applied": applied})
        if self.path == "/api/settings/ui":
            settings.save_ui(d)
            if "cleanup_days" in d:
                threading.Thread(target=_auto_cleanup, daemon=True).start()
            if d.get("lang") in settings.LANGS:
                i18n.set_lang(d["lang"])
            if d.get("theme"):
                STATE.log(t("Тема оформления: {theme}", theme=t(THEME_NAMES.get(d.get("theme"), d.get("theme")))), level="debug")
            if isinstance(d.get("lite"), bool):
                STATE.log(t("Экономный режим: {state}", state=t("включён") if d["lite"] else t("выключен")), level="debug")
            return self._send(200, settings.load())
        if self.path == "/api/settings/export":
            return self._send(200, _export(bool(d.get("secrets")), bool(d.get("history"))))
        if self.path == "/api/settings/import":
            try:
                done = settings.import_data(d.get("data"))
            except Exception as e:
                STATE.log(t("❌ Импорт настроек: {e}", e=e))
                return self._send(200, {"error": t("Не удалось загрузить настройки: {e}", e=e)})
            STATE.log(t("✅ Настройки загружены из «{name}»", name=d.get('name') or t("файла")))
            for line in done:
                STATE.log("  " + line, level="warn" if line.startswith("⚠") else "info")
            return self._send(200, {"done": done})
        if self.path == "/api/journal":
            # Messages the page writes itself (device unplugged, auto mode, …)
            STATE.log(str(d.get("text", ""))[:500], str(d.get("serial") or ""), d.get("level", ""))
            return self._send(200, {"ok": True})
        if self.path == "/api/logs/open":
            _open_folder(str(applog.logs_dir()))
            return self._send(200, {"ok": True})
        if self.path == "/api/logs/export":
            return self._send(200, _export_logs(bool(d.get("history", True)), bool(d.get("redact"))))
        if self.path == "/api/driver/fix":
            action = d.get("action", "")
            with STATE.lock:
                if STATE.busy:
                    return self._send(409, {"error": t("Уже выполняется другая операция")})
                STATE.busy = True  # no activation while the driver is being replaced
            try:
                STATE.log(t("Драйвер Apple: {action}…", action=t(DRIVER_ACTIONS.get(action, action))))
                res = driver.fix(action)
            finally:
                STATE.busy = False
            if res.get("ok"):
                STATE.log(t("✅ Драйвер Apple: {action} — готово", action=t(DRIVER_ACTIONS.get(action, action))), level="ok")
            elif res.get("error"):
                STATE.log(t("❌ Драйвер Apple: {e}", e=res["error"]))
            for line in res.get("log", []):
                STATE.log("  " + line, level="debug")
            if action in ("restart", "reinstall"):
                STATE.labels = {}  # re-read device names once the driver is back
            return self._send(200, res)
        if self.path == "/api/driver/elevate":
            if driver.is_admin():
                return self._send(200, {"ok": True, "already": True})
            # Free the single-instance lock BEFORE the elevated copy starts, so it can bind the
            # handshake port and show its own window instead of deferring to this (dying) one.
            try:
                single.release()
            except Exception:
                pass
            res = driver.relaunch_as_admin()
            if res.get("ok"):
                STATE.log(t("Перезапуск iActivator с правами администратора…"))

                def _quit_for_elevation() -> None:
                    import os
                    time.sleep(0.3)  # let the HTTP reply reach the window first
                    os._exit(0)      # the elevated copy is already starting and will take over

                threading.Thread(target=_quit_for_elevation, daemon=True).start()
            return self._send(200, res)
        if self.path == "/api/report/github":
            open_url(_github_issue_url(str(d.get("note") or "")))
            return self._send(200, {"ok": True})
        if self.path == "/api/star/open":
            settings.mark_star(starred=True)
            open_url(REPO)
            return self._send(200, {"ok": True})
        if self.path == "/api/star/dismiss":
            settings.mark_star(starred=False)
            return self._send(200, {"ok": True})
        if self.path == "/api/projects/seen":
            settings.mark_projects()
            return self._send(200, {"ok": True})
        if self.path == "/api/report/save":
            text = _report_text(str(d.get("note") or ""))
            path = _save_path(t("iActivator-отчёт-{date}.txt", date=time.strftime("%Y-%m-%d_%H%M")))
            if path is None:
                return self._send(200, {"cancelled": True})
            try:
                path.write_text(text, encoding="utf-8")
            except OSError as e:
                return self._send(200, {"error": t("Не удалось сохранить файл: {e}", e=e)})
            if WINDOW is None:
                _open_folder(str(path.parent))
            return self._send(200, {"path": str(path)})
        if self.path == "/api/open-url":
            url = d.get("url", "")
            if url in OPEN_URL_ALLOWED:
                if not open_url(url):
                    return self._send(200, {"error": t("Не удалось открыть браузер. Ссылка: {url}", url=url), "url": url})
            return self._send(200, {"ok": True})
        if self.path == "/api/update/open":
            update.open_page()
            return self._send(200, {"ok": True})
        if self.path == "/api/update/install":
            return self._send(200, update.start_install())

        if self.path == "/api/open-data":
            _open_folder(str(core.app_data_dir()))
            return self._send(200, {"ok": True})

        if self.path == "/api/history/open":
            history.flush_csv()
            _open_folder(str(history.csv_path() if history.csv_path().exists() else core.app_data_dir()))
            return self._send(200, {"ok": True})
        if self.path == "/api/reports/open":
            _open_folder(str(report.reports_dir()))
            return self._send(200, {"ok": True})
        if self.path == "/api/history/txt":
            # One phone: write its file and open it. All phones: write every file, open the folder.
            ids = None if d.get("all") else [d.get("serial", "")]
            paths = devicetext.save(ids)
            if not paths:
                return self._send(200, {"error": t("Этого устройства нет в истории.")})
            _open_folder(str(paths[0] if ids else devicetext.texts_dir()))
            applog.add(t("TXT-файлы сохранены: {n}", n=len(paths)))
            return self._send(200, {"ok": True, "saved": len(paths)})
        if self.path == "/api/files/clear":
            r = devicetext.clear_all()
            applog.add(t("История очищена: устройств {d}, файлов {n}, освобождено {size}",
                         d=r["devices"], n=r["removed"], size=_size(r["bytes"])))
            return self._send(200, {**r, "size": _size(r["bytes"])})
        if self.path == "/api/labels":
            from . import labels
            opts = labels.options(settings.load()["ui"])
            ids = [str(i) for i in (d.get("ids") or [])][:2000]
            if len(ids) == 1 and labels.custom_lines(d.get("lines")):
                opts["custom"] = labels.custom_lines(d.get("lines"))  # edited before printing
            try:
                path = labels.make(ids, opts)
            except Exception as e:
                applog.exception(e)
                return self._send(200, {"error": t("Не удалось сделать наклейку: {e}", e=core.short_error(e))})
            if path is None:
                return self._send(200, {"error": t("Этого устройства нет в истории.")})
            if len(ids) == 1:
                history.add_event(ids[0], "Наклейка", "info", path.name)
            STATE.log(t("🏷 Наклейки сохранены: {n} · {name}", n=len(ids), name=path.name))
            return self._send(200, {"ok": True, "path": str(path)})
        if self.path in ("/api/labels/edit", "/api/labels/preview"):
            # The sticker dialog: /edit gives the template's lines for one phone (to edit),
            # /preview lays out the sticker with the edited lines. Nothing is saved.
            from . import labels
            opts = labels.options(settings.load()["ui"])
            device = history.export().get(str(d.get("id") or ""))
            if device is None:
                return self._send(200, {"error": t("Этого устройства нет в истории.")})
            if self.path == "/api/labels/edit":
                return self._send(200, {"lines": [{"text": x, "bold": b} for x, b in labels.lines_for(device, opts)]})
            custom = labels.custom_lines(d.get("lines"))
            try:
                return self._send(200, labels.preview({**opts, "custom": custom} if custom else opts, device,
                                                      example_note=False))
            except Exception as e:
                applog.exception(e)
                return self._send(200, {"error": t("Не удалось сделать наклейку: {e}", e=core.short_error(e))})
        if self.path == "/api/document":
            kind = d.get("kind", "")
            device = history.export().get(str(d.get("id") or ""))
            if device is None:
                return self._send(200, {"error": t("Этого устройства нет в истории.")})
            try:
                path = documents.make(kind, device, settings.load()["ui"].get("shop", {}), d.get("fields") or {})
            except Exception as e:
                applog.exception(e)
                return self._send(200, {"error": t("Не удалось создать документ: {e}", e=core.short_error(e))})
            history.add_event(str(d.get("id")), "Документ", "info", path.name)
            STATE.log(t("📄 Документ сохранён: {name}", name=path.name))
            return self._send(200, {"ok": True})
        if self.path == "/api/history/note":
            if not history.set_note(d.get("serial", ""), str(d.get("note") or "")):
                return self._send(200, {"error": t("Этого устройства нет в истории.")})
            return self._send(200, {"ok": True})
        if self.path == "/api/history/delete":
            history.delete(d.get("serial", ""))
            return self._send(200, {"ok": True})

        if self.path == "/api/settings/last":
            settings.save_last(d)
            return self._send(200, {"ok": True})
        if self.path == "/api/preset/save":
            name = settings.save_preset(d.get("name", ""), d.get("values") or {})
            if not name:
                return self._send(200, {"error": t("Введите название профиля.")})
            STATE.log(t("Профиль сохранён: {name}", name=name))
            return self._send(200, {"ok": True, "presets": settings.load()["presets"]})
        if self.path == "/api/preset/delete":
            settings.delete_preset(d.get("name", ""))
            return self._send(200, {"ok": True, "presets": settings.load()["presets"]})

        # Owner Apple ID sign-in for Activation Lock. The values (Apple ID, password, a 2FA code)
        # are forwarded straight to Apple and never logged or stored.
        if self.path == "/api/activation/applelogin/submit":
            login = STATE.applelogin
            if login is None:
                return self._send(200, {"error": t("Вход прерван. Начните заново.")})
            try:
                res = STATE.run(login.submit(d.get("values") or {}), timeout=120)
            except Exception as e:
                return self._send(200, {"error": core.short_error(e)})
            return self._send(200, self._after_applelogin(res))
        if self.path == "/api/activation/applelogin/cancel":
            login, STATE.applelogin = STATE.applelogin, None
            if login is not None:
                try:
                    STATE.run(login.close(), timeout=20)
                except Exception:
                    pass
            return self._send(200, {"ok": True})

        serial = d.get("serial")
        if not serial:
            return self._send(400, {"error": t("Не выбрано устройство")})

        if self.path == "/api/activation/applelogin/start":
            if STATE.busy:
                return self._send(200, {"error": t("Дождитесь окончания текущей операции.")})
            old, STATE.applelogin = STATE.applelogin, None
            if old is not None:
                try:
                    STATE.run(old.close(), timeout=20)
                except Exception:
                    pass
            login = core.AppleIDActivation(serial, lambda m: STATE.log(m, serial))
            STATE.log(t("Вход владельца Apple ID для снятия блокировки активации…"), serial)
            try:
                res = STATE.run(login.start(), timeout=120)
            except Exception as e:
                try:
                    STATE.run(login.close(), timeout=10)
                except Exception:
                    pass
                return self._fail(e, serial, "Вход Apple ID")
            STATE.applelogin = login
            return self._send(200, self._after_applelogin(res, serial))

        if self.path == "/api/locks":
            try:
                res = STATE.run(core.get_lock_checks(serial, check_activation=not STATE.busy))
                if d.get("record"):
                    _record_checks(serial, "Локатор и MDM", res)
                return self._send(200, res)
            except Exception as e:
                return self._fail(e, serial, "Локатор и MDM")

        if self.path == "/api/check":
            STATE.log("Диагностика: проверяю…", serial)
            try:
                parts: dict = {}
                res = STATE.run(core.run_health_check(serial, check_activation=not STATE.busy, parts_out=parts), timeout=180)
                res += _parts_checks(serial, parts)
                _record_checks(serial, "Диагностика", res)
                return self._send(200, res)
            except Exception as e:
                return self._fail(e, serial, "Диагностика")

        if self.path == "/api/report":
            try:
                info = STATE.run(core.get_device_details(serial))
                history.update_device(info)
                parts = {}
                results = STATE.run(core.run_health_check(serial, check_activation=not STATE.busy, parts_out=parts), timeout=180)
                results += _parts_checks(serial, parts)
                _record_checks(serial, "Диагностика", results)
                info["note"] = history.note(serial)
                path = report.build_pdf(info, results, STATE.steps, lang=i18n.get_lang())
                history.add_event(serial, "PDF-отчёт", "info", path.name)
                STATE.log(t("📄 Отчёт сохранён: {path}", path=path), serial, "ok")
                report.open_file(path)
                return self._send(200, {"path": str(path)})
            except Exception as e:
                return self._fail(e, serial, "PDF-отчёт")

        if self.path == "/api/passport":
            try:
                info = STATE.run(core.get_device_details(serial))
                history.update_device(info)
                parts = {}
                results = STATE.run(core.run_health_check(serial, check_activation=not STATE.busy, parts_out=parts), timeout=180)
                results += _parts_checks(serial, parts)
                _record_checks(serial, "Диагностика", results)
                info["note"] = history.note(serial)
                path = report.build_passport(info, results, lang=i18n.get_lang())
                history.add_event(serial, "Паспорт устройства", "info", path.name)
                STATE.log(t("📄 Паспорт устройства сохранён: {path}", path=path), serial, "ok")
                report.open_file(path)
                return self._send(200, {"path": str(path)})
            except Exception as e:
                return self._fail(e, serial, "Паспорт устройства")

        if self.path in ("/api/run", "/api/wifi"):
            # Remember the form (and the network, if asked) before the job starts.
            try:
                settings.save_last(d)
                if d.get("ssid", "").strip():
                    settings.save_network(d["ssid"], d.get("password", ""), d.get("security", "Any"),
                                          bool(d.get("hidden")), bool(d.get("nomac", True)))
            except Exception as e:
                STATE.log(t("⚠ Не удалось сохранить сеть: {e}", e=e), serial)

        if self.path == "/api/languages":
            try:
                langs, _ = STATE.run(core.get_supported_languages(serial))
                return self._send(200, langs)
            except Exception as e:
                return self._fail(e, serial, "Языки устройства")

        if self.path == "/api/info":
            try:
                info = STATE.run(core.get_device_details(serial))
                history.update_device(info)
                if d.get("record"):
                    b = info.get("battery") or {}
                    detail = (f"{t(ACTIVATION.get(info.get('activation'), info.get('activation')) or '')}, iOS {info.get('ios')} ({info.get('build')})"
                              + (t(", батарея {h}%", h=min(b["health"], 100)) if b.get("health") is not None else ""))
                    history.add_event(serial, "Подключение", "info", detail)
                    STATE.log(t("Подключён {model}", model=t(info.get("model_name") or "iPhone"))
                              + (f", {info['capacity']}" if info.get("capacity") else "") + f": {detail}", serial)
                    STATE.log(f"IMEI {info.get('imei') or '—'}" + (f", IMEI 2 {info['imei2']}" if info.get("imei2") else ""),
                              serial, "debug")
                return self._send(200, info)
            except Exception as e:
                return self._fail(e, serial, "Чтение данных")

        if self.path == "/api/run":
            opts = _options(d)
            detail = f"{opts.language}, {opts.region}" + (f", Wi-Fi «{opts.wifi.ssid}»" if opts.wifi else "")
            action = "Активация" if opts.activate else "Настройка"
            names = ([core.STEP_ACTIVATE] if opts.activate else []) + [core.STEP_LANG]
            names += [core.STEP_SKIP] if opts.skip_setup else []
            names += [core.STEP_WIFI] if opts.wifi else []

            async def job():
                STATE.set_steps(names)  # only once it really starts, not while another phone runs
                if d.get("queue") and not await _auto_ready(serial):
                    STATE.set_steps([])
                    return
                await _with_activator(serial, lambda a: a.run(opts), action, detail)
            if d.get("queue"):  # auto mode: several phones are handled one after another
                place = STATE.run_or_queue(job, serial)
                if place > 0:
                    STATE.log(t("Авто-режим: {label} — в очереди ({n})", label=STATE.short_label(serial), n=place), serial)
                return self._send(200, {"ok": True, "queued": max(place, 0)})
        elif self.path == "/api/wifi":
            wifi = _wifi(d)
            if wifi is None:
                return self._send(400, {"error": t("Введите имя сети")})

            async def job():
                STATE.set_steps([])
                await _with_activator(serial, lambda a: a.install_wifi_only(wifi), "Wi-Fi", f"«{wifi.ssid}»")
        elif self.path == "/api/erase":

            async def job():
                STATE.set_steps([])
                await _with_activator(serial, lambda a: a.erase(), "Стирание")
        else:
            return self._send(404, {"error": "not found"})
        if not STATE.run_job(job, serial):
            return self._send(409, {"error": t("Уже выполняется другая операция")})
        self._send(200, {"ok": True})


DRIVER_ACTIONS = {"install": "установка Apple Devices", "restart": "перезапуск службы",
                  "reinstall": "переустановка драйвера iPhone"}


def _driver_status() -> dict:
    """Check the Apple driver (Windows). The service's own device count tells a working
    driver from an iPhone Windows sees only as a camera."""
    mux_devices = None
    if driver.supported():
        try:
            mux_devices = len(STATE.run(core.connected_serials(), timeout=10))
        except Exception:
            mux_devices = None
    facts = driver.collect(mux_devices)
    verdict = driver.diagnose(facts)
    STATE.log(t("Драйвер Apple: {message}", message=verdict["message"]),
              level={"ok": "debug", "warn": "warn", "bad": "warn"}[verdict["level"]])
    return {"supported": driver.supported(), "conflicts": driver.running_conflicts(), **verdict, "facts": facts}


THEME_NAMES = {"auto": "как в системе", "light": "светлая", "dark": "тёмная",
               "night": "синяя ночь", "mint": "мятная", "graphite": "графит"}
WINDOW = None  # pywebview window, for native file dialogs
_PRE_PIN = None  # window size before it was pinned, to restore on unpin
PIN_W, PIN_H = 400, 640  # compact size for the pinned activator


def _animate_resize(w0: int, h0: int, w1: int, h1: int, steps: int = 14) -> None:
    """Ease the native window from one size to another over a few frames, so pinning
    glides into the compact size instead of snapping. pywebview's resize is
    cross-platform, so this works the same on Windows and macOS."""
    if (w0, h0) == (w1, h1):
        return
    for i in range(1, steps + 1):
        e = 1 - (1 - i / steps) ** 3  # ease-out cubic
        try:
            WINDOW.resize(int(w0 + (w1 - w0) * e), int(h0 + (h1 - h0) * e))
        except Exception:
            return
        time.sleep(0.016)


def _set_pinned(on: bool) -> bool:
    """Pinned activator: keep the window above others and glide it to a compact size.
    The narrow layout kicks in on its own at this width. No-op in the browser fallback."""
    global _PRE_PIN
    if WINDOW is None:
        return False
    try:
        w = int(getattr(WINDOW, "width", 0) or 0)
        h = int(getattr(WINDOW, "height", 0) or 0)
        WINDOW.on_top = bool(on)
        if on:
            if w and h and (w, h) != (PIN_W, PIN_H):
                _PRE_PIN = (w, h)
            target = (PIN_W, PIN_H)
        else:
            target = _PRE_PIN or (DEFAULT_W, DEFAULT_H)  # restore prior size, or the design size
            _PRE_PIN = None
        if w and h:  # animate the shrink/grow on a background thread so the HTTP call returns at once
            threading.Thread(target=_animate_resize, args=(w, h, target[0], target[1]), daemon=True).start()
        else:
            WINDOW.resize(*target)
        return True
    except Exception as e:
        STATE.log(t("Не удалось изменить окно: {e}", e=e), level="warn")
        return False


def _save_path(name: str):
    """Ask where to save a file; without the native window, use Downloads."""
    if WINDOW is None:
        folder = Path.home() / "Downloads"
        return (folder if folder.is_dir() else core.app_data_dir()) / name
    import webview
    kind = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
    res = WINDOW.create_file_dialog(kind, save_filename=name)
    if not res:
        return None
    return Path(res if isinstance(res, str) else res[0])


def _export(secrets: bool, with_history: bool) -> dict:
    path = _save_path(t("iActivator-настройки-{date}.json", date=time.strftime("%Y-%m-%d")))
    if path is None:
        return {"cancelled": True}
    data = settings.export_data(secrets, with_history)
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        STATE.log(t("❌ Не удалось сохранить настройки: {e}", e=e))
        return {"error": t("Не удалось сохранить файл: {e}", e=e)}
    STATE.log(t("✅ Настройки сохранены в файл: {path}", path=path))
    STATE.log(t("  Сети Wi-Fi: {n}", n=len(data["networks"])) + t(", с паролями" if secrets else ", без паролей")
              + (t(", ключ контролируемого режима") if "supervision_keybag" in data else "")
              + (t(", история: устройств {n}", n=len(data['history'])) if "history" in data else ""))
    if WINDOW is None:
        _open_folder(str(path.parent))
    return {"path": str(path)}


def _device_identifiers() -> set:
    """Every serial number / IMEI / UDID the program knows, to blank out when sharing."""
    ids: set = set()
    try:
        for key, d in history.export().items():
            ids.add(str(key))
            for k in ("id", "serial", "imei", "imei2"):
                if d.get(k):
                    ids.add(str(d[k]))
    except Exception:
        pass
    return {i for i in ids if i and i != "-" and len(i) >= 5}


def _redact_ids(text: str, idents: set) -> str:
    """Replace known identifiers, then IMEI-like digit runs and UDIDs, with ***."""
    for ident in sorted(idents, key=len, reverse=True):
        text = text.replace(ident, "***")
    text = re.sub(r"\b\d{14,15}\b", "***", text)                       # IMEI
    text = re.sub(r"\b89\d{16,20}F?\b", "***", text)                   # ICCID (SIM card number)
    text = re.sub(r"\b[0-9a-fA-F]{40}\b", "***", text)                 # old-style UDID
    text = re.sub(r"\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{16}\b", "***", text)  # new-style UDID
    return text


def _export_logs(with_history: bool, redact: bool = False) -> dict:
    """Bundle the daily logs (and optionally the device history) into one text file
    that can be sent for support/diagnosis. With redact=True the serial numbers and
    IMEIs are blanked out and the history is left out, so the file can be shared
    without revealing which devices were processed."""
    if redact:
        with_history = False
    suffix = t("-без-номеров") if redact else ""
    path = _save_path(t("iActivator-журнал{suffix}-{date}.txt", suffix=suffix, date=time.strftime("%Y-%m-%d_%H%M")))
    if path is None:
        return {"cancelled": True}
    a = _about()
    parts = [
        t("=== iActivator — журнал для диагностики ==="),
        t("Создан: {when}", when=time.strftime("%Y-%m-%d %H:%M:%S")),
        t("Версия: {v}   Система: {sys}   Python: {py}   pymobiledevice3: {pmd}",
          v=a["version"], sys=a["system"], py=a["python"], pmd=a["pymobiledevice3"]),
    ]
    if redact:
        parts.append(t("Серийные номера, IMEI и UDID скрыты (***); история устройств не включена."))
    parts.append("")
    logs = sorted(applog.logs_dir().glob("*.log"))
    if logs:
        parts.append(t("=== ЗАПИСИ ЖУРНАЛА (файлов: {n}) ===", n=len(logs)))
        for p in logs:
            try:
                parts.append(f"\n----- {p.name} -----\n" + p.read_text(encoding="utf-8").rstrip())
            except OSError as e:
                parts.append(f"\n----- {p.name} ----- " + t("(не удалось прочитать: {e})", e=e))
    else:
        parts.append(t("=== ЗАПИСЕЙ ЖУРНАЛА ПОКА НЕТ ==="))
    if with_history:
        parts.append("\n\n" + t("=== ИСТОРИЯ УСТРОЙСТВ (JSON) ==="))
        parts.append(json.dumps(history.export(), ensure_ascii=False, indent=1))
    text = "\n".join(parts) + "\n"
    if redact:
        text = _redact_ids(text, _device_identifiers())
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as e:
        STATE.log(t("❌ Не удалось сохранить журнал: {e}", e=e))
        return {"error": t("Не удалось сохранить файл: {e}", e=e)}
    STATE.log(t("✅ Журнал сохранён в файл: {path}", path=path))
    if WINDOW is None:
        _open_folder(str(path.parent))
    return {"path": str(path)}


def _report_text(user_note: str = "") -> str:
    """A bug report with the version, the system and the recent journal, with serial numbers,
    IMEIs, ICCIDs and UDIDs hidden. Safe to share."""
    a = _about()
    lines = [t("=== iActivator — сообщение об ошибке ==="),
             t("Версия: {v}   Система: {sys}   Python: {py}   pymobiledevice3: {pmd}",
               v=a["version"], sys=a["system"], py=a["python"], pmd=a["pymobiledevice3"]),
             t("Номера устройств скрыты (***)."), ""]
    if user_note.strip():
        lines += [t("Что случилось:"), user_note.strip()[:4000], ""]
    else:
        err = _last_error_line()
        if err:
            lines += [t("Последняя ошибка:"), err, ""]
    entries, _ = applog.since(0)
    tail = entries[-300:]
    lines.append(t("=== Журнал (последние {n} записей) ===", n=len(tail)))
    for e in tail:
        who = f" [{e.get('serial')}]" if e.get("serial") else ""
        lines.append(f"{e.get('time','')}{who} {e.get('text','')}")
    text = "\n".join(lines) + "\n"
    return _redact_ids(text, _device_identifiers())


def _last_error_line() -> str:
    """The most recent error/warning the user hit, redacted. Used to pre-fill a bug report so it
    carries the actual problem instead of an empty template (many reports arrive with no detail)."""
    try:
        entries, _ = applog.since(0)
    except Exception:
        return ""
    for e in reversed(entries):
        if e.get("level") in ("error", "warn") and (e.get("text") or "").strip():
            return _redact_ids(e["text"].strip(), _device_identifiers())[:300]
    return ""


def _github_issue_url(user_note: str) -> str:
    import urllib.parse
    a = _about()
    note = user_note.strip()
    err = _last_error_line()
    headline = note.splitlines()[0][:60] if note else (err[:60] if err else t("сообщение об ошибке"))
    title = f"iActivator {a['version']}: " + headline
    lines = [t("Опишите, что не работает, и приложите отчёт (кнопка «Скопировать отчёт» вставит его сюда).")]
    if not note and err:  # pre-fill the real error so the issue isn't an empty template
        lines.append("\n" + t("Последняя ошибка:") + f"\n```\n{err}\n```")
    lines.append(f"\n```\n{t('Версия')}: {a['version']} · {a['system']} · pymobiledevice3 {a['pymobiledevice3']}\n```")
    q = urllib.parse.urlencode({"title": title, "body": "\n".join(lines) + "\n"})
    return f"{REPO}/issues/new?{q}"


def _free_port(preferred: int = 8765) -> int:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # same as the server, so a restart keeps the port
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


DEFAULT_W, DEFAULT_H = 1120, 780
MIN_W, MIN_H = 360, 480  # low enough that the pinned compact activator can actually shrink


def _window_geometry(webview):
    """Size and place the window so it always fits the screen, reusing the last size
    the user left when it still fits. Without this the fixed 1120x780 window opens
    bigger than the screen on Windows laptops scaled to 125-150%, pushing the bottom
    bar and corners off-screen."""
    try:
        scr = webview.screens[0]
        sw, sh = int(scr.width), int(scr.height)
    except Exception:
        sw, sh = DEFAULT_W, DEFAULT_H  # screen size unknown: fall back to the design size
    fit_w, fit_h = min(DEFAULT_W, int(sw * 0.92)), min(DEFAULT_H, int(sh * 0.90))
    saved = settings.get_window()
    w = saved["w"] if isinstance(saved.get("w"), int) else fit_w
    h = saved["h"] if isinstance(saved.get("h"), int) else fit_h
    w = max(MIN_W, min(w, sw))  # never wider/taller than the actual screen
    h = max(MIN_H, min(h, sh))
    if isinstance(saved.get("x"), int) and isinstance(saved.get("y"), int) \
            and 0 <= saved["x"] <= sw - w and 0 <= saved["y"] <= sh - h:
        x, y = saved["x"], saved["y"]
    else:  # center it, biased slightly up so it clears the taskbar/dock
        x, y = max(0, (sw - w) // 2), max(0, (sh - h) // 2 - 10)
    min_size = (min(MIN_W, w), min(MIN_H, h))  # min_size must not exceed the window itself
    return w, h, x, y, min_size


def _auto_cleanup() -> None:
    try:
        days = settings.load()["ui"].get("cleanup_days", 0)
        r = devicetext.cleanup(days)
        if r["devices"] or r["removed"]:
            STATE.log(t("Автоочистка (старше {days} дн.): устройств {d}, файлов {n}, освобождено {size}",
                        days=days, d=r["devices"], n=r["removed"], size=_size(r["bytes"])))
    except Exception as e:
        applog.exception(e)


def _start_auto_cleanup() -> None:
    """At start and then every 6 hours (the app may stay open for days)."""
    def loop():
        while True:
            _auto_cleanup()
            time.sleep(6 * 3600)
    threading.Thread(target=loop, daemon=True).start()


def main():
    # Tune Edge WebView2 (Chromium) on Windows. Must be set before the WebView2 environment
    # starts. Harmless on macOS (WebKit ignores it).
    #   Default: software rendering (--disable-gpu) — smaller memory, and the safe path on old
    #   or buggy Intel graphics drivers where hardware compositing glitches.
    #   "gpu_accel" (Settings → Appearance): let the GPU do the drawing instead, forcing it on
    #   even for chips Chromium blocklists. On a weak CPU (e.g. a 2nd-gen Core i5) this can off-
    #   load the UI and remove stutter; if it shows artefacts the user turns it back off.
    if sys.platform == "win32":
        import os
        mem = "--disable-dev-shm-usage --js-flags=--max-old-space-size=128"
        if settings.load()["ui"].get("gpu_accel"):
            args = f"--ignore-gpu-blocklist --enable-gpu-rasterization {mem}"
        else:
            args = f"--disable-gpu {mem}"
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", args)

    # Only one instance may run: a second launch (shortcut, autostart, updater,
    # or a double click while hidden in the tray) must raise the existing window
    # instead of adding another process and another tray icon.
    def _raise_existing():
        w = WINDOW
        if w is not None:
            try:
                w.show()
                w.restore()
            except Exception:
                pass
    if not single.acquire(_raise_existing):
        return  # another iActivator is already running; it was brought to the front

    # Load the heavy device library in the background so it overlaps starting the window
    # and the WebView2 runtime, instead of delaying the window's appearance.
    threading.Thread(target=core._ensure_backend, daemon=True).start()

    port = _free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    try:
        import webview  # native window: WebKit on macOS, Edge WebView2 on Windows
    except ImportError:
        webview = None

    try:
        if autostart.repair():
            STATE.log("Автозапуск: путь к программе обновлён", level="debug")
    except Exception:
        pass  # never block the start over the start-up entry
    i18n.set_lang(settings.load()["ui"].get("lang", "ru"))
    _start_auto_cleanup()
    threading.Thread(target=applog.cleanup, daemon=True).start()  # off the startup path
    STATE.log(t("iActivator {v} запущен · {sys} · Python {py}", v=__version__,
                sys=f"{platform.system()} {platform.release()}", py=platform.python_version()),
              level="debug")
    if PROCESS_START is not None:  # how long loading the program's modules took (device library etc.)
        STATE.log(t("Старт: загрузка модулей заняла {sec} с", sec=f"{time.monotonic() - PROCESS_START:.1f}"), level="debug")

    # Serve the page on a background thread so the main thread can run the native GUI loop
    # (or, in the browser fallback, simply keep the process alive).
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def _run_in_browser(note: str = "") -> None:
        """Last resort: show the page in the default browser. Used when pywebview is absent and —
        important on old Windows — when the Edge WebView2 Runtime is missing or too old, so the
        app stays usable instead of crashing with a traceback."""
        if note:
            STATE.log(note, level="warn")
        print(f"iActivator открыт в браузере: {url}")
        print("Не закрывайте это окно, пока работаете с программой. Выход: Ctrl+C.")
        threading.Timer(0.5, lambda: open_url(url)).start()
        try:
            threading.Event().wait()  # block forever; the daemon server above keeps serving
        except KeyboardInterrupt:
            pass

    # Packaged Linux: the bundled QtWebEngine can't reliably create a GL context across the
    # range of Linux setups (Wayland/EGL, VMs, headless, old drivers) and aborts the whole
    # process in a way Python can't catch — so don't embed it. Serve the UI in the user's
    # default browser instead, which always works. (Running from source still opens the native
    # GTK/WebKit window via pywebview's auto-detection.)
    if webview is None or (sys.platform.startswith("linux") and getattr(sys, "frozen", False)):
        return _run_in_browser()

    global WINDOW
    try:
        w, h, x, y, min_size = _window_geometry(webview)
        _win_t = time.monotonic()
        # Transparent window so the frosted UI floats over the desktop. On macOS also turn on
        # vibrancy, which renders a native blurred-desktop material behind the page. On Windows
        # transparency works but there's no OS blur (and it can be finicky with WebView2). The
        # page makes its <body> see-through on these platforms (meta.transparent).
        win_kw = dict(width=w, height=h, x=x, y=y, min_size=min_size)
        if settings.load()["ui"].get("glass") is True:  # only when the user turned the glass look on
            if sys.platform == "darwin":
                win_kw.update(transparent=True, vibrancy=True)
            elif sys.platform == "win32":
                win_kw.update(transparent=True)
        WINDOW = webview.create_window(f"iActivator {__version__}", url, **win_kw)
        STATE.log(t("Старт: окно создано за {sec} с", sec=f"{time.monotonic() - _win_t:.1f}"), level="debug")
        # Remember where the user left the window; write once on close, not on every drag.
        geom: dict = {}
        WINDOW.events.resized += lambda width, height: geom.update(w=width, h=height)
        WINDOW.events.moved += lambda nx, ny: geom.update(x=nx, y=ny)

        def _on_closing():
            settings.save_window(geom)
            return tray.on_closing(WINDOW)  # on Windows: hide to tray instead of quitting

        WINDOW.events.closing += _on_closing

        if settings.load()["ui"].get("pinned"):  # restore the pinned activator the user left on
            WINDOW.events.shown += lambda: _set_pinned(True)

        if sys.platform == "win32":
            tray.start_windows_tray(WINDOW, on_activate=activate_connected)
            webview.start()
        elif sys.platform == "darwin":
            webview.start(menu=tray.mac_menu(WINDOW, on_activate=activate_connected))  # macOS menu bar
        else:
            # Linux, running from source: pywebview auto-detects the GTK/WebKit backend from the
            # system. (The packaged build never reaches here — it serves the UI in the browser,
            # see the frozen-Linux branch above — because QtWebEngine can't be bundled reliably.)
            webview.start()
    except Exception as e:
        # Creating or starting the native window failed. On Windows this is almost always a
        # missing or too-old Edge WebView2 Runtime (seen on older Windows 10 installs). Don't
        # crash — open the page in the default browser so the tech can keep working.
        applog.exception(e)
        WINDOW = None
        _run_in_browser(t("Не удалось открыть встроенное окно (нужен компонент Edge WebView2) — открываю в браузере."))
