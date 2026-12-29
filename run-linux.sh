#!/usr/bin/env bash
# Run iActivator on Linux from source (GNOME, KDE, any distro).
#
# Requirements on the system:
#   - usbmuxd running (so the iPhone is detected over USB)
#   - Python 3.10+
#   - a WebView backend — either system WebKitGTK (python3-gi + gir1.2-webkit2-4.1)
#     or Qt (this script will offer to pip-install pyqt6 + pyqt6-webengine if no GTK backend is found)
#
# Debian/Ubuntu example (names vary by distro):
#   sudo apt install usbmuxd python3-gi gir1.2-webkit2-4.1 python3-venv git
set -e
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "Python 3 not found. Install Python 3.10+ (set PYTHON=/path/to/python to override)."; exit 1; }

# A --system-site-packages venv so the system python3-gi / WebKitGTK is visible inside it.
if [ ! -d .venv ]; then
  echo "Creating virtual environment (.venv)…"
  "$PY" -m venv --system-site-packages .venv
fi
# shellcheck disable=SC1091
. .venv/bin/activate

python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt -c constraints.txt

# Pick a WebView backend: prefer system WebKitGTK; otherwise fall back to Qt (pip wheels).
if ! python -c "import gi; gi.require_version('WebKit2','4.1')" >/dev/null 2>&1 \
   && ! python -c "import gi; gi.require_version('WebKit2','4.0')" >/dev/null 2>&1; then
  if ! python -c "import qtpy.QtWebEngineWidgets" >/dev/null 2>&1; then
    echo "No WebKitGTK found. Installing the Qt backend (pyqt6 + pyqt6-webengine)…"
    python -m pip install qtpy pyqt6 pyqt6-webengine
  fi
fi

exec python main.py
