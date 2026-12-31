"""Check GitHub Releases for a newer version and, in the packaged build, install it.

The program file and the data folder are separate, so updating the program never
touches history or settings. Before the running program is replaced, the download
is verified (size, SHA-256 when GitHub publishes it, and that it really is a
program / a readable archive) and the current version is copied to the data
folder, so a bad download can never leave the user without a working app.
Fails quietly when offline.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from . import __version__, applog
from .i18n import t

REPO = "mr1garik/iActivator"
_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
_lock = threading.Lock()
_cache: dict = {}

# iFlasher — my companion app. Its cross-promo in iActivator turns itself on the moment the
# iFlasher repo has its first *published* release (checked during the normal update check), so
# no iActivator rebuild is needed. Until then every iFlasher spot stays hidden. A transient
# network error never flips a previous "ready" back off.
IFLASHER_REPO = "mr1garik/iflasher"
IFLASHER_URL = f"https://github.com/{IFLASHER_REPO}"
_IFLASHER_API = f"https://api.github.com/repos/{IFLASHER_REPO}/releases/latest"


def _iflasher_ready() -> bool:
    """True once iFlasher has a published (non-draft) GitHub release.

    GitHub's releases/latest returns 200 for a published release and 404 when there is
    none yet (or the repo is empty/private). Any other failure (offline, rate-limited) is
    inconclusive, so we keep whatever we already knew instead of hiding a live promo.
    """
    import urllib.error
    try:
        req = urllib.request.Request(_IFLASHER_API, headers={
            "User-Agent": "iActivator", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=8, context=_ssl_context()) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False          # repo exists but has no published release yet
        raise                      # 403/429/etc. — inconclusive, handled by the caller
    # URLError / timeout propagate too, so the caller keeps the last known state.


def _ssl_context() -> ssl.SSLContext:
    """Verify HTTPS with the CA bundle shipped inside the app.

    A packaged build (PyInstaller) has no system OpenSSL CA path, so the default
    context fails to verify github.com and the check looks like "no internet".
    Using certifi's bundled cacert.pem fixes that on every machine.
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _ver_tuple(s: str) -> tuple:
    """Version as a tuple for comparison.

    A fourth segment is the build / hotfix number: an urgent fix ships under the
    same visible version with the build bumped (3.0.7 → 3.0.7.1), and the updater
    offers it because (3, 0, 7, 1) > (3, 0, 7). Trailing zeros are dropped first so
    padding alone never looks like a newer build: 3.0.7 and 3.0.7.0 compare equal.
    """
    out = []
    for part in (s or "").lstrip("vV").split("."):
        if part.isdigit():
            out.append(int(part))
        else:
            break
    while len(out) > 1 and out[-1] == 0:
        out.pop()
    return tuple(out)


# A release is urgent when its title or notes carry one of these markers; the banner
# then tells the user to install now instead of waiting. Case-insensitive.
_URGENT_MARKERS = ("[urgent]", "[срочно]", "[hotfix]", "[критично]")


def _clean_notes(body: str, max_lines: int = 12, max_chars: int = 900) -> str:
    """Release notes as short plain text for the "what's new" panel in the banner.

    GitHub release bodies are Markdown; strip the heaviest markup, drop the urgent
    markers and any HTML-comment lines, and cap the length so the banner stays small.
    """
    import re
    lines = []
    for raw in (body or "").replace("\r\n", "\n").split("\n"):
        ln = raw.strip()
        for m in _URGENT_MARKERS:
            ln = re.sub(re.escape(m), "", ln, flags=re.IGNORECASE)
        ln = re.sub(r"<!--.*?-->", "", ln)
        ln = re.sub(r"^#{1,6}\s*", "", ln)              # headings
        ln = re.sub(r"^[-*]\s+", "• ", ln)              # bullet markers
        ln = re.sub(r"\*\*(.+?)\*\*", r"\1", ln)         # bold
        ln = re.sub(r"`(.+?)`", r"\1", ln)               # inline code
        ln = ln.strip()
        if ln:
            lines.append(ln)
        if len(lines) >= max_lines:
            break
    return "\n".join(lines)[:max_chars].strip()


# Release file names. Up to v3.0 they were "iActivator.exe" and "iActivator-mac.zip".
# The installer in v3.0 unpacks the Mac archive in a way that loses the executable
# flag and symlinks (the updated app would not start) and may hang on Windows user
# folders with non-Latin names. Releases from v3.0.1 on use new names, so a v3.0
# install cannot find them and never runs that installer: v3.0 users update once by
# downloading the new version from the releases page.
# On Windows the app is installed by an installer (iActivator-windows-setup.exe, per user,
# no administrator rights); the portable variant is a zipped folder and is updated by hand.
ASSET_WINDOWS = "iActivator-windows-setup.exe"
ASSET_WINDOWS_PORTABLE = "iActivator-windows-portable.zip"
ASSET_MACOS = "iActivator-macos.zip"            # Apple Silicon (arm64)
ASSET_MACOS_INTEL = "iActivator-macos-intel.zip"  # Intel (x86_64) Macs
ASSET_LINUX = "iActivator-linux-x86_64.AppImage"  # Linux (x86_64), AppImage


def _asset_name() -> str:
    if sys.platform == "win32":
        return ASSET_WINDOWS
    if sys.platform.startswith("linux"):
        return ASSET_LINUX
    # macOS: Intel Macs need the x86_64 build; Apple Silicon takes the arm64 one. (Under Rosetta
    # machine() reports x86_64, which is correct — such a process is the Intel build anyway.)
    import platform
    return ASSET_MACOS_INTEL if platform.machine() == "x86_64" else ASSET_MACOS


def _error_kind(e: BaseException) -> str:
    """Why the update check failed, so the UI can say something true instead of always
    blaming the internet. 'rate_limited' is usually a shared VPN / office IP that GitHub
    throttles for anonymous requests; 'tls' is a clock or certificate problem; 'offline'
    is no connection."""
    import socket
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return "rate_limited" if e.code in (403, 429) else "other"
    if isinstance(e, ssl.SSLError):
        return "tls"
    if isinstance(e, urllib.error.URLError):
        return "tls" if isinstance(getattr(e, "reason", None), ssl.SSLError) else "offline"
    if isinstance(e, (socket.timeout, TimeoutError, ConnectionError, socket.gaierror)):
        return "offline"
    return "other"


def check(force: bool = False) -> dict:
    import time
    with _lock:
        if _cache and not force:
            return dict(_cache)
    with _lock:
        prev_iflasher = _cache.get("iflasher", "")  # keep a live promo on if a recheck is inconclusive
    info = {"current": __version__, "available": False, "page": RELEASES_PAGE, "iflasher": prev_iflasher}
    # Retry a couple of times on a transient hiccup (a blip, a slow DNS) before giving up,
    # so a single dropped request doesn't look like "no internet". A rate-limit or a TLS
    # problem won't fix itself in seconds, so those fail fast with the right message.
    for attempt in range(3):
        try:
            req = urllib.request.Request(_API, headers={
                "User-Agent": "iActivator", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=8, context=_ssl_context()) as r:
                data = json.load(r)
            info["latest"] = (data.get("tag_name", "") or "").lstrip("vV")
            info["page"] = data.get("html_url") or RELEASES_PAGE
            want = _asset_name()
            for a in data.get("assets", []):
                if a.get("name") == want:
                    info["download"] = a.get("browser_download_url")
                    info["size"] = a.get("size")
                    info["digest"] = a.get("digest")  # "sha256:…", published by GitHub for newer releases
            info["available"] = _ver_tuple(info.get("latest", "")) > _ver_tuple(__version__)
            body = data.get("body") or ""
            marks = ((data.get("name") or "") + " " + body).lower()
            info["urgent"] = info["available"] and any(m in marks for m in _URGENT_MARKERS)
            info["notes"] = _clean_notes(body)
            # Piggyback the iFlasher-readiness check on this same (already-backgrounded) update
            # check. Inconclusive failures keep the previous value set above.
            try:
                info["iflasher"] = IFLASHER_URL if _iflasher_ready() else ""
            except Exception:
                info["iflasher"] = prev_iflasher
            info.pop("error", None)
            info.pop("error_kind", None)
            break
        except Exception as e:
            kind = _error_kind(e)
            if attempt < 2 and kind in ("offline", "other"):
                time.sleep(1.2 * (attempt + 1))
                continue
            info["error"] = True
            info["error_kind"] = kind
            try:
                applog.add(t("Проверка обновлений не удалась: {kind}: {e}", kind=type(e).__name__, e=e), level="debug")
            except Exception:
                pass
            break
    with _lock:
        _cache.clear()
        _cache.update(info)
    return dict(info)


def status(force: bool = False) -> dict:
    """What the update banner shows. Install in place only when the release has the file
    this program installs; otherwise the banner offers the download page instead of a
    button that can only fail."""
    d = check(force)
    d["can_install"] = can_self_update() and bool(d.get("download"))
    return d


def open_page() -> bool:
    """Open the download page in the default browser, through the OS (webbrowser.open is
    unreliable in a packaged build)."""
    url = check().get("page") or RELEASES_PAGE
    try:
        if sys.platform == "win32":
            os.startfile(url)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", url])
        else:
            subprocess.Popen(["xdg-open", url])
        return True
    except Exception:
        try:
            import webbrowser
            return bool(webbrowser.open(url))
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Self-update: download the new build and replace the running program in place,
# then relaunch — like 3uTools. The program file and the data folder are separate,
# so this never touches history or settings. Only works in the packaged build.
# ---------------------------------------------------------------------------
_prog = {"active": False, "pct": 0, "done": False, "error": ""}


def installed_windows(exe: Path | None = None) -> bool:
    """Installed with the installer (its uninstaller sits next to the program), not portable."""
    exe = exe or Path(sys.executable)
    return (exe.resolve().parent / "unins000.exe").exists()


def can_self_update() -> bool:
    """The packaged app on macOS, or installed (not portable) on Windows."""
    if not getattr(sys, "frozen", False):
        return False
    return sys.platform == "darwin" or (sys.platform == "win32" and installed_windows())


def install_progress() -> dict:
    with _lock:
        return dict(_prog)


def start_install() -> dict:
    """Begin downloading and installing the latest release in the background."""
    if not can_self_update():
        return {"error": t("Автообновление доступно только в установленной программе.")}
    info = check(force=True)
    url = info.get("download")
    if not info.get("available") or not url:
        return {"error": t("Нет доступного обновления.")}
    with _lock:
        if _prog["active"]:
            return {"started": True}
        _prog.update(active=True, pct=0, done=False, error="")
    threading.Thread(target=_run_install, args=(url, info.get("size"), info.get("digest")), daemon=True).start()
    return {"started": True}


def _run_install(url: str, size: int | None = None, digest: str | None = None) -> None:
    try:
        applog.add(t("Загружаю обновление…"))
        path = _download(url)
        _verify_download(path, size, digest)
        applog.add(t("Устанавливаю обновление и перезапускаю…"))
        if sys.platform == "win32":
            _install_windows(path)
        else:
            _install_macos(path)
        with _lock:
            _prog.update(done=True, pct=100)
        # The helper waits for this process to exit, then swaps the files and
        # relaunches. Give it a moment to detach, then quit.
        threading.Timer(0.5, lambda: os._exit(0)).start()
    except Exception as e:
        applog.exception(e)
        applog.add(t("❌ Обновление не установлено: {e}. Программа осталась прежней.", e=e))
        with _lock:
            _prog.update(active=False, error=str(e) if isinstance(e, UpdateError) else f"{type(e).__name__}: {e}")


class UpdateError(Exception):
    """A problem with the downloaded update; the message is written for the user."""


# A real build is tens of megabytes; anything smaller is an error page or a cut-off download.
MIN_UPDATE_BYTES = 5 * 1024 * 1024


# The whole download must finish within this time; otherwise it is treated as stuck and the
# banner offers the download page instead of hanging forever.
DOWNLOAD_DEADLINE_SECONDS = 600


def _download(url: str) -> Path:
    import time
    tmp = Path(tempfile.mkdtemp(prefix="iactivator-update-"))
    dest = tmp / _asset_name()
    req = urllib.request.Request(url, headers={"User-Agent": "iActivator"})
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                with _lock:
                    _prog["pct"] = min(99, int(got * 100 / total))
            if time.monotonic() - started > DOWNLOAD_DEADLINE_SECONDS:
                raise UpdateError(t("Загрузка идёт слишком долго. Проверьте интернет или скачайте со страницы загрузки."))
    if total and got != total:
        raise UpdateError(t("Загрузка оборвалась ({got} из {total} байт). Повторите позже.", got=got, total=total))
    return dest


def _verify_download(path: Path, size: int | None, digest: str | None) -> None:
    """Refuse to install anything that is not the complete file from the release."""
    actual = path.stat().st_size
    if size and actual != size:
        raise UpdateError(t("Загрузка оборвалась ({got} из {total} байт). Повторите позже.", got=actual, total=size))
    if actual < MIN_UPDATE_BYTES:
        raise UpdateError(t("Скачанный файл слишком мал и не похож на программу."))
    if digest and digest.lower().startswith("sha256:"):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() != digest.split(":", 1)[1].strip().lower():
            raise UpdateError(t("Скачанный файл повреждён (контрольная сумма не совпала)."))
    if path.suffix.lower() == ".exe":
        with open(path, "rb") as f:
            if f.read(2) != b"MZ":
                raise UpdateError(t("Скачанный файл не является программой Windows."))
    else:
        try:
            with zipfile.ZipFile(path) as z:
                broken = z.testzip()
                has_app = any(".app/" in n for n in z.namelist())
        except zipfile.BadZipFile as e:
            raise UpdateError(t("Скачанный архив повреждён.")) from e
        if broken or not has_app:
            raise UpdateError(t("Скачанный архив повреждён."))


def backup_dir() -> Path:
    """Where the previous version is kept after an update (inside the data folder)."""
    from .core import app_data_dir
    d = app_data_dir() / "previous-version"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _current_app_macos() -> Path:
    """The running .app bundle (…/iActivator.app)."""
    for anc in Path(sys.executable).resolve().parents:
        if anc.suffix == ".app":
            return anc
    raise RuntimeError(t("Не удалось найти установленную программу для замены."))


# Paths are passed to the helper scripts as arguments, never written into the script
# text, so names with spaces, quotes or non-Latin letters (a Cyrillic user folder)
# cannot break them.
_MAC_HELPER = r"""#!/bin/bash
# args: pid new_app app backup
PID="$1"; NEW="$2"; APP="$3"; BAK="$4"
while kill -0 "$PID" 2>/dev/null; do sleep 0.3; done
if ditto "$NEW" "$APP.new"; then
  rm -rf "$BAK"
  if mv "$APP" "$BAK" 2>/dev/null || { ditto "$APP" "$BAK" && rm -rf "$APP"; }; then
    if mv "$APP.new" "$APP"; then
      xattr -dr com.apple.quarantine "$APP" 2>/dev/null
    else
      rm -rf "$APP"; mv "$BAK" "$APP" 2>/dev/null || ditto "$BAK" "$APP"   # put the old version back
    fi
  else
    rm -rf "$APP.new"
  fi
else
  rm -rf "$APP.new"
fi
open "$APP"
"""

def _check_extracted_app(folder: Path) -> Path:
    """The unpacked .app bundle, if it can actually start: its main program must be executable."""
    apps = [p for p in folder.glob("*.app") if p.is_dir()] if folder.is_dir() else []
    if not apps:
        raise UpdateError(t("Скачанный архив повреждён."))
    app = apps[0]
    macos = app / "Contents" / "MacOS"
    if not macos.is_dir() or not any(f.is_file() and os.access(f, os.X_OK) for f in macos.iterdir()):
        raise UpdateError(t("Обновление распаковалось неправильно — программа не тронута."))
    return app


def _install_macos(zip_path: Path) -> None:
    app = _current_app_macos()
    extract = zip_path.parent / "extracted"
    # ditto (the tool Finder uses) keeps the executable flags, symlinks and extended
    # attributes an .app bundle needs; Python's zipfile drops all of them.
    subprocess.run(["ditto", "-x", "-k", str(zip_path), str(extract)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    new_app = _check_extracted_app(extract)
    backup = backup_dir() / app.name
    # The helper waits for us to quit, copies the new app next to the old one, moves
    # the old one to the backup folder and only then puts the new one in place; if
    # that last step fails, the old version is moved back.
    helper = zip_path.parent / "update.sh"
    helper.write_text(_MAC_HELPER, encoding="utf-8")
    helper.chmod(0o755)
    applog.add(t("Предыдущая версия будет сохранена в: {path}", path=backup))
    subprocess.Popen(["/bin/bash", str(helper), str(os.getpid()), str(new_app), str(app), str(backup)],
                     start_new_session=True)


# Windows: the new installer runs silently once this program has exited (so no file is
# in use), keeps the install folder and shortcuts, and starts the app again ([Run] in
# installer/iActivator.iss). Passed as an encoded command: paths with spaces or a
# Cyrillic user name cannot break it.
_SETUP_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG"]


def windows_update_command(setup: Path) -> list[str]:
    """Run the installer itself — no PowerShell. The installer closes the running app
    (CloseApplications=force in installer/iActivator.iss), replaces the files, keeps the
    data folder and shortcuts, and starts the app again ([Run]). Launching it directly,
    instead of through PowerShell, removes a step that antivirus or an execution policy
    could block or slow down. The path is passed as a separate argument, so spaces or a
    Cyrillic user name cannot break it."""
    return [str(setup), *_SETUP_ARGS]


def _install_windows(setup_path: Path) -> None:
    applog.add(t("Обновление установится и программа откроется снова через несколько секунд."))
    # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB: the installer
    # keeps running after this app quits a moment later (so the files are free immediately).
    flags = 0x08000000 | 0x00000200 | 0x01000000
    try:
        subprocess.Popen(windows_update_command(setup_path), creationflags=flags, close_fds=True)
    except OSError:
        flags = 0x08000000 | 0x00000200  # some systems refuse BREAKAWAY_FROM_JOB
        subprocess.Popen(windows_update_command(setup_path), creationflags=flags, close_fds=True)
