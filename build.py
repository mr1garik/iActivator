"""Build iActivator with PyInstaller — one place for the options used by the GitHub
workflow, build_windows.bat and build_mac.sh.

    python build.py

Windows: dist/iActivator/ (a folder: the installer, installer/iActivator.iss, and the
portable zip are made from it).  macOS: dist/iActivator.app.

Why the exclusions: pymobiledevice3 brings in the dependencies of its command-line
tools (an IPython shell, screen streaming with PyAV, the iOS 17+ network tunnel, firmware
and backup parsers, a web server). This app uses only the USB lockdown services
(activation, configuration profiles, diagnostics, crash logs), which import none of
them, but `--collect-all pymobiledevice3` would pack them all: over 150 MB more to
install, scan and load. tests/test_build.py checks that the app's own
imports never need an excluded package.
"""
from __future__ import annotations

import sys

# Packages the app never imports (checked against what it loads at run time).
EXCLUDES = [
    # IPython shell of the pymobiledevice3 CLI, and what only it needs
    "IPython", "jedi", "parso", "matplotlib_inline", "stack_data", "executing", "asttokens",
    "pure_eval", "traitlets", "pexpect", "ptyprocess",
    # screen streaming (PyAV is >100 MB with its libraries)
    "av",
    # iOS 17+ remote tunnel / QUIC / network stack
    "qh3", "pmd_pytcp", "pmd_net_proto", "pytun_pmd3", "sslpsk_pmd3",
    # firmware, disk image, backup and trace parsers
    "ipsw_parser", "developer_disk_image", "pyimg4", "pyiosbackup", "remotezip", "apple_compress",
    "opack2", "pcapng", "pykdebugparser", "bpylist2", "gifs",
    # web servers used by some CLI commands
    "fastapi", "uvicorn", "starlette", "pydantic", "pydantic_core", "asgiwebdav",
    # crypto library used only by the parts above (the app uses `cryptography`)
    "Crypto",
    # GUI toolkit we don't use
    "tkinter",
    # Qt: not used as a webview backend (Windows uses Edge WebView2, macOS WebKit, Linux
    # from source GTK/WebKit, and the packaged Linux build opens the default browser). Keep
    # these out so they're never dragged into a bundle (QtWebEngine alone is ~200 MB).
    "PyQt6", "PyQt5", "PySide6", "PySide2", "qtpy",
]


def pyinstaller_args(entry: str = "main.py", name: str = "iActivator", excludes: bool = True,
                     platform: str = sys.platform) -> list[str]:
    sep = ";" if platform == "win32" else ":"
    args = ["--noconfirm", "--windowed", "--name", name,
            "--collect-all", "pymobiledevice3", "--collect-all", "webview",
            "--collect-submodules", "keyring", "--collect-data", "fpdf",
            "--add-data", f"iactivator/page.html{sep}iactivator"]
    if platform == "win32":
        # A folder, not --onefile: one file unpacks everything to a temporary folder on
        # every start (and antivirus scans it), which made the app slow to open.
        args += ["--icon", "assets/icon.ico", "--collect-submodules", "pystray",
                 "--collect-submodules", "PIL"]
    elif platform == "darwin":
        args += ["--icon", "assets/icon.icns"]
    else:
        # Linux: a folder build (packaged into an AppImage by the workflow). No webview backend
        # is bundled — an embedded QtWebEngine can't get a GL context reliably across Linux setups
        # (Wayland/EGL, VMs, headless) and aborts, and GTK/WebKit needs system libraries that can't
        # be bundled. The packaged app serves its UI in the user's default browser instead.
        pass
    if excludes:
        for module in EXCLUDES:
            args += ["--exclude-module", module]
    return args + [entry]


# macOS floor. The app is packaged against the python.org universal2 build of Python, whose
# arm64 slice runs on Big Sur (11.0) and up — so 11.0 is the real minimum on Apple Silicon.
# Declaring it means a genuinely-too-old macOS shows the normal "needs a newer version of macOS"
# dialog instead of the app sitting silently in the menu bar (see issue #13).
MACOS_MIN = "11.0"


def set_mac_min_version(app: str = "dist/iActivator.app", version: str = MACOS_MIN) -> None:
    """Write LSMinimumSystemVersion into the built .app's Info.plist."""
    import plistlib
    from pathlib import Path
    plist = Path(app) / "Contents" / "Info.plist"
    data = plistlib.loads(plist.read_bytes())
    data["LSMinimumSystemVersion"] = version
    plist.write_bytes(plistlib.dumps(data))


def main() -> None:
    import PyInstaller.__main__
    PyInstaller.__main__.run(pyinstaller_args())
    if sys.platform == "darwin":
        set_mac_min_version()


if __name__ == "__main__":
    main()
