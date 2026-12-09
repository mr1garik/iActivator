#!/bin/bash
# Build iActivator.app for macOS (run on a Mac).
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -c constraints.txt
.venv/bin/python build.py  # options and exclusions: see build.py
# Package the app the way the app's auto-update expects (ASSET_MACOS = iActivator-macos.zip).
# ditto keeps the executable bit and symlinks inside the bundle; a plain zip drops them and
# the updated app then fails to start.
(cd dist && ditto -c -k --keepParent iActivator.app iActivator-macos.zip)
echo "Done: dist/iActivator.app and dist/iActivator-macos.zip"
