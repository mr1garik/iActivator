<div align="center">

**🇬🇧 English** · [🇺🇦 Українська](README.uk.md) · [🇷🇺 Русский](README.ru.md)

<img src="assets/social-preview-en.png" alt="iActivator" width="820">

### One-click iPhone activation & setup · Windows, macOS and Linux

[![Download for Windows and macOS](https://img.shields.io/badge/⬇%20Download-Windows%20%7C%20macOS-0297DE?style=for-the-badge)](https://github.com/mr1garik/iActivator/releases/latest)

[![Downloads](https://img.shields.io/github/downloads/mr1garik/iActivator/total?label=downloads&color=0297DE)](https://github.com/mr1garik/iActivator/releases)
[![MIT license](https://img.shields.io/github/license/mr1garik/iActivator?label=license&color=0297DE)](LICENSE)
![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS-2E3035)
![Interface languages](https://img.shields.io/badge/UI-EN%20%7C%20UK%20%7C%20RU%20%7C%20PL%20%7C%20ES%20%7C%20DE-0297DE)

**⭐ If it saves you time, a star helps the project grow.**

<br>

<img src="assets/demo-en.gif" alt="iActivator — iPhone activation and setup in one click" width="760">

</div>

Activate and set up an iPhone over USB in one click — activation, language, region, Wi-Fi and skipping the Setup Assistant — with a health check and PDF report. Free, open-source, runs on **Windows, macOS and Linux**, with the interface in **English, Ukrainian, Russian, Polish, Spanish and German** (Settings → App language).

<details>
<summary><b>Contents</b></summary>

- [Features](#features)
- [Screenshots](#screenshots)
- [Supported models, iOS and systems](#support-models-ios-system)
- [What it does](#what-it-does)
- [Why Wi-Fi from 3uTools sometimes fails](#why-wi-fi-from-3utools-sometimes-fails-and-whats-done-here)
- [Diagnostics & PDF report](#diagnostics--pdf-report)
- [Settings and journal](#settings-and-journal)
- [Updates](#updates)
- [Download & build](#download--build)
- [Important](#important)
- [Is this "AI slop"?](#is-this-ai-slop)
- [Related projects](#related-projects)
- [License](#license)

</details>

## Features

- 📲 **One-click activation** through Apple's servers over USB — the phone doesn't need Wi-Fi for it
- 🌐 **Language, region, timezone, 24h** — any locale, applied in one pass
- ⏭️ **Skips the Setup Assistant** screens (supervised mode, like Apple Configurator)
- 📶 **Wi-Fi via a profile**, read back from the device to confirm it applied — fixes the usual 3uTools Wi-Fi failures
- 🩺 **Health check + PDF report** — battery, Find My, MDM, 30-day crash logs, with a clear **Pass / Fail** verdict
- 📦 **Several iPhones in a row** — with "Auto on connect", every newly connected iPhone is queued and handled in turn; activated or locked phones are skipped
- 🔄 **Built-in auto-update** — one-click "Download & install", no manual reinstall
- 🌍 **Interface in 6 languages** — English, Ukrainian, Russian, Polish, Spanish, German
- 🖥️ **Windows, macOS & Linux** — free and open-source

**💬 Feedback:** found a problem or have an idea? Open an [Issue](https://github.com/mr1garik/iActivator/issues) — the app is improved based on your feedback.

## Screenshots

The **Activation** tab — connect the iPhone, pick language/region, choose the mode, and press Run. Each step reports back with a checkmark, so you see exactly what applied.

<p align="center">
  <img src="assets/screenshot-light-en.png" width="49%" alt="iActivator — Activation tab, light theme">
  <img src="assets/screenshot-dark-en.png" width="49%" alt="iActivator — Activation tab, dark theme">
</p>
<p align="center"><sub>Activation tab — light and dark themes</sub></p>

<!--
  More screenshots to add (drop the PNGs into assets/ and uncomment):
  - assets/screenshot-diagnostics.png  — Diagnostics tab with the Pass/Fail verdict
  - assets/screenshot-report.png       — a generated PDF report
  - assets/screenshot-settings.png     — Settings (languages, Wi-Fi, transfer)

<p align="center">
  <img src="assets/screenshot-diagnostics.png" width="49%" alt="Diagnostics with Pass/Fail verdict">
  <img src="assets/screenshot-settings.png" width="49%" alt="Settings">
</p>
-->

<h2 id="support-models-ios-system">Supported models, iOS and systems</h2>

| | Support |
|---|---|
| **iPhone models** | iPhone 5s and newer (anything that runs iOS 12+). iPads activate too, but the interface is designed for iPhone. |
| **iOS versions** | iOS 12–18. Screen skipping and the Wi-Fi profile work on iOS 13+; on older versions activation still goes through, but some settings may not apply. |
| **iPhone 4 / 4S (iOS 7–9)** | Experimental: activated through the legacy lockdown path. A SIM card is usually required; skipping setup screens may not be available. Not yet verified on real devices — feedback is welcome. |
| **Windows** | Windows 10 and 11. Needs the Apple driver: "Apple Devices" from the Microsoft Store or iTunes. Has a tray icon and auto-start. If the iPhone isn't detected, Settings → **Apple driver** checks the driver and offers the right fix (install Apple Devices, restart the Apple service, or reinstall the iPhone driver). |
| **macOS** | macOS 11 Big Sur and newer (Apple Silicon). No drivers needed. Controls live in the menu bar. |
| **Activation Lock (iCloud)** | Not bypassed. An iPhone tied to someone else's Apple ID must be removed from the owner's account. |

If a model or iOS version behaves differently, open an [Issue](https://github.com/mr1garik/iActivator/issues) and we'll add it to the table.

## What it does
1. Activates the iPhone through Apple's servers. Internet comes from the computer over USB, so the phone doesn't need Wi‑Fi for this.
2. Sets the language, region (locale, e.g. `en_US`), time zone and 24‑hour format.
3. Skips the Setup Assistant screens (supervised mode, like Apple Configurator and 3uTools).
4. Installs a Wi‑Fi profile and verifies that the device accepted it.

The app will not activate an iPhone with Activation Lock (iCloud) enabled: the owner's Apple ID is required.

## Why Wi‑Fi from 3uTools sometimes fails, and what's done here
| Cause | Fix |
|---|---|
| Security type hardcoded as WPA while the router runs WPA3 or WPA2/WPA3 | Defaults to `Any`: iOS picks the protocol itself |
| "Private Wi‑Fi address" (random MAC) fails a MAC filter or DHCP reservation | An option disables the random MAC for that network |
| After skipping setup, the Wi‑Fi radio stays off | The radio is forced on before installing the profile |
| The profile is installed without supervisor rights, with no one to confirm it during setup | The profile is installed silently, after escalating with a supervisor certificate |
| Spaces in the SSID, a too-short password | Checked before sending to the device |
| The profile didn't install, and the app didn't say so | After installation the profile list is read back from the device; up to 3 attempts |

## Diagnostics & PDF report
- **Health check** reads battery, Find My, MDM and the last 30 days of crash logs, and shows a clear **Pass / Fail** verdict — handy before buying or reselling a device.
- **SIM and carrier lock**: SIM state, carrier and the last digits of the ICCID. A carrier lock can't be read over USB directly, but with a SIM from another carrier a locked iPhone reports it, and the check says so.
- **Replaced parts**: the first check records the serial numbers of the parts the iPhone reports (battery on all versions; logic board, display, cameras, Face ID / Touch ID up to iOS 17.3). Later checks say if any of them was replaced since then — handy for repair shops and returns. Whether a part was original before the first check can't be told: that needs Apple's factory records, which the phone doesn't hand out over USB.
- **PDF report** per device: the health check plus an "Activation run (last run)" section with the result of each step — so you can see exactly what failed (e.g. activation went through but the phone rejected the Wi-Fi profile) without repeating the whole procedure.

## Settings and journal
- **App language:** English, Ukrainian, Russian, Polish, Spanish or German (Settings → App language). On first run the app follows your system language.
- **Theme:** System, Light, Dark, Blue night, Mint or Graphite (Settings) — the same family of themes as iOS Panic Reader.
- **Transfer settings:** Settings → "Save to file…" writes Wi‑Fi networks, language, region, modes and theme into a single `.json`. Optionally it also includes Wi‑Fi passwords, the supervision key and device history. On another computer: "Load from file…". Passwords in the file are not encrypted.
- **Journal:** every entry has a time, device and level. Filters: main, errors only, detailed (with technical error info). Daily logs are saved to the `logs` folder in the data directory and kept for 30 days. "Export to file" collects the whole journal and device history into one text file (for your own archive). "For sharing (no numbers)" does the same but hides serial numbers, IMEI and UDID and leaves out the history — that file is safe to send for diagnosis.

## Updates
- On launch the app quietly checks GitHub. If a new version is out, a bar appears at the top of the Activation tab.
- **One-click auto-update:** press **"Download & install"** — the app downloads the new version, checks it, installs it and opens again. This works in the installed app (Windows installer, macOS); the portable Windows version opens the download page instead.
- Check manually: About → Check for updates.
- **Coming from v3.0?** Download the new version once from the [Releases page](https://github.com/mr1garik/iActivator/releases/latest) — on Windows, the installer — and you can delete the old `iActivator.exe`. Your history and settings stay. The one-click update in v3.0 is turned off for safety (on macOS it could leave an app that doesn't start); from v3.0.1 on it works again.
- Before installing, the download is checked (size and checksum), so a cut-off download can't replace a working app. The previous version is kept in the data folder (`previous-version`) in case you need to go back.
- An update replaces only the app itself. Device history and settings live in a separate data folder and are never lost on update.

## Download & build
- **Just want the app?** From the [Releases page](https://github.com/mr1garik/iActivator/releases/latest): **Windows** — `iActivator-windows-setup.exe` (installer: Start menu shortcut, uninstall in Settings → Apps, one-click updates; no administrator rights needed) or `iActivator-windows-portable.zip` (unzip anywhere and run `iActivator.exe`; updated by hand). **macOS** — `iActivator-macos.zip`.
- **Mac:** `dist/iActivator.app` — move it to Applications. Built locally with `./build_mac.sh`.
- **Windows:** double-click `build_windows.bat` on a Windows machine (needs Python 3.12 from python.org; [Inno Setup 6](https://jrsoftware.org/isdl.php) for the installer). It makes `dist\iActivator-windows-setup.exe` and `dist\iActivator-windows-portable.zip`. You'll also need "Apple Devices" from the Microsoft Store or iTunes to talk to the iPhone.
- **Build both from GitHub:** upload the folder and run the **build** workflow on the Actions tab — GitHub builds the `.exe` and the Mac version and publishes a release.
- **Linux — AppImage (beta):** from the [Releases page](https://github.com/mr1garik/iActivator/releases/latest), download `iActivator-linux-x86_64.AppImage`, then `chmod +x iActivator-linux-x86_64.AppImage` and run it — no install, it bundles Python. It opens the interface in your **default browser** (the most reliable option across Linux desktops — Wayland, X11, VMs) and prints the local address in the terminal; leave that terminal open while you work and press `Ctrl+C` to quit. You still need `usbmuxd` installed and running so the iPhone is seen over USB (`sudo apt install usbmuxd`). This build is new and not yet widely tested; for a native window instead, use the run-from-source route below.
- **Linux (run from source):** the app also runs straight from source on any distro (GNOME, KDE, …) — the core uses [pymobiledevice3](https://github.com/doronz88/pymobiledevice3), which is Linux-native. You need `usbmuxd` running (so the iPhone is seen over USB), Python 3.10+, and a WebView backend — either the system **WebKitGTK** (`python3-gi` + `gir1.2-webkit2-4.1`) or **Qt** (`pip install pyqt6 pyqt6-webengine`). Quick start:
  ```bash
  # Debian/Ubuntu example (package names vary by distro)
  sudo apt install usbmuxd python3-gi gir1.2-webkit2-4.1 python3-venv git
  git clone https://github.com/mr1garik/iActivator.git && cd iActivator
  ./run-linux.sh          # creates a venv, installs deps, and launches
  ```
  `run-linux.sh` makes a `--system-site-packages` venv so the system WebKitGTK is visible. On Linux, Wi-Fi passwords use the Secret Service (or a local fallback file if it's unavailable).

The interface opens in its own window (WebKit on Mac, Edge WebView2 on Windows). On Windows the built-in browser runs more economically (lower RAM), the close button minimizes to the tray, and Settings → Startup has a "Launch with Windows" option. On macOS there are "Show window" and "Quit" items in the menu bar. The window fits the screen (no overflow at 125–150% scaling) and remembers its size and position.

**Verify your download (optional).** Each release has a `SHA256SUMS.txt`. Compare the hash of the file you downloaded against the one listed there — Windows: `certutil -hashfile iActivator-windows-setup.exe SHA256`; macOS: `shasum -a 256 iActivator-macos.zip`. If the hashes match, the file is exactly what the build produced.

## Important
- The supervisor key is stored in `%APPDATA%\iActivator` (Windows) or `~/Library/Application Support/iActivator` (Mac). If you lose it, the iPhone must be erased before applying settings again.
- If the iPhone already has a configuration from 3uTools or another computer, press "Erase device" first.
- The app does **not** bypass iCloud Activation Lock: it's for your own or already-reset devices.

## Is this "AI slop"?

Fair question — it's written with AI assistance, and then held to normal standards:

- **It's open source (MIT).** Every line is here to read, and you can build it yourself from source. Nothing is hidden and nothing is obfuscated.
- **It's tested.** The repo ships 200+ automated tests covering activation, device parsing across iPhone models and iOS versions, the PDF reports and the Windows driver logic; changes are reviewed and run before a release.
- **It's honest about what it can't do.** It does **not** bypass iCloud Activation Lock, MDM or supervision — a locked phone stays locked, and the app says so. It talks to the iPhone through Apple's own activation channel (the open-source [`pymobiledevice3`](https://github.com/doronz88/pymobiledevice3) library), the same way iTunes/Finder do.
- **No ads, no telemetry, no paid "unlock".** It sends nothing about you anywhere; if you ever sign in to clear your *own* iCloud lock, that goes straight to Apple.

If "AI slop" means a tool that promises magic and quietly phones home, this is the opposite. Read the code and decide for yourself.

## Related projects

🩺 **[iOS Panic Reader](https://github.com/mr1garik/ios-panic-reader)** — connect an iPhone over USB and it reads the panic/crash logs and tells you in plain words which part is faulty and what to do. A natural companion to iActivator (Windows & macOS, free).

🗄️ **[Vault](https://github.com/mr1garik/vault)** — back up an iPhone over USB like iTunes/Finder: full backups, encryption, dated copies, restore and browsing a backup with selective export of photos, contacts, notes and calendar, plus an Android → iPhone bridge (Windows & macOS, free).

⚡ **[iFlasher](https://github.com/mr1garik/iflasher)** — restore or update iPhone firmware over USB from a simple interface (free).

## License
MIT — free to use, modify and distribute. See [LICENSE](LICENSE).
