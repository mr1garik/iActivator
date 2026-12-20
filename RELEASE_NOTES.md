# iActivator 3.1.2

A free, open-source desktop app (Windows & macOS) for activating and setting up iPhones over USB. It works through Apple's own servers — it does **not** bypass iCloud Activation Lock, MDM or supervision.

**Download**
- **Windows:** `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no install)
- **macOS:** `iActivator-macos.zip`

Already on 3.0.4 or later? The in-app update installs itself and keeps your history and settings — on Windows and macOS.

## 🛠 Fixed
- **macOS app launches on Sequoia again.** Builds from 3.0.6 to 3.1.1 could fail to launch on macOS Sequoia (15.x) and earlier — the app showed in the menu bar but never opened. The macOS build now uses a Python built for older macOS, so the app runs on Sequoia and down again, and it declares its minimum macOS version so a genuinely-too-old system shows the normal "requires a newer version of macOS" dialog instead of a silent hang. (Thanks to the detailed report in issue #13.)
- **Update area no longer goes blank.** On the About page, if the update check failed (a network blip or GitHub rate-limiting), the area could stay empty with no banner, error or Retry. It now always shows the result or a clear "couldn't check — Retry".
- **Steadier connection during batch work.** Activating many iPhones in a row could flood the log with "connection closed" errors while Apple's device service was busy swapping phones — even though the activations themselves succeeded. The app now retries a dropped connection instead of failing, and more expected states (phone locked with a passcode, "Trust" not tapped yet, connection dropped mid-read) show a calm hint with what to do instead of a red error.

## ✨ Improved
- **Device silhouette.** The info panel now shows a stylized line-art silhouette of the connected iPhone (by body generation, from the iPhone 5 up to the latest), matching light and dark themes. An unknown or newer model shows a plain outline — never a wrong guess.
- **More animation while a job runs.** A progress spine between the steps fills in green as each one completes, the current step is highlighted (not just a spinning icon), the status line and the "today" tally change with a soft transition instead of a jump, and a phone slides in when it connects. All of it is still turned off by Economy mode / Animation-off for weak PCs.

## Also new in 3.1
- **Device region** from the part-number code (e.g. `LL/A` → USA), now covering more countries and honest multi-country variations (e.g. the Nordic and Benelux bundles); shown as-is when the code is unknown.
- **SIM / eSIM** — whether the phone has one cellular line (SIM) or two (SIM + eSIM), read from its IMEI data, not guessed from the region.
- **Confirm before running (optional)** — a switch in Settings → Appearance to skip the "Check before running" dialog and start straight from the button.
- Theme switching fixed on dark-mode systems; reliable Windows Apple-driver repair with one-click "Restart as administrator"; steadier device detection; a clearer message when the iPhone isn't ready; and `SHA256SUMS.txt` so you can verify a download.
- From the 3.1.0 line: the iCloud owner sign-in is offered right away (still **not** a bypass), full Polish/Spanish/German, collapsible Settings, keyboard shortcuts, click-to-copy, a completion chime and smoother motion with full on/off control.

---

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
