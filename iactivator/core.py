"""Device operations: activation, language/region, skipping Setup Assistant, Wi-Fi.

All functions are async and built on pymobiledevice3, so they work the same on
Windows (needs Apple Devices / iTunes drivers) and macOS.
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
import plistlib
import sys
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .i18n import t
from .i18n import t as tr  # alias for functions that use a local named "t"

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

# Exceptions are light and appear in `except` clauses, so they load eagerly.
from pymobiledevice3.exceptions import (
    CloudConfigurationAlreadyPresentError,
    MobileActivationException,
    ProfileError,
)

# The heavy device modules (lockdown, the services, usbmux) are loaded on first use by
# _ensure_backend(), not at import time, so the window can open before they load. On
# Windows, loading them — and the antivirus scan of their files — is what made the program
# slow to start. Until the first device operation these names stay None.
usbmux = None
create_using_usbmux = None
create_keybag_file = None
LockdownClient = None              # only used in (string) type hints
DiagnosticsService = None
MobileActivationService = None
MobileConfigService = None
ACTIVATION_URL = None
ACTIVATION_DRM_HANDSHAKE_URL = None
ACTIVATION_HEADERS = None
_backend_lock = threading.Lock()


def _ensure_backend() -> None:
    """Load the heavy pymobiledevice3 device modules on first use. Thread-safe and
    idempotent; fills only names that are still unset, so tests can substitute fakes and
    a reset between tests is re-filled on the next call."""
    global usbmux, create_using_usbmux, create_keybag_file, LockdownClient, DiagnosticsService
    global MobileActivationService, MobileConfigService, ACTIVATION_URL, ACTIVATION_DRM_HANDSHAKE_URL, ACTIVATION_HEADERS
    if all(v is not None for v in (usbmux, create_using_usbmux, create_keybag_file, LockdownClient,
                                   DiagnosticsService, MobileActivationService, MobileConfigService,
                                   ACTIVATION_URL, ACTIVATION_DRM_HANDSHAKE_URL, ACTIVATION_HEADERS)):
        return
    with _backend_lock:
        from pymobiledevice3 import usbmux as _usbmux
        from pymobiledevice3.ca import create_keybag_file as _ckf
        from pymobiledevice3.lockdown import LockdownClient as _LC, create_using_usbmux as _cuu
        from pymobiledevice3.services.diagnostics import DiagnosticsService as _DS
        from pymobiledevice3.services.mobile_activation import (
            ACTIVATION_DEFAULT_URL as _AURL, ACTIVATION_DRM_HANDSHAKE_DEFAULT_URL as _ADRM,
            DEFAULT_HEADERS as _AH, MobileActivationService as _MAS)
        from pymobiledevice3.services.mobile_config import MobileConfigService as _MCS
        if usbmux is None: usbmux = _usbmux
        if create_using_usbmux is None: create_using_usbmux = _cuu
        if create_keybag_file is None: create_keybag_file = _ckf
        if LockdownClient is None: LockdownClient = _LC
        if DiagnosticsService is None: DiagnosticsService = _DS
        if MobileActivationService is None: MobileActivationService = _MAS
        if MobileConfigService is None: MobileConfigService = _MCS
        if ACTIVATION_URL is None: ACTIVATION_URL = _AURL
        if ACTIVATION_DRM_HANDSHAKE_URL is None: ACTIVATION_DRM_HANDSHAKE_URL = _ADRM
        if ACTIVATION_HEADERS is None: ACTIVATION_HEADERS = _AH

from .models import capacity_label, device_art, model_name, region_name

Log = Callable[[str], None]

# Setup Assistant panes skipped when "skip setup" is on. Unknown keys are ignored
# by older iOS versions, so the list can be generous.
SKIP_SETUP_PANES = [
    "Location", "Restore", "SIMSetup", "Android", "AppleID", "IntendedUser", "TOS",
    "Siri", "ScreenTime", "Diagnostics", "SoftwareUpdate", "Passcode", "Biometric",
    "Payment", "Zoom", "DisplayTone", "MessagingActivationUsingPhoneNumber",
    "HomeButtonSensitivity", "CloudStorage", "ScreenSaver", "TapToSetup", "Keyboard",
    "PreferredLanguage", "SpokenLanguage", "WatchMigration", "OnBoarding", "Privacy",
    "iMessageAndFaceTime", "AppStore", "Safety", "Multitasking", "ActionButton",
    "TermsOfAddress", "AccessibilityAppearance", "Welcome", "Appearance",
    "RestoreCompleted", "UpdateCompleted", "WiFi", "Display", "Tone",
    "LanguageAndLocale", "TouchID", "TrueToneDisplay", "iCloudStorage",
    "iCloudDiagnostics", "Registration", "DeviceToDeviceMigration", "UnlockWithWatch",
    "Accessibility", "ExpressLanguage", "Language", "Region", "Avatar",
    "DeviceProtection", "Key", "LockdownMode", "Wallpaper", "PreferredLang",
    "Intelligence", "WebContentFiltering", "CameraButton", "AdditionalPrivacySettings",
    "EnableLockdownMode", "OSShowcase", "SafetyAndHandling", "Tips",
    "AgeBasedSafetySettings", "LiquidGlass",
]

# Wi-Fi security as shown in the UI -> EncryptionType in com.apple.wifi.managed.
# "Any" lets iOS negotiate WPA2/WPA3 itself, which avoids the most common
# "profile installed but Wi-Fi does not connect" failure (WPA3 or mixed-mode routers).
WIFI_SECURITY = {
    "Авто (WPA2/WPA3)": "Any",
    "WPA/WPA2": "WPA",
    "WPA2": "WPA2",
    "WPA3": "WPA3",
    "WEP": "WEP",
    "Без пароля": "None",
}


def app_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".config"
    d = base / "iActivator"
    d.mkdir(parents=True, exist_ok=True)
    return d


def keybag_path(organization: str) -> Path:
    """Supervision identity (certificate + key). It is kept so the same computer can
    keep managing devices it supervised; losing it means the device must be erased
    before it can be supervised again."""
    path = app_data_dir() / "supervision_keybag.pem"
    if not path.exists():
        create_keybag_file(path, organization)
    return path


@dataclass
class WifiOptions:
    ssid: str
    password: str = ""
    security: str = "Any"
    hidden: bool = False
    disable_mac_randomization: bool = True
    auto_join: bool = True


@dataclass
class SetupOptions:
    language: str = "uk"
    region: str = "UA"
    timezone: str = "Europe/Kyiv"
    use_24h: bool = True
    activate: bool = True
    skip_setup: bool = True
    # Supervision lets Wi-Fi install without taps, but iOS then shows "This iPhone is
    # supervised and managed by <organization>" at the top of Settings until erased.
    supervise: bool = False
    organization: str = "iActivator"
    wifi: Optional[WifiOptions] = None
    skip_panes: list = field(default_factory=lambda: list(SKIP_SETUP_PANES))


@dataclass
class DeviceInfo:
    serial: str
    name: str
    product_type: str
    ios: str
    activation_state: str

    def label(self) -> str:
        state = t(ACTIVATION_RU.get(self.activation_state, self.activation_state))
        return f"{t(model_name(self.product_type))} · iOS {self.ios} · {state} · {self.serial}"


ACTIVATION_RU = {"Activated": "активирован", "Unactivated": "не активирован"}


class UserFacingError(Exception):
    """An error whose message is already written for the user."""


class ActivationLockError(UserFacingError):
    """Activation failed because the iPhone is tied to an Apple ID (Activation Lock).
    Not a crash: the legitimate way past it is the owner signing in, which the UI offers."""


def short_error(e: Optional[BaseException]) -> str:
    """Device errors carry a whole response dict; keep only the human-readable part."""
    text = str(e)
    if "LocalizedDescription" in text:
        import re
        m = re.search(r"'LocalizedDescription': '([^']*)'", text)
        if m:
            return m.group(1)
    return text[:300]


# Count dropped/gone-connection errors shown to the user. _drop_streak counts them in a row (a
# one-off drop gets the calm "reconnect the cable" hint; a chronic one, a bad cable/port/hub, gets
# a stronger tip) and resets on a successful connection. _drops_total is the running count this
# session, surfaced as a USB-connection check in the diagnostics.
_drop_streak = 0
_drops_total = 0


def _note_connection_ok() -> None:
    global _drop_streak
    _drop_streak = 0


def device_state_hint(e: BaseException) -> Optional[str]:
    """A calm, actionable message for the *expected* device states that otherwise
    surface as a cryptic response dict or a traceback — the iPhone still booting or
    in restore mode, or not trusted yet. Returns None for a real error, which is
    then reported as usual."""
    text = str(e).lower()
    if ("device enrollment program" in text or "mccloudconfigerrordomain" in text
            or "'errorcode': 33004" in text):
        return t("Этот iPhone зарегистрирован в Программе регистрации устройств Apple (DEP) — он "
                 "числится за организацией. iOS требует настраивать его через эту программу, поэтому "
                 "пропустить экраны настройки и применить конфигурацию нельзя. Это ограничение Apple, "
                 "iActivator его не обходит. Чтобы пользоваться устройством свободно, организация-"
                 "владелец должна снять его с регистрации в Apple Business/School Manager, после чего "
                 "iPhone можно стереть и настроить заново.")
    if "configuration profile" in text and "prohibit" in text:
        return t("Этим iPhone управляет организация — профиль конфигурации (MDM или контролируемый "
                 "режим) запрещает сопряжение с новыми компьютерами, поэтому активировать и читать "
                 "данные по USB нельзя. Снимите устройство с управления у его владельца или сотрите "
                 "его вместе с профилем, затем подключите снова.")
    if "com.apple.mobile.restored" in text or "incorrect mode returned" in text:
        return t("iPhone в режиме восстановления или ещё загружается. Дождитесь, пока он "
                 "полностью загрузится (экран «Привет» или рабочий стол), и подключите снова.")
    if "password protected" in text or "please unlock" in text:
        return t("iPhone заблокирован код-паролем. Разблокируйте экран (введите код-пароль "
                 "устройства) и повторите.")
    if _is_device_gone(text) or _is_connection_dropped(text):
        global _drop_streak, _drops_total
        _drop_streak += 1
        _drops_total += 1
        msg = t("iPhone отключился от компьютера. Переподключите кабель и подождите, пока "
                "устройство снова появится в списке.")
        if _drop_streak >= 3:
            msg += " " + t("Связь обрывается уже несколько раз подряд — обычно дело в USB. "
                           "Смените кабель (оригинальный или сертифицированный MFi) и порт: "
                           "лучше задний порт прямо на материнской плате, без USB-хаба, "
                           "удлинителя или переходника. И разблокируйте iPhone.")
        return msg
    if _is_trust_pending(text):
        return t("Нажмите «Доверять этому компьютеру» на экране iPhone (экран должен быть "
                 "разблокирован), затем повторите. Если нажали «Не доверять» — переподключите "
                 "кабель и подтвердите заново.")
    if ("is not paired" in text or "does not allow reading this value" in text
            or "does not recognize this computer" in text or "pair it again" in text
            or ("pairing" in text and ("denied" in text or "dialog" in text))):
        return t("iPhone не сопряжён с этим компьютером. Разблокируйте экран и при запросе "
                 "нажмите «Доверять этому компьютеру», затем подключите снова.")
    if "generatorexit" in text or "coroutine ignored" in text:
        return t("Активация прервалась на полпути (iPhone переподключился или устройство сменили). "
                 "Подождите пару секунд и нажмите «Запустить» ещё раз.")
    if _is_pair_save_rejection(text):
        return t("Служба Apple отклонила сохранение сопряжения с iPhone. Разблокируйте экран "
                 "и нажмите «Доверять этому компьютеру», затем переподключите кабель. "
                 "Если не поможет — перезапустите программу или компьютер.")
    if _is_transient_usbmux(text):
        return t("iPhone только что подключён и ещё не готов. Подождите пару секунд или "
                 "переподключите кабель.")
    if is_service_unavailable(e):
        return t("iPhone сейчас не отдаёт нужный сервис. Разблокируйте экран и нажмите «Доверять "
                 "этому компьютеру», затем переподключите кабель. Если iPhone ещё на экране «Привет» "
                 "(не активирован), часть данных становится доступна только после активации.")
    return None


def _is_transient_usbmux(text: str) -> bool:
    """usbmuxd refuses a brand-new connection for a moment right after the iPhone is plugged
    in ("rejected the Connect request … 'Number': 3"). It clears on its own within a second or
    two, so it is retried, and if it still fails it gets a calm hint instead of a traceback."""
    text = text.lower()
    return "usbmuxd rejected the connect request" in text or "connectionfailed" in text


def _is_device_gone(text: str) -> bool:
    """The iPhone was unplugged (or dropped off USB) between being listed and the operation,
    so usbmux no longer has it ("Device not found: usbmux has no device matching udid …").
    An expected state, not a crash — show a calm hint instead of a red error."""
    text = text.lower()
    return "has no device matching udid" in text or "no device matching" in text


def _is_connection_dropped(text: str) -> bool:
    """usbmux drops the live connection mid-operation ("usbmuxd closed the connection",
    "connection was terminated abruptly"). The phone is simply gone from USB for a moment —
    an expected state, not a crash, so it gets a calm hint instead of a red traceback."""
    text = text.lower()
    return ("usbmuxd closed the connection" in text or "connection was terminated" in text
            or "connection reset" in text or "connectionterminated" in text)


def _is_trust_pending(text: str) -> bool:
    """The Trust dialog on the iPhone has not been answered yet, or was refused. Expected and
    actionable (tap "Trust"), so it gets a calm hint rather than a scary error."""
    text = text.lower()
    return ("waiting for the user to answer the trust dialog" in text
            or "refused to trust" in text or "trust this computer" in text)


def _is_pair_save_rejection(text: str) -> bool:
    """usbmuxd (the Apple Mobile Device service) sometimes refuses to persist a fresh pair
    record ("usbmuxd rejected the SavePairRecord request"), usually a service race right after
    the phone is plugged in or before the Trust dialog is accepted. It is retried, and if it
    still fails it gets a calm hint instead of a traceback."""
    return "savepairrecord" in text.lower()


async def _close_quietly(lockdown) -> None:
    try:
        await lockdown.close()
    except Exception:
        pass


class _Connections:
    """One open connection per iPhone, shared by the read-only operations that follow each
    other when a phone is plugged in (device info, Find My / MDM, diagnostics, PDF report).
    Opening a connection means pairing checks and a TLS handshake; reusing it costs one
    request, which also refreshes the cached device values and proves the phone is still
    there. Unused connections are closed after IDLE_SECONDS or when the phone is unplugged."""
    IDLE_SECONDS = 20.0

    def __init__(self) -> None:
        self._idle: dict[str, tuple] = {}  # serial -> (lockdown, time it was returned)

    @staticmethod
    def _now() -> float:
        return asyncio.get_running_loop().time()

    async def take(self, serial: str):
        _ensure_backend()
        entry = self._idle.pop(serial, None)
        if entry is not None:
            lockdown, since = entry
            if self._now() - since < self.IDLE_SECONDS:
                try:
                    await lockdown.get_value()  # refreshes all_values (activation state etc.)
                    _note_connection_ok()
                    return lockdown
                except Exception:
                    pass  # unplugged, locked or replugged: open a new one below
            await _close_quietly(lockdown)
        # usbmuxd can reject or drop the connection for a moment — right after the iPhone is
        # plugged in, or while it is busy (many phones plugged/unplugged in a row during batch
        # work makes the Apple Mobile Device service churn and close connections mid-handshake).
        # These clear quickly, so retry a few times before giving up.
        last: Optional[BaseException] = None
        for attempt in range(4):
            try:
                lockdown = await create_using_usbmux(serial=serial, autopair=True, pair_timeout=60)
                _note_connection_ok()
                return lockdown
            except Exception as e:
                last = e
                if attempt < 3 and (_is_transient_usbmux(str(e)) or _is_pair_save_rejection(str(e))
                                    or _is_connection_dropped(str(e))):
                    await asyncio.sleep(0.4 * (attempt + 1))
                    continue
                raise
        raise last  # pragma: no cover - loop either returns or raises above

    async def give(self, serial: str, lockdown) -> None:
        old = self._idle.pop(serial, None)
        if old is not None and old[0] is not lockdown:
            await _close_quietly(old[0])
        self._idle[serial] = (lockdown, self._now())

    async def drop(self, serial: Optional[str] = None) -> None:
        """Close the idle connection to one phone (or all), e.g. before activation or erase."""
        for key in ([serial] if serial else list(self._idle)):
            entry = self._idle.pop(key, None)
            if entry is not None:
                await _close_quietly(entry[0])

    async def tidy(self, connected: list[str]) -> None:
        """Close connections to phones that were unplugged or have been idle too long."""
        now = self._now()
        for key, (_, since) in list(self._idle.items()):
            if key not in connected or now - since >= self.IDLE_SECONDS:
                await self.drop(key)


CONNECTIONS = _Connections()


@asynccontextmanager
async def device(serial: str):
    """A connection to the iPhone, reused across the read-only operations in a row."""
    lockdown = await CONNECTIONS.take(serial)
    try:
        yield lockdown
    except GeneratorExit:
        # The generator is being force-closed (its task is gone, the loop is shutting down,
        # or it is garbage-collected). Awaiting anything now raises "coroutine ignored
        # GeneratorExit", so let it propagate at once; the OS frees the socket on exit, and
        # a normal timeout cancels with CancelledError, which still closes cleanly below.
        raise
    except BaseException:
        await _close_quietly(lockdown)  # never hand a connection in an unknown state to the next caller
        raise
    else:
        await CONNECTIONS.give(serial, lockdown)


async def _list_usb_devices(attempts: int = 4, delay: float = 0.35) -> list:
    """USB devices from the Apple service, retried briefly on a transient error.

    The service (usbmuxd / Apple Mobile Device Service) sometimes refuses or drops the
    enumeration for a moment — a race right after the iPhone is plugged in, or while another
    tool (3uTools, iTunes) is polling the same device. A single failed call used to surface as
    "no device" even though the phone was right there and other programs could see it. Retrying
    a few times over ~1 s rides over those blips. An *empty* list is returned at once (no phone
    plugged in), so an idle poll stays fast; only an exception is retried."""
    _ensure_backend()
    last: Exception | None = None
    for i in range(attempts):
        try:
            return [d for d in await usbmux.list_devices() if d.connection_type == "USB"]
        except Exception as e:  # service busy / momentary disconnect: give it another moment
            last = e
            if i < attempts - 1:
                await asyncio.sleep(delay)
    assert last is not None
    raise last


async def connected_serials() -> list[str]:
    serials = [d.serial for d in await _list_usb_devices()]
    await CONNECTIONS.tidy(serials)  # polled every few seconds by the window
    return serials


async def list_devices() -> list[DeviceInfo]:
    result = []
    for dev in await _list_usb_devices():
        try:
            lockdown = await create_using_usbmux(serial=dev.serial, autopair=False)
            v = lockdown.all_values
            result.append(DeviceInfo(
                serial=dev.serial,
                name=v.get("DeviceName", "iPhone"),
                product_type=v.get("ProductType", "?"),
                ios=v.get("ProductVersion", "?"),
                activation_state=v.get("ActivationState", "?"),
            ))
            await lockdown.close()
        except Exception:  # device busy / not trusted yet
            result.append(DeviceInfo(dev.serial, "Устройство", "?", "?", "нет доступа — разблокируйте iPhone"))
    return result


async def get_supported_languages(serial: str) -> tuple[list[str], list[str]]:
    async with device(serial) as lockdown:
        langs = await lockdown.get_value("com.apple.international", "SupportedLanguages") or []
        locales = await lockdown.get_value("com.apple.international", "SupportedLocales") or []
        return list(langs), list(locales)


def _battery_info(raw: dict) -> dict:
    """Pick capacity numbers out of the IOPMPowerSource entry. Key names differ
    between iOS versions, so several spellings are tried."""
    data = raw.get("BatteryData") or {}

    def first(*keys, allow_zero=False):
        for k in keys:
            for src in (raw, data):
                val = src.get(k)
                if isinstance(val, (int, float)) and not isinstance(val, bool) and (val > 0 or (allow_zero and val == 0)):
                    return val
        return None

    design = first("DesignCapacity")
    full = first("AppleRawMaxCapacity", "NominalChargeCapacity", "MaxCapacity")
    if full is not None and full <= 100 and design and design > 100:
        full = None  # MaxCapacity is a percentage on some versions, not mAh
    level = first("CurrentCapacity", allow_zero=True)
    result = {
        "level": level if level is not None and level <= 100 else None,
        "charging": bool(raw.get("IsCharging")),
        "design_mah": design,
        "full_mah": full,
        "cycles": first("CycleCount", allow_zero=True),  # a new battery has 0 cycles
        "health": round(full * 100 / design) if full and design else None,
    }
    temp = first("Temperature")
    if temp:
        result["temperature"] = round(temp / 100, 1)
    return result


async def get_device_details(serial: str) -> dict:
    async with device(serial) as lockdown:
        v = lockdown.all_values
        info = {
            "conn_id": serial,  # usbmux identifier (UDID): the stable key used everywhere in the UI
            "name": v.get("DeviceName"),
            "model": v.get("ProductType"),
            "model_name": model_name(v.get("ProductType")),
            "art": device_art(v.get("ProductType")),     # stylized silhouette id, or None -> generic outline
            "capacity": None,
            "ios": v.get("ProductVersion"),
            "build": v.get("BuildVersion"),
            "baseband": v.get("BasebandVersion"),
            "serial": v.get("SerialNumber"),
            "imei": v.get("InternationalMobileEquipmentIdentity"),
            "imei2": v.get("InternationalMobileEquipmentIdentity2"),
            "activation": v.get("ActivationState"),
            "region_code": v.get("RegionInfo"),          # e.g. "LL/A" — the market the phone was made for
            "region_name": region_name(v.get("RegionInfo")),  # e.g. "USA", or None when the code is unknown
            "sim": sim_kind(v),                           # "single" | "dual" | None — from IMEI/IMEI2, not region
            "battery": None,
        }
        try:
            info["capacity"] = capacity_label(await lockdown.get_value("com.apple.disk_usage", "TotalDiskCapacity"))
        except Exception:
            pass
        try:
            async with DiagnosticsService(lockdown) as diag:
                raw = await diag.get_battery()
            if raw:
                info["battery"] = _battery_info(raw)
        except Exception:
            # Diagnostics may refuse on locked or unactivated devices; fall back to the
            # charge level. On a not-yet-trusted device even this read is prohibited —
            # return what we already have instead of failing the whole read.
            try:
                level = await lockdown.get_value("com.apple.mobile.battery", "BatteryCurrentCapacity")
                if level is not None:
                    info["battery"] = {"level": level}
            except Exception:
                pass
        return info


# Substring of a panic log -> what usually is at fault. Checked in order, first match wins.
PANIC_HINTS = [
    ("missing sensor", "Не найден датчик — чаще всего шлейф зарядки, микрофон или датчик на шлейфе кнопок"),
    ("thermalmonitord", "Датчик температуры не отвечает — шлейф зарядки/кнопок, батарея или плата"),
    ("smc panic", "Контроллер питания (SMC) — батарея, шлейф зарядки или плата"),
    ("aop panic", "Сопроцессор датчиков (AOP) — датчики, шлейфы или плата"),
    ("i2c", "Ошибка шины I2C — шлейф или компонент на плате"),
    ("baseband", "Модем — проблема со связью / платой модема"),
    ("nand", "Память (NAND) — неисправность накопителя"),
    ("ans2", "Контроллер памяти (ANS) — неисправность накопителя"),
    ("agx", "Графический процессор"),
    ("watchdog", "Устройство зависло и перезагрузилось (watchdog) — ПО или плата"),
]


def _check(name, status, detail, **kw):
    """detail is a Russian template; values go in as keywords so it can be translated."""
    return {"name": t(name), "status": status, "detail": t(detail, **kw)}


def _usb_connection_check() -> dict:
    """Reaching the diagnostics means the USB link works now, but flag it if the connection kept
    dropping this session — usually a cable/port/hub problem rather than the phone (issue #18)."""
    if _drops_total:
        return _check("USB-подключение", "warn",
                      "Связь прерывалась {n} раз за эту сессию. Если повторяется — смените "
                      "USB-кабель и порт (лучше задний порт на материнской плате, без хаба, "
                      "удлинителя или переходника).", n=_drops_total)
    return _check("USB-подключение", "ok", "Стабильно, обрывов связи не было")


async def _panic_checks(lockdown, days: int = 30) -> list[dict]:
    from datetime import datetime, timedelta
    from pymobiledevice3.services.crash_reports import CrashReportsManager

    since = datetime.now() - timedelta(days=days)
    async with CrashReportsManager(lockdown) as crm:
        files = [f for f in await crm.ls("/", depth=2) if "panic-full" in f.lower() or "panic-base" in f.lower()]
        recent = []
        seen = set()
        # One panic is often saved twice (panic-full and panic-base); prefer the full one
        for f in sorted(files, key=lambda f: "panic-base" in f.lower()):
            try:
                # panic-full-2024-05-01-123456.0002.ips
                stamp = f.rsplit("/", 1)[-1].split("panic-")[1].split("-", 1)[1][:17]
                when = datetime.strptime(stamp, "%Y-%m-%d-%H%M%S")
            except (IndexError, ValueError):
                continue
            if when >= since and when not in seen:
                seen.add(when)
                recent.append((when, f))
        recent.sort(reverse=True)
        if not recent:
            return [_check("Перезагрузки (panic)", "ok", "Сбоев за {days} дней нет", days=days)]

        reasons: dict[str, int] = {}
        for _, f in recent[:10]:
            try:
                text = (await crm.afc.get_file_contents(f)).decode("utf-8", "replace")
            except Exception:
                continue
            body = text.split("\n", 1)[-1]
            try:
                panic = json.loads(body).get("panicString", body)
            except ValueError:
                panic = body
            low = panic.lower()
            hint = next((h for key, h in PANIC_HINTS if key in low), None)
            if hint is None:
                hint = t("Прочее: ") + panic.strip().splitlines()[0][:120] if panic.strip() else "Неизвестная причина"
            reasons[hint] = reasons.get(hint, 0) + 1

    status = "bad" if len(recent) >= 3 else "warn"
    detail = t("{n} сбоев за {days} дней (последний {last}). ", n=len(recent), days=days,
               last=f"{recent[0][0]:%d.%m.%Y %H:%M}") + "; ".join(
        f"{t(h)} ×{n}" for h, n in sorted(reasons.items(), key=lambda x: -x[1]))
    # "panic" lets the page offer iOS Panic Reader for a part-by-part breakdown.
    return [dict(_check("Перезагрузки (panic)", status, detail), panic=True)]


# SIM states reported by the iPhone (CoreTelephony kCTSIMSupportSIMStatus…).
_SIM_CARRIER_LOCK = ("OperatorLocked", "NetworkLocked", "OperatorSubsetLocked",
                     "ServiceProviderLocked", "CorporateLocked")


def carrier_name(v: dict) -> Optional[str]:
    """Carrier from the carrier bundle the iPhone loaded for its SIM ("com.apple.Kyivstar_ua" -> "Kyivstar")."""
    import re
    for b in v.get("CarrierBundleInfoArray") or []:
        bid = b.get("CFBundleIdentifier") if isinstance(b, dict) else None
        if bid and bid.startswith("com.apple.") and bid.split(".")[-1] not in ("Unknown", "Default"):
            return re.sub(r"_[a-z]{2}$", "", bid.split(".")[-1]).replace("_", " ")
    return None


def sim_kind(v: dict) -> Optional[str]:
    """Which SIM lines the iPhone reports — from the device itself, not guessed by region.

    A phone reports a second IMEI (IMEI2) only when it has an eSIM line, so IMEI2 is a
    reliable, device-backed sign of eSIM. We only state what the values prove:
      - "dual"   — two cellular lines; the second is eSIM  → "SIM + eSIM"
      - "single" — one cellular line                       → "SIM"
      - None     — no cellular at all (Wi-Fi iPad / iPod)  → nothing shown
    We do not claim whether the first line is a physical tray or an eSIM, because that
    cannot be read over USB — the same model is sold both ways depending on the market."""
    imei = v.get("InternationalMobileEquipmentIdentity")
    if not imei and not v.get("TelephonyCapability"):
        return None
    return "dual" if v.get("InternationalMobileEquipmentIdentity2") else "single"


def sim_checks(v: dict) -> list[dict]:
    """SIM card and carrier lock, from the values the iPhone reports over USB.

    Whether a phone is locked to a carrier cannot be read over USB directly. What can be
    seen: with a SIM of a carrier it is not allowed to use, a locked iPhone reports the
    SIM as "operator locked". So the answer is certain only for that case."""
    if not v.get("TelephonyCapability"):
        return []
    status = str(v.get("SIMStatus") or "").replace("kCTSIMSupportSIMStatus", "")
    tray = str(v.get("SIMTrayStatus") or "").replace("kCTSIMSupportSIMTray", "")
    iccid = str(v.get("IntegratedCircuitCardIdentity") or "")
    mcc, mnc = v.get("MobileSubscriberCountryCode"), v.get("MobileSubscriberNetworkCode")
    carrier = carrier_name(v) or (f"MCC {mcc} / MNC {mnc}" if mcc and mnc else None)
    lock_name = "Привязка к оператору"
    no_sim = status == "NotInserted" or "NotInserted" in tray or "NoSIM" in tray or (
        not iccid and status in ("", "Ready"))  # "Ready" alone is also reported without a SIM

    if no_sim:
        return [_check("SIM-карта", "info", "Не вставлена"),
                _check(lock_name, "info", "Вставьте SIM-карту, чтобы проверить привязку к оператору")]
    if status in _SIM_CARRIER_LOCK:
        return [_check("SIM-карта", "bad", "iPhone не принимает эту SIM ({carrier})", carrier=carrier or "—"),
                _check(lock_name, "bad", "Похоже, iPhone привязан к другому оператору (SIM-lock). "
                                         "Проверьте по IMEI у оператора или продавца")]
    if status == "Ready":
        tail = ("…" + iccid[-4:]) if len(iccid) >= 4 else "—"
        return [_check("SIM-карта", "ok", "Работает · {carrier} · ICCID {tail}", carrier=carrier or "—", tail=tail),
                _check(lock_name, "info", "С этой SIM телефон работает. Полностью проверить привязку по USB нельзя: "
                                          "вставьте SIM другого оператора — если iPhone привязан, здесь будет предупреждение")]
    known = {
        "PINLocked": ("warn", "Заблокирована PIN-кодом — введите PIN на iPhone"),
        "PUKLocked": ("bad", "Заблокирована PUK-кодом — нужен PUK от оператора"),
        "NotReady": ("warn", "Ещё не готова — подождите немного и проверьте снова"),
        "MemoryFailure": ("bad", "Ошибка SIM-карты — проверьте SIM или лоток"),
        "Blacklisted": ("bad", "SIM-карта заблокирована оператором"),
        "FixedDialingLocked": ("warn", "Включён режим разрешённых номеров (FDN)"),
    }
    level, detail = known.get(status, ("info", ""))
    return [_check("SIM-карта", level, detail) if detail else
            _check("SIM-карта", "info", "Состояние: {state}", state=status or "—")]


# Serial numbers of parts the iPhone reports through MobileGestalt (iOS before 17.4; later
# versions answer "deprecated"). Key -> part name shown to the user.
PART_KEYS = {
    "MLBSerialNumber": "Системная плата",
    "BatterySerialNumber": "Батарея",
    "PanelSerialNumber": "Дисплей",
    "RearFacingCameraModuleSerialNumber": "Основная камера",
    "RearFacingSuperWideCameraModuleSerialNumber": "Сверхширокоугольная камера",
    "RearFacingTelephotoCameraModuleSerialNumber": "Телекамера",
    "FrontFacingCameraModuleSerialNumber": "Фронтальная камера",
    "FrontFacingIRCameraModuleSerialNumber": "Face ID",
    "MesaSerialNumber": "Touch ID",
}


def _serial_text(value) -> Optional[str]:
    if isinstance(value, bytes):
        value = value.hex() if any(b < 32 or b > 126 for b in value) else value.decode("ascii")
    if not isinstance(value, str):
        return None
    value = value.strip().strip("\x00")
    return value if len(value) >= 6 and value.strip("0") else None


def battery_serial(raw: Optional[dict]) -> Optional[str]:
    """The battery's own serial number from its IORegistry entry, if the iOS version shows it."""
    raw = raw or {}
    data = raw.get("BatteryData") or {}
    for src in (raw, data):
        for key in ("Serial", "BatterySerialNumber"):
            serial = _serial_text(src.get(key))
            if serial:
                return serial
    return None


async def read_part_serials(lockdown, battery_raw: Optional[dict] = None) -> dict:
    """Serial numbers of the parts this iOS version reports. Never fails: unknown parts are left out."""
    parts: dict[str, str] = {}
    try:
        async with DiagnosticsService(lockdown) as diag:
            values = await diag.mobilegestalt(list(PART_KEYS))
        for key in PART_KEYS:
            serial = _serial_text((values or {}).get(key))
            if serial:
                parts[key] = serial
    except Exception:
        pass  # iOS 17.4+ no longer answers MobileGestalt over USB
    if "BatterySerialNumber" not in parts:
        serial = battery_serial(battery_raw)
        if serial:
            parts["BatterySerialNumber"] = serial
    return parts


def parts_checks(current: dict, baseline: Optional[dict], since: Optional[str]) -> list[dict]:
    """Compare part serial numbers with the ones recorded the first time this iPhone was checked.

    This shows a part replaced after that first check. Whether a part was original before it
    cannot be told without Apple's factory records, which the phone does not hand out over USB."""
    name = "Детали"
    if not current:
        return [_check(name, "info", "Эта версия iOS не сообщает серийные номера деталей по USB")]
    names = lambda keys: ", ".join(tr(PART_KEYS[k]) for k in PART_KEYS if k in keys)  # noqa: E731
    if not baseline:
        return [_check(name, "info", "Записаны серийные номера: {parts}. При следующих проверках программа "
                                     "сообщит, если какую-то из этих деталей заменят", parts=names(current))]
    changed = [k for k in PART_KEYS if k in current and k in baseline and current[k] != baseline[k]]
    compared = [k for k in PART_KEYS if k in current and k in baseline]
    if changed:
        return [_check(name, "bad", "Заменено после проверки {date}: {parts}", date=since or "—", parts=names(changed))]
    if not compared:
        return [_check(name, "info", "Нечего сравнить с прошлой проверкой — записаны: {parts}", parts=names(current))]
    return [_check(name, "ok", "Не менялись с проверки {date} ({parts})", date=since or "—", parts=names(compared))]


def ios_major(version: Optional[str]) -> int:
    """Major iOS version from ProductVersion ("7.1.2" -> 7); 0 when unknown."""
    try:
        return int(str(version).split(".")[0])
    except (TypeError, ValueError):
        return 0


# com.apple.mobileactivationd (session activation) exists since iOS 10. Older devices
# (iPhone 4 on iOS 7, 4S on iOS 9...) are activated through lockdownd directly.
LEGACY_ACTIVATION_BELOW_IOS = 10


def extract_activation_record(content: bytes) -> Optional[dict]:
    """Pull the activation record out of Apple's reply to a legacy (pre-iOS 10) request.
    The reply is a plist, sometimes embedded in an HTML page. Returns None when the
    server sent no record (e.g. it wants a SIM card or refused the device)."""
    import re
    m = re.search(rb"<plist.*?</plist>", content, re.DOTALL)
    try:
        reply = plistlib.loads(m.group(0) if m else content)
    except Exception:
        return None
    if not isinstance(reply, dict):
        return None
    node = reply.get("iphone-activation") or reply.get("device-activation") or {}
    record = node.get("activation-record") if isinstance(node, dict) else None
    return record if isinstance(record, dict) and record else None


async def _activation_lock_status(lockdown) -> Optional[bool]:
    """Ask Apple's activation server, the same way the iPhone does during setup,
    whether the device is locked to an Apple ID. Nothing is applied to the device.
    Only meaningful before activation; returns None when the answer is unknown."""
    service = MobileActivationService(lockdown)
    headers = {"Content-Type": "application/x-apple-plist", **ACTIVATION_HEADERS}
    try:
        blob = await service.create_activation_session_info()
        handshake, _ = await asyncio.to_thread(
            service.post, ACTIVATION_DRM_HANDSHAKE_URL, plistlib.dumps(blob), headers)
        info = await service.create_activation_info_with_session(handshake)
        request = {"activation-info": plistlib.dumps(info)}
    except Exception as session_error:
        # Older iOS without session activation. If that fails too, report the first error:
        # it says what really went wrong (e.g. no connection to Apple), the second one
        # ("No such value") only that this iPhone has no old-style activation data.
        try:
            request = {"activation-info": plistlib.dumps(await lockdown.get_value(key="ActivationInfo"))}
        except Exception:
            raise session_error from None
    content, resp_headers = await asyncio.to_thread(service.post, ACTIVATION_URL, request)
    ctype = resp_headers.get("Content-Type", "")
    if "buddyml" in ctype:
        # A login form (Apple ID / password fields) means Activation Lock.
        return b"editableTextRow" in content or b"secure" in content
    if "xml" in ctype:
        return False  # an activation record came back: no lock
    return None


# ---------------------------------------------------------------------------
# Activation-Lock sign-in by the OWNER.
#
# When an iPhone is locked to an Apple ID, Apple's activation server answers with a
# sign-in page instead of an activation record. The legitimate way past it is the owner
# proving ownership with their own Apple ID (and, with two-factor, the code from a trusted
# device). This is authentication, not a bypass: Apple checks the credentials and a wrong
# answer simply fails. The credentials go ONLY to Apple's activation server over the
# library's verified HTTPS, are never written to history, the journal, settings or the log,
# and are cleared from memory after each step.
# ---------------------------------------------------------------------------
def _is_secure_field(editable) -> bool:
    val = str(editable.get("secure", "")).strip().lower()
    if val in ("true", "1", "yes"):
        return True
    label = (editable.get("label") or "").lower()
    return any(w in label for w in ("password", "пароль", "пароль", "passcode", "код", "code"))


def parse_activation_form(content: bytes) -> dict:
    """Turn Apple's sign-in page (BuddyML) into the fields to show the owner.

    Returns {title, description, fields: [{id, label, secure, placeholder}], server_info},
    where server_info is Apple's hidden data that must be sent back with the answer."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(content.decode("utf-8", "replace") if isinstance(content, bytes) else content)
    nav = root.find("page/navigationBar")
    footer = root.find("page/tableView/section/footer")
    info_node = root.find("serverInfo")
    fields = []
    for editable in root.findall("page//editableTextRow"):
        fid = editable.get("id")
        if fid:
            fields.append({"id": fid, "label": editable.get("label") or "",
                           "secure": _is_secure_field(editable),
                           "placeholder": editable.get("placeholder") or ""})
    return {"title": (nav.get("title") if nav is not None else "") or "",
            "description": (footer.text if footer is not None else "") or "",
            "fields": fields,
            "server_info": dict(info_node.items()) if info_node is not None else {}}


class AppleIDActivation:
    """Drives the owner sign-in step by step: start() begins activation and returns either
    that the phone is already activated/not locked, or the first Apple form; submit(values)
    sends the owner's answers and returns the next form (e.g. the two-factor code) or success.
    Credentials are held only for the one request that sends them to Apple, then cleared."""

    def __init__(self, serial: str, log: Log):
        self.serial = serial
        self.log = log
        self.lockdown: Optional[LockdownClient] = None
        self.service = None
        self.session_mode = False
        self._server_info: dict = {}
        self.done = False

    async def start(self) -> dict:
        _ensure_backend()
        self.lockdown = await create_using_usbmux(serial=self.serial, autopair=True, pair_timeout=60)
        self.service = MobileActivationService(self.lockdown)
        if await self.service.state() != "Unactivated":
            self.done = True
            return {"activated": True}
        headers = {"Content-Type": "application/x-apple-plist", **ACTIVATION_HEADERS}
        try:
            blob = await self.service.create_activation_session_info()
            handshake, _ = await asyncio.to_thread(
                self.service.post, ACTIVATION_DRM_HANDSHAKE_URL, plistlib.dumps(blob), headers)
            activation_info = await self.service.create_activation_info_with_session(handshake)
            self.session_mode = True
        except Exception:
            activation_info = await self.lockdown.get_value(key="ActivationInfo")
            self.session_mode = False
        content, resp_headers = await asyncio.to_thread(
            self.service.post, ACTIVATION_URL, {"activation-info": plistlib.dumps(activation_info)})
        return await self._handle(content, resp_headers)

    async def submit(self, values: dict) -> dict:
        if self.service is None:
            raise UserFacingError(t("Вход прерван. Начните заново."))
        data = {k: ("" if v is None else str(v)) for k, v in (values or {}).items()}
        data.update(self._server_info)
        try:
            content, resp_headers = await asyncio.to_thread(self.service.post, ACTIVATION_URL, data)
        finally:
            data.clear()  # the password lived only for the one request to Apple
        return await self._handle(content, resp_headers)

    async def _handle(self, content: bytes, resp_headers) -> dict:
        ctype = resp_headers.get("Content-Type", "")
        if "buddyml" in ctype:
            form = parse_activation_form(content)
            self._server_info = form.pop("server_info")
            if not form["fields"]:
                raise UserFacingError(t("Apple просит подтверждение, но не прислала полей для ввода. "
                                        "Повторите вход владельца на самом iPhone."))
            return {"form": form}
        if "xml" not in ctype:
            raise UserFacingError(t("Apple вернула неожиданный ответ. Повторите позже."))
        if self.session_mode:
            await self.service.activate_with_session(content, resp_headers)
        else:
            await self.service.activate_with_lockdown(content)
        try:
            await self.lockdown.set_value(True, key="ActivationStateAcknowledged")
        except Exception:
            pass
        self.done = True
        return {"activated": True}

    async def close(self) -> None:
        self._server_info = {}
        self.service = None
        if self.lockdown is not None:
            await _close_quietly(self.lockdown)
            self.lockdown = None


NETWORK_ERRORS = {"ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "SSLError", "ProxyError",
                  "URLError", "gaierror", "TimeoutError", "ConnectionRefusedError", "ConnectionResetError",
                  "NewConnectionError", "MaxRetryError", "NameResolutionError"}


def is_network_error(e: Optional[BaseException]) -> bool:
    """The computer could not reach Apple (no internet, DNS, proxy, timeout), as opposed
    to the iPhone refusing or not having what was asked for."""
    seen = 0
    while e is not None and seen < 8:
        if type(e).__name__ in NETWORK_ERRORS:
            return True
        e = e.__cause__ or e.__context__
        seen += 1
    return False


def is_service_unavailable(e: Optional[BaseException]) -> bool:
    """The iPhone does not offer this service now (e.g. before activation on new iOS)."""
    text = str(e).lower()
    return type(e).__name__ in ("InvalidServiceError", "StartServiceError") or \
        "does not offer the requested service" in text or "invalidservice" in text


async def lock_checks(lockdown, own_cert: Optional[bytes] = None, check_activation: bool = True) -> list[dict]:
    """Find My (Activation Lock) and MDM / remote management.

    check_activation=False skips the activation-server query, which must not run while
    the same device is being activated (both use the device's activation session)."""
    results = []
    v = lockdown.all_values

    if v.get("ActivationState") == "Unactivated" and not check_activation:
        results.append(_check("Локатор (блокировка активации)", "info", "Проверка отложена — идёт активация"))
    elif v.get("ActivationState") == "Unactivated":
        try:
            locked = await _activation_lock_status(lockdown)
            if locked:
                results.append(_check("Локатор (блокировка активации)", "bad",
                                      "Устройство привязано к Apple ID. Снимается входом владельца: пароль Apple ID "
                                      "(кнопка ниже), или на самом iPhone «Разблокировать с помощью код-пароля?» "
                                      "и старый код-пароль устройства (iOS 15.2+), или отвязка на icloud.com/find"))
            elif locked is False:
                results.append(_check("Локатор (блокировка активации)", "ok", "Блокировки нет"))
            else:
                results.append(_check("Локатор (блокировка активации)", "warn", "Сервер Apple не дал однозначного ответа"))
        except Exception as e:
            if is_network_error(e):
                results.append(_check("Локатор (блокировка активации)", "warn",
                                      "Нет связи с сервером Apple — проверьте интернет на компьютере: {e}",
                                      e=short_error(e)))
            elif (is_service_unavailable(e) or "no such value" in str(e).lower()
                  or "failed to retrieve session info" in str(e).lower()
                  or "refused to create an activation session" in str(e).lower()):
                # New iOS (16+/26) does not expose the Activation-Lock status over USB before
                # activation — it refuses to open an activation session or to return session
                # info. That is expected, not a fault: a neutral note, not a raw error dump.
                results.append(_check("Локатор (блокировка активации)", "info",
                                      "На этой iOS статус Локатора до активации по USB не читается. "
                                      "Проверьте после активации на iPhone: Настройки → [имя] → Локатор"))
            else:
                results.append(_check("Локатор (блокировка активации)", "warn",
                                      "iPhone не дал проверить ({e}). Проверьте после активации: "
                                      "Настройки → [имя] → Локатор", e=short_error(e)))
    else:
        results.append(_check("Локатор (блокировка активации)", "info",
                              "Устройство уже активировано — по USB статус не узнать. "
                              "Проверьте на iPhone: Настройки → [имя] → Локатор. "
                              "Перед продажей/сбросом его нужно выключить"))

    try:
        async with MobileConfigService(lockdown) as mc:
            cc = await mc.get_cloud_configuration() or {}
            profiles = await mc.get_profile_list()
    except Exception as e:
        if v.get("ActivationState") == "Unactivated" and is_service_unavailable(e):
            results.append(_check("MDM (удалённое управление)", "info",
                                  "До активации этот iPhone не даёт прочитать — проверьте после активации"))
        else:
            results.append(_check("MDM (удалённое управление)", "warn", "Не удалось прочитать: {e}", e=short_error(e)))
        return results

    ours = own_cert is not None and own_cert in cc.get("SupervisorHostCertificates", [])
    org = cc.get("OrganizationName")
    if ours:
        results.append(_check("MDM (удалённое управление)", "ok", "Под контролем этого компьютера (iActivator)"))
    elif cc.get("IsMDMUnremovable") or cc.get("ConfigurationURL"):
        results.append(_check("MDM (удалённое управление)", "bad",
                              "Устройство в корпоративной программе (Apple Business Manager): {org}. "
                              "Удалить может только владелец организации", org=org or t("организация неизвестна")))
    elif not cc.get("IsSupervised") and cc.get("ConfigurationSource") == 2 and cc.get("SkipSetup"):
        results.append(_check("MDM (удалённое управление)", "ok", "Не управляется (только пропуск экранов настройки)"))
    elif cc.get("IsSupervised") or org:
        results.append(_check("MDM (удалённое управление)", "warn",
                              "Контролируемый режим: {org} (снимается стиранием)", org=org or t("неизвестная организация")))
    else:
        results.append(_check("MDM (удалённое управление)", "ok", "Не управляется"))

    meta = profiles.get("ProfileMetadata", {})
    foreign = {pid: m for pid, m in meta.items() if not pid.startswith("com.iactivator.")}
    locked_profiles = [m.get("PayloadDisplayName", pid) for pid, m in foreign.items() if m.get("PayloadRemovalDisallowed")]
    if locked_profiles:
        results.append(_check("Профили", "bad", t("Неудаляемые профили: ") + ", ".join(locked_profiles)))
    elif foreign:
        results.append(_check("Профили", "warn", t("Установлены профили: ") +
                              ", ".join(m.get("PayloadDisplayName", pid) for pid, m in foreign.items())))

    try:
        r = await lockdown.get_value("com.apple.mobile.restriction") or {}
        if r.get("ProhibitAppInstall") or r.get("ProhibitAppDelete"):
            results.append(_check("Ограничения", "warn", "Запрещена установка/удаление приложений"))
    except Exception:
        pass
    return results


async def get_lock_checks(serial: str, check_activation: bool = True) -> list[dict]:
    async with device(serial) as lockdown:
        return await lock_checks(lockdown, _own_cert(), check_activation)


def _own_cert() -> Optional[bytes]:
    path = app_data_dir() / "supervision_keybag.pem"
    return _cert_der(path) if path.exists() else None


async def run_health_check(serial: str, check_activation: bool = True,
                           parts_out: Optional[dict] = None) -> list[dict]:
    """parts_out, when given, receives the part serial numbers (compared by the caller with history)."""
    results: list[dict] = []
    async with device(serial) as lockdown:
        v = lockdown.all_values

        # Battery
        battery = None
        try:
            async with DiagnosticsService(lockdown) as diag:
                raw = await diag.get_battery()
            battery = _battery_info(raw or {}) | {"external": bool((raw or {}).get("ExternalConnected"))}
            if parts_out is not None:
                parts_out["serials"] = await read_part_serials(lockdown, raw)  # absent = could not read
        except Exception as e:
            results.append(_check("Батарея", "warn", "Нет доступа к диагностике (разблокируйте iPhone): {e}", e=short_error(e)))
        if battery:
            h, cyc = battery.get("health"), battery.get("cycles")
            if h is None:
                results.append(_check("Ёмкость батареи", "warn", "Устройство не сообщило ёмкость"))
            else:
                st = "ok" if h >= 85 else "warn" if h >= 80 else "bad"
                note = {"ok": "в норме", "warn": "износ заметен", "bad": "рекомендуется замена"}[st]
                if h > 100:
                    note = "новая батарея: ёмкость выше заводской, это нормально"
                results.append(_check("Ёмкость батареи", st, "{h}% ({full} из {design} мАч) — {note}",
                                      h=min(h, 100), full=battery["full_mah"], design=battery["design_mah"], note=tr(note)))
            if cyc is not None:
                st = "ok" if cyc < 500 else "warn" if cyc < 1000 else "bad"
                results.append(_check("Циклы зарядки", st, str(cyc)))
            temp = battery.get("temperature")
            if temp is not None:
                st = "ok" if temp < 40 else "warn" if temp < 45 else "bad"
                results.append(_check("Температура батареи", st, f"{temp} °C"))
            level = battery.get("level")
            if battery["external"] and not battery["charging"] and level is not None and level < 80:
                results.append(_check("Зарядка", "warn",
                                      "Кабель подключён, но заряд ({level}%) не идёт — проверьте кабель, порт или контроллер зарядки", level=level))

        # Radios: an empty address / missing modem firmware usually means a chip that did not start
        for key, name in (("WiFiAddress", "Wi-Fi модуль"), ("BluetoothAddress", "Bluetooth")):
            addr = v.get(key)
            ok = bool(addr) and addr.replace(":", "").strip("0") != ""
            results.append(_check(name, "ok" if ok else "bad", addr if ok else "Адрес отсутствует — модуль не определяется"))
        if v.get("TelephonyCapability"):
            if not v.get("BasebandVersion"):
                results.append(_check("Модем", "bad", "Нет версии прошивки модема — модем не запустился"))
            elif not v.get("InternationalMobileEquipmentIdentity"):
                results.append(_check("Модем", "bad", "IMEI не читается"))
            else:
                results.append(_check("Модем", "ok", "прошивка {fw}", fw=v.get("BasebandVersion")))
            results.extend(sim_checks(v))

        # Storage
        try:
            du = await lockdown.get_value("com.apple.disk_usage") or {}
            total, free = du.get("TotalDiskCapacity"), du.get("AmountDataAvailable")
            if total and free is not None:
                pct = free * 100 / total
                st = "ok" if pct >= 10 else "warn" if pct >= 3 else "bad"
                results.append(_check("Память", st, "свободно {free} из {total} ГБ ({pct}%)",
                                      free=f"{free / 1e9:.1f}", total=f"{total / 1e9:.0f}", pct=f"{pct:.0f}"))
        except Exception:
            pass

        # Kernel panics
        try:
            results.extend(await _panic_checks(lockdown))
        except Exception as e:
            results.append(_check("Перезагрузки (panic)", "warn", "Не удалось прочитать журналы: {e}", e=short_error(e)))

        results.append(_usb_connection_check())

        results = await lock_checks(lockdown, _own_cert(), check_activation) + results
        return results


def build_wifi_profile(wifi: WifiOptions) -> tuple[bytes, str]:
    ssid = wifi.ssid.strip()
    # Stable identifiers: re-installing the same network replaces the old profile
    # instead of piling up conflicting duplicates.
    ns = uuid.uuid5(uuid.NAMESPACE_DNS, "iactivator.wifi." + ssid)
    profile_id = f"com.iactivator.wifi.{ns}"
    payload = {
        "PayloadType": "com.apple.wifi.managed",
        "PayloadVersion": 1,
        "PayloadIdentifier": profile_id + ".payload",
        "PayloadUUID": str(uuid.uuid5(ns, "payload")).upper(),
        "PayloadDisplayName": "Wi-Fi",
        "SSID_STR": ssid,
        "HIDDEN_NETWORK": wifi.hidden,
        "AutoJoin": wifi.auto_join,
        "EncryptionType": wifi.security,
        "IsHotspot": False,
        "CaptiveBypass": False,
        "ProxyType": "None",
        # A randomized ("private") MAC breaks routers with MAC filtering or DHCP
        # reservations — another reason the network "is set but does not work".
        "DisableAssociationMACRandomization": wifi.disable_mac_randomization,
    }
    if wifi.security != "None":
        payload["Password"] = wifi.password
    profile = {
        "PayloadType": "Configuration",
        "PayloadVersion": 1,
        "PayloadIdentifier": profile_id,
        "PayloadUUID": str(ns).upper(),
        "PayloadDisplayName": f"Wi-Fi: {ssid}",
        "PayloadRemovalDisallowed": False,
        "PayloadContent": [payload],
    }
    return plistlib.dumps(profile), profile_id


def _validate_wifi(wifi: WifiOptions) -> None:
    if not wifi.ssid.strip():
        raise UserFacingError("Не указано имя Wi-Fi сети (SSID).")
    if wifi.ssid != wifi.ssid.strip():
        raise UserFacingError("В имени сети есть пробелы в начале/конце — уберите их, иначе iPhone не найдёт сеть.")
    if wifi.security in ("Any", "WPA", "WPA2", "WPA3") and not (8 <= len(wifi.password) <= 63):
        raise UserFacingError("Пароль WPA/WPA2/WPA3 должен быть от 8 до 63 символов.")


def _cert_der(keybag: Path) -> bytes:
    return x509.load_pem_x509_certificate(keybag.read_bytes()).public_bytes(Encoding.DER)


# Named stages shown as a live checklist in the UI during a run.
STEP_ACTIVATE = "Активация"
STEP_LANG = "Язык и регион"
STEP_SKIP = "Пропуск настроек"
STEP_WIFI = "Wi-Fi"


class Activator:
    def __init__(self, serial: str, log: Log, step=None):
        self.serial = serial
        self.log = log
        # step(name, status, detail="") — status: run | ok | warn | error. No-op by default.
        self.step = step or (lambda name, status, detail="": None)
        self.lockdown: Optional[LockdownClient] = None

    async def connect(self) -> LockdownClient:
        _ensure_backend()
        if self.lockdown is not None:
            await self.lockdown.close()
        self.log("Подключение к устройству… (если появится «Доверять этому компьютеру?» — нажмите «Доверять»)")
        self.lockdown = await create_using_usbmux(serial=self.serial, autopair=True, pair_timeout=120)
        return self.lockdown

    async def close(self) -> None:
        if self.lockdown is not None:
            await self.lockdown.close()
            self.lockdown = None

    async def run(self, opts: SetupOptions) -> None:
        if opts.wifi:
            _validate_wifi(opts.wifi)
        lockdown = await self.connect()
        v = lockdown.all_values
        self.log(t("Устройство: {pt} iOS {pv}, состояние: {st}",
                   pt=v.get('ProductType'), pv=v.get('ProductVersion'), st=v.get('ActivationState')))

        # Order matters. Once the iPhone gets online during setup, Setup Assistant fetches
        # its own (empty) configuration from Apple and overwrites ours — the screens then
        # show up again. So: activate over USB (the iPhone stays offline), apply the
        # skip-setup configuration, and give it Wi-Fi only after setup has finished.
        # (The configuration service is not available before activation.)
        if opts.activate:
            self.step(STEP_ACTIVATE, "run")
            await self.activate()
            self.step(STEP_ACTIVATE, "ok")
        self.step(STEP_LANG, "run")
        await self.set_language_region(opts)
        self.step(STEP_LANG, "ok")

        keybag = keybag_path(opts.organization) if opts.skip_setup and opts.supervise else None
        legacy = 0 < ios_major(v.get("ProductVersion")) < LEGACY_ACTIVATION_BELOW_IOS
        if opts.skip_setup and legacy:
            # Old iOS may not accept the skip-setup configuration; activation already
            # succeeded, so report it and carry on instead of failing the whole run.
            self.step(STEP_SKIP, "run")
            try:
                await self.apply_cloud_configuration(opts, keybag)
                self.step(STEP_SKIP, "ok")
            except UserFacingError:
                raise
            except Exception as e:
                self.log(t("⚠ Старая iOS не приняла пропуск экранов ({e}) — пройдите их на iPhone вручную.",
                           e=short_error(e)))
                self.step(STEP_SKIP, "warn", "не поддерживается этой версией iOS")
                await self.connect()
        elif opts.skip_setup:
            self.step(STEP_SKIP, "run")
            await self.apply_cloud_configuration(opts, keybag)
            self.step(STEP_SKIP, "ok")
        elif await self.setup_finished() is False:
            self.log("ℹ «Пропустить все экраны настройки» выключено — экраны на iPhone нужно пройти вручную.")

        if opts.wifi:
            self.step(STEP_WIFI, "run")
            if opts.skip_setup and await self.setup_finished() is False:
                self.log("📱 Проведите вверх по экрану iPhone — он перейдёт на главный экран без настроек. "
                         "Wi-Fi установлю сразу после этого.")
                if not await self.wait_setup_finished(timeout=600):
                    self.log("⚠ iPhone не завершил настройку за 10 минут. Wi-Fi не установлен — "
                             "нажмите «Только Wi-Fi», когда iPhone будет на главном экране.")
                    self.step(STEP_WIFI, "warn", "не установлен — нажмите «Только Wi-Fi» на главном экране")
                    return
            await self.install_wifi(opts.wifi, keybag)
            self.step(STEP_WIFI, "ok")

        self.log("✅ Готово. Если iPhone ещё на экране «Привет» — проведите вверх.")

    async def setup_finished(self) -> Optional[bool]:
        try:
            return bool(await self.lockdown.get_value("com.apple.purplebuddy", "SetupDone"))
        except Exception:
            return None

    async def wait_setup_finished(self, timeout: float) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            await asyncio.sleep(3)
            done = await self.setup_finished()
            if done is None:  # connection dropped (cable, lock screen); reconnect quietly
                try:
                    self.lockdown = await create_using_usbmux(serial=self.serial, autopair=True, pair_timeout=30)
                except Exception:
                    continue
            elif done:
                self.log("iPhone завершил настройку.")
                await asyncio.sleep(3)  # let Setup Assistant close before installing profiles
                return True
        return False

    ACTIVATION_ATTEMPTS = 3

    async def activate(self) -> None:
        # Activation goes through this computer's internet connection over USB, so the
        # iPhone itself does not need Wi-Fi. On Windows the first try can fail for a
        # transient reason — the Apple USB service or the device is not ready yet, or the
        # connection blips mid-handshake — so retry a couple of times (reconnecting first)
        # instead of failing. Activation Lock and other clear problems are not retried.
        _ensure_backend()
        last_error: Optional[BaseException] = None
        for attempt in range(1, self.ACTIVATION_ATTEMPTS + 1):
            try:
                state = await MobileActivationService(self.lockdown).state()
                if state != "Unactivated":
                    self.log("Устройство активировано." if attempt > 1
                             else t("Активация не требуется (состояние: {state}).", state=state))
                    return
            except Exception:
                pass  # couldn't read state (connection not ready) — the attempt below reconnects
            if attempt == 1:
                self.log("Активация через серверы Apple (интернет компьютера)…")
            try:
                if 0 < ios_major(self.lockdown.all_values.get("ProductVersion")) < LEGACY_ACTIVATION_BELOW_IOS:
                    await self._activate_legacy()
                else:
                    await MobileActivationService(self.lockdown).activate(skip_apple_id_query=True)
                self.log("Устройство активировано.")
                await self.connect()
                return
            except UserFacingError:
                raise  # a clear, final problem (e.g. no SIM on old iOS) — do not retry
            except MobileActivationException as e:
                if "iCloud" in str(e) or "Activation Lock" in str(e):
                    raise ActivationLockError(t(
                        "На устройстве включена Блокировка активации (Найти iPhone). "
                        "Войдите под Apple ID владельца по кнопке ниже, либо на самом iPhone «Разблокировать "
                        "с помощью код-пароля?» и старый код-пароль устройства (iOS 15.2+), либо снимите на "
                        "icloud.com/find. Программа не обходит эту блокировку."
                    )) from e
                last_error = e
            except Exception as e:
                # The connection can drop at the exact moment activation finishes and surface
                # as a generic error, even though Apple already activated the device.
                if await self._now_activated():
                    self.log("Устройство активировано.")
                    return
                last_error = e
            if attempt < self.ACTIVATION_ATTEMPTS:
                self.log(t("Не удалось с попытки {n} — повторяю через пару секунд…", n=attempt))
                await asyncio.sleep(2 * attempt)
                try:
                    await self.connect()
                except Exception:
                    pass
        if last_error is None:  # defensive: the loop always sets it before falling through
            raise UserFacingError(t("Не удалось активировать устройство."))
        raise last_error

    async def _activate_legacy(self) -> None:
        """Activation for iOS older than 10 (iPhone 4 / 4S era): no mobileactivationd, so
        the activation info is read from lockdownd, sent to Apple, and the returned
        record is written back with the lockdown "Activate" request."""
        v = self.lockdown.all_values
        self.log(t("Старая iOS ({pv}): активация через lockdown (без сессии).", pv=v.get("ProductVersion")))
        try:
            info = await self.lockdown.get_value(key="ActivationInfo")
        except Exception as e:
            raise UserFacingError(t(
                "iPhone не выдал данные для активации: {e}. Разблокируйте экран, проверьте кабель "
                "и что в телефон вставлена SIM-карта, затем повторите.", e=short_error(e))) from e
        request: dict = {
            "InStoreActivation": False,
            "AppleSerialNumber": v.get("SerialNumber"),
            "activation-info": plistlib.dumps(info),
        }
        for field_name, key in (("IMEI", "InternationalMobileEquipmentIdentity"),
                                ("MEID", "MobileEquipmentIdentifier"),
                                ("IMSI", "InternationalMobileSubscriberIdentity"),
                                ("ICCID", "IntegratedCircuitCardIdentity")):
            if v.get(key) is not None:
                request[field_name] = v[key]
        no_sim = bool(v.get("TelephonyCapability")) and "ICCID" not in request
        if no_sim:
            self.log("  ⚠ SIM-карта не обнаружена. Старые iPhone обычно не активируются без SIM.")

        service = MobileActivationService(self.lockdown)
        content, headers = await asyncio.to_thread(service.post, ACTIVATION_URL, request)
        if "buddyml" in headers.get("Content-Type", ""):
            raise MobileActivationException("The device is iCloud locked (Activation Lock).")
        record = extract_activation_record(content)
        if record is None:
            raise UserFacingError(t(
                "Сервер Apple не выдал запись активации для этого устройства.") + (" " + t(
                "Вставьте рабочую SIM-карту и повторите.") if no_sim else ""))
        await self.lockdown._request("Activate", {"ActivationRecord": record})
        try:
            await self.lockdown.set_value(True, key="ActivationStateAcknowledged")
        except Exception:
            pass  # not present on every old iOS; the device is activated either way

    async def _now_activated(self) -> bool:
        """Reconnect and report whether the device is already activated."""
        try:
            await self.connect()
            return (await MobileActivationService(self.lockdown).state()) == "Activated"
        except Exception:
            return False

    async def set_language_region(self, opts: SetupOptions) -> None:
        locale = f"{opts.language.split('-')[0]}_{opts.region}"
        self.log(t("Язык: {language}, регион/локаль: {locale}, часовой пояс: {timezone}",
                   language=opts.language, locale=locale, timezone=opts.timezone))
        await self.lockdown.set_language(opts.language)
        await self.lockdown.set_locale(locale)
        for setter, value, what in (
            (self.lockdown.set_timezone, opts.timezone, t("часовой пояс")),
            (self.lockdown.set_uses24h_clock, opts.use_24h, t("24-часовой формат")),
        ):
            try:
                await setter(value)
            except Exception as e:  # not writable on some iOS versions; not critical
                self.log(t("  ⚠ не удалось установить {what}: {e}", what=what, e=e))

    async def apply_cloud_configuration(self, opts: SetupOptions, keybag: Optional[Path]) -> None:
        cert = _cert_der(keybag) if keybag is not None else None
        async with MobileConfigService(self.lockdown) as mc:
            current = await mc.get_cloud_configuration() or {}
            if cert is not None and current.get("IsSupervised") and cert in current.get("SupervisorHostCertificates", []):
                self.log("Конфигурация уже применена этим компьютером — пропускаю.")
                return
            if cert is None and current.get("ConfigurationSource") == 2 and current.get("SkipSetup"):
                self.log("Пропуск экранов уже настроен — пропускаю.")
                return
            self.log(t("Применяю конфигурацию: пропуск экранов настройки") +
                     (t(" + контролируемый режим…") if cert is not None else "…"))
            config = {
                "AllowPairing": True,
                "CloudConfigurationUIComplete": True,
                "ConfigurationSource": 2,
                "ConfigurationWasApplied": True,
                "IsMDMUnremovable": False,
                "IsMandatory": True,
                "IsMultiUser": False,
                "IsSupervised": cert is not None,
                "OrganizationMagic": str(uuid.uuid4()),
                "OrganizationName": opts.organization,
                "PostSetupProfileWasInstalled": True,
                "SkipSetup": opts.skip_panes,
            }
            if cert is not None:
                config["SupervisorHostCertificates"] = [cert]
            try:
                await mc.set_cloud_configuration(config)
            except CloudConfigurationAlreadyPresentError as e:
                raise UserFacingError(t(
                    "iPhone уже получил свою конфигурацию настройки (он выходил в интернет во время "
                    "настройки, или его настраивали 3uTools / Apple Configurator), и iOS не даёт её заменить. "
                    "Нажмите «Стереть…», затем «Запустить» — после стирания экраны будут пропущены."
                )) from e
        self.log("Экраны настройки будут пропущены.")
        await self.connect()

    async def install_wifi(self, wifi: WifiOptions, keybag: Optional[Path]) -> None:
        profile, profile_id = build_wifi_profile(wifi)
        self.log(t("Wi-Fi: «{ssid}», защита {security}, {hidden}{mac}",
                   ssid=wifi.ssid, security=wifi.security,
                   hidden=(t("скрытая, ") if wifi.hidden else ""),
                   mac=(t("без случайного MAC") if wifi.disable_mac_randomization else t("частный MAC"))))
        last_error: Optional[Exception] = None
        for attempt in (1, 2, 3):
            try:
                async with MobileConfigService(self.lockdown) as mc:
                    if keybag is None:
                        # Without supervision iOS only accepts the profile as "downloaded";
                        # the user has to confirm it once in Settings.
                        await mc.install_profile(profile)
                        self.log("  📱 На iPhone: Настройки → «Профиль загружен» (вверху) → Установить. "
                                 "Чтобы Wi-Fi ставился без нажатий, включите «Контролируемый режим» "
                                 "(на сброшенном iPhone).")
                        return
                    await mc.install_profile_silent(keybag, profile)
                    # The radio is often left off after a skipped setup: the profile is
                    # installed but nothing connects. Turning it on needs the escalated
                    # (supervisor) session that install_profile_silent just opened.
                    try:
                        await mc.set_wifi_power_state(True)
                    except ProfileError:
                        pass
                    installed = (await mc.get_profile_list()).get("ProfileMetadata", {})
                if profile_id in installed:
                    self.log("  Профиль Wi-Fi установлен и подтверждён устройством.")
                    return
                last_error = UserFacingError(t("устройство не показало профиль после установки"))
            except (ProfileError, ConnectionError, OSError) as e:
                last_error = e
            self.log(t("  попытка {attempt} не удалась: {e}; повтор…", attempt=attempt, e=short_error(last_error)))
            await asyncio.sleep(2)
            await self.connect()
        raise UserFacingError(t("Не удалось установить профиль Wi-Fi: {e}", e=short_error(last_error)))

    async def install_wifi_only(self, wifi: WifiOptions) -> None:
        """Wi-Fi for an already set-up device: silent if this computer supervises it,
        otherwise the profile has to be confirmed on the iPhone."""
        _validate_wifi(wifi)
        await self.connect()
        keybag = app_data_dir() / "supervision_keybag.pem"
        ours = False
        if keybag.exists():
            async with MobileConfigService(self.lockdown) as mc:
                current = await mc.get_cloud_configuration() or {}
            ours = _cert_der(keybag) in current.get("SupervisorHostCertificates", [])
        if not ours:
            self.log("Устройство не контролируется этим компьютером — профиль потребует подтверждения на iPhone.")
        await self.install_wifi(wifi, keybag if ours else None)

    async def erase(self) -> None:
        lockdown = await self.connect()
        self.log("Стираю устройство (все данные будут удалены)…")
        async with MobileConfigService(lockdown) as mc:
            await mc.erase_device(preserve_data_plan=True, disallow_proximity_setup=False)
        try:
            await lockdown.close()
        except Exception:
            pass  # the device drops the connection while erasing
        self.lockdown = None
        self.log("Команда стирания отправлена. Дождитесь перезагрузки iPhone.")
