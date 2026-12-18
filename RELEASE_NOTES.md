# iActivator 3.1.1

A free, open-source desktop app (Windows & macOS) for activating and setting up iPhones over USB. It works through Apple's own servers — it does **not** bypass iCloud Activation Lock, MDM or supervision.

**Download**
- **Windows:** `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no install)
- **macOS:** `iActivator-macos.zip`

Already on 3.0.4 or later? The in-app update installs itself and keeps your history and settings — on Windows and macOS.

> **Known issue (macOS):** builds from 3.0.6 onward (this one included) may not launch on macOS Sequoia (15.x) or earlier — the app shows in the menu bar but never opens. It's a build-time library mismatch, not the app itself. A Sequoia-compatible macOS build is coming in the next release. If you're on Sequoia, stay on 3.0.5 for now. Windows is unaffected. (See issue #13.)

## ✨ New
- **Device region.** The info panel shows which market the iPhone was made for, read from its part-number code (e.g. `LL/A` → USA). Unknown codes are shown as-is — nothing is guessed.
- **SIM / eSIM.** It shows whether the phone has one cellular line (**SIM**) or two (**SIM + eSIM**), read from the phone's own IMEI data (a second IMEI exists only for an eSIM line) — not guessed from the region.
- **Confirm before running (optional).** A new switch in **Settings → Appearance** lets you turn off the "Check before running" dialog, so pressing **Start** runs straight away. On by default.

## 🛠 Fixed
- **Theme switching on dark-mode systems.** Dark / Blue night / Mint / Graphite each apply correctly now — before, on a dark Windows, only "Light" changed the background.
- **Reliable Apple-driver repair on Windows.** One-click **"Restart as administrator"**, and when the app already has admin rights the repair runs directly instead of a second prompt that could silently fail.
- **Steadier device detection.** The iPhone no longer flashes "No device" on a brief Apple-service hiccup (right after plugging in, or while another tool such as 3uTools polls the same phone) — and if a device-grabbing tool is running, the app now tells you to close it.
- **Clearer message when the iPhone isn't ready.** The raw "The device does not offer the requested service" error is replaced with a calm hint: unlock the phone and tap "Trust This Computer" (and note that some data only becomes available after activation).
- **Verifiable downloads.** Every release ships a `SHA256SUMS.txt` covering the Windows and macOS files, so you can confirm a download wasn't tampered with (see "Verify your download" in the README).

## Also in the 3.1 line
- iCloud-locked iPhone: the owner sign-in (Apple ID + 2FA, or "Unlock with Passcode?" on the device) is offered right away, with a "Check again" button and plain-language errors. It still does **not** bypass Activation Lock — Apple checks the details.
- Full Polish, Spanish and German — interface, PDF reports, Device Passport, intake/handover acts, warranty certificate, TXT exports, notifications and tray. The chosen language is remembered across restarts.
- Collapsible Settings sections, an optional "Start button on top", keyboard shortcuts, click-to-copy for serial/IMEI/model, a "today" tally, a completion chime, and smoother motion with full on/off control.

---

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
