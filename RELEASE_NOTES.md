# iActivator 3.1.4

A free, open-source desktop app (Windows & macOS) for activating and setting up iPhones over USB. It works through Apple's own servers — it does **not** bypass iCloud Activation Lock, MDM or supervision.

**Download**
- **Windows:** `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no install)
- **macOS:** `iActivator-macos.zip`

Already on 3.0.4 or later? The in-app update installs itself and keeps your history and settings — on Windows and macOS.

## ✨ New
- **Activate from the tray / menu bar.** The Windows system tray and the macOS menu bar now have an **"Activate the connected iPhone"** item — plug a phone in and start activation without opening the window. It uses the settings you last had in the window; if several iPhones are connected, they're all queued. A quick notification tells you if nothing is connected.
- **Jump straight to iOS Panic Reader from Diagnostics.** When a device check finds panic (unexpected-restart) logs, Diagnostics now shows a one-click link to open the details in iOS Panic Reader — my companion app that explains, in plain words, which part is likely to blame.
- **A little helper robot.** A friendly robot mascot now lives on the Activation screen: it looks around while waiting for a phone, perks up when one connects, gets busy while a job runs, cheers on success and frowns on an error — a glanceable sign of what's going on. It's calm and stays out of the way, and goes completely still under Economy / Animation-off mode.

## ✨ Improved
- **A cleaner activation screen.** The connected-device panel now shows the iPhone silhouette in its own showcase card with an Apple-logo detail, the Find My / MDM / fault checks read as clear status chips, and fields highlight softly on hover.
- **Smoother, livelier motion.** Refined spring animations for the step progress, the status line and the phone sliding in when it connects, and switching sidebar tabs now dissolves softly in the direction you move — all still fully off under Economy mode / Animation-off for weaker PCs.
- **Crisper graphics.** Icons, the logo and the device silhouettes now render with geometric precision, so curves stay smooth even while they scale or animate — most noticeable in the window on older Windows machines.
- **Clearer help when the USB connection keeps dropping.** If the link to the iPhone (`usbmuxd closed the connection`) drops several times in a row, iActivator now gives a specific tip — try another cable and port, skip USB hubs and adapters — instead of repeating the same short hint. Diagnostics also shows a **USB connection** check that flags how often it dropped this session.
- **Smarter bug reports.** "Report a problem" now fills in the last error automatically, so a report carries the real problem even if you don't type anything.
- **Small interface refinements.** Thin scrollbars that match the theme, accent-tinted text selection, and a clear focus ring when you move around with the keyboard (Tab) — so the app is easier to use without a mouse. In a narrow window the toolbar buttons now wrap neatly onto their own row and the top step indicator stays compact, so nothing runs off the edge.
- **A consistent typeface.** The app now bundles the Inter font (works offline), so text looks the same crisp way on every Windows and Mac instead of varying with the system font — with tabular figures that keep numbers aligned in the Statistics and History tables, finer letter-spacing and a touch more breathing room between the sidebar tabs. Serial numbers and IMEIs now use a bundled monospace (JetBrains Mono) so every character lines up and a zero never looks like an O — identical on every Windows and Mac.

## 🐛 Fixed
- **A clear message for DEP-enrolled iPhones.** When a device is registered in Apple's Device Enrollment Program (it belongs to an organization), iOS refuses to skip the setup screens. Instead of a raw error and a stack trace, iActivator now explains plainly what's going on — honestly, it does **not** bypass DEP — and what the owner would need to do (release it in Apple Business/School Manager, then erase). Shown in your language, not the phone's.

Everything from 3.1.2 is included, including the fix that lets the macOS app launch on Sequoia (15.x) and earlier again.

---

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
