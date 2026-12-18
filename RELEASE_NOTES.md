## iActivator 3.1.1

**Download:** Windows — `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no installation). macOS — `iActivator-macos.zip`.

If you are already on 3.0.4 or later, the in-app update installs itself and keeps your history and settings. On macOS the in-app update works as usual.

### New in 3.1.1
- **Device region.** The info panel now shows the market the iPhone was made for, read from its part-number region code (e.g. `LL/A` → USA). Unknown codes are shown as-is, so nothing is guessed.
- **SIM / eSIM.** The info panel shows whether the phone has one cellular line (**SIM**) or two (**SIM + eSIM**). This is read from the phone's own IMEI data (a second IMEI exists only for an eSIM line), not guessed from the region.
- **Confirm before running (optional).** A new switch in Settings → Appearance lets you turn off the "Check before running" dialog, so pressing **Start** runs straight away. It's on by default.

### Fixed in 3.1.1
- **Theme switching on dark-mode systems** — Dark / Blue night / Mint / Graphite now each apply correctly (before, on a dark Windows only "Light" changed the background).
- **Apple-driver repair on Windows now works reliably** — a one-click **"Restart as administrator"**, and the repair runs directly when the app already has admin rights, instead of a prompt that could silently fail.
- **Steadier device detection** — the iPhone no longer flashes "No device" on a brief Apple-service hiccup (right after plugging in, or while a tool like 3uTools polls the same phone); if a device-grabbing tool is running, the app now tells you to close it.
- **Clearer message when the iPhone isn't ready** — the raw "The device does not offer the requested service" error is replaced with a calm hint to unlock the phone and tap "Trust This Computer" (and that some data only becomes available after activation).
- **Verifiable downloads** — each release includes a `SHA256SUMS.txt` covering the Windows and macOS files (see "Verify your download" in the README).

### What's new in 3.1.0
- **iCloud-locked iPhone: the owner sign-in is offered right away.** When activation runs into Activation Lock, a dialog now opens in the center of the screen with the two legitimate ways to clear it — sign in with the owner's Apple ID (and the two-factor code) right in the program, or choose "Unlock with Passcode?" on the iPhone itself and enter the device's old passcode (iOS 15.2+). Previously this sign-in was only reachable from the Diagnostics screen and was easy to miss, so a locked phone looked like a dead end. It still does **not** bypass Activation Lock — Apple checks the details; without the owner's Apple ID or the device passcode the iPhone cannot be activated.
  - A **"Check again"** button in that dialog re-reads the lock after the owner clears it elsewhere (on the phone or at icloud.com/find), so you don't have to restart activation to confirm.
  - **Clearer sign-in errors.** Wrong password, a missing/incorrect two-factor code or a locked Apple ID now show a plain explanation instead of a raw Apple error.
  - **Client memo (PDF).** A new "iCloud notice" document prints a short sheet for the customer explaining the lock and the only legitimate ways to clear it — handy when you hand a locked phone back. It never promises a bypass.
  - **Marked in History.** Devices that hit Activation Lock get an "iCloud-locked" badge in History, with a filter and a counter.
- **Full Polish, Spanish and German.** The whole program is now translated into Polish, Spanish and German — not only the interface, but also the generated PDF reports, the Device Passport, the intake/handover acts and warranty certificate, the TXT exports, notifications and the tray menu. Previously these came out mostly in English for those languages. The chosen language is now also remembered after a restart (and guessed from your system on first run).
- **Collapsible sections on the Settings page.** Each section (Appearance, Notifications & storage, Document details, QR labels, Startup, Apple driver, Settings transfer) can be folded by clicking its heading, so the parameters you don't need stay out of the way and the one you want is easy to find. Each section remembers whether it's open.
- **"Start" button on top (optional).** A new switch in Settings → Appearance moves the bar with the **Start** button and status to the top of the window, so you don't have to scroll down to reach it.
- **Faster, nicer to work with.**
  - **Keyboard shortcuts.** `Enter` / `F5` run the activation, `1`–`8` switch sections, `Esc` closes a dialog (power users also have `Ctrl+Enter` run, `Ctrl+D` diagnostics, `Ctrl+R` refresh, `Ctrl+U` check for updates).
  - **Click to copy.** Click a device's serial, IMEI or model to copy it, with a short confirmation.
  - **"Today" tally.** A small counter on the run bar shows how many devices you've activated today; click it to open History.
  - **Completion sound.** A pleasant chime plays when a job finishes — a rising tone on success, a low one on error. While the window is open it plays in-app; minimised to the tray you still get the system sound and notification. Controlled by the existing "sound & notification" switch.
- **More polish, with full control over motion.** Smoother transitions throughout, a launch animation, a gently pulsing logo and a short confetti burst on a successful activation. A new **"Animation"** switch in Settings → Appearance turns all of that off for a still interface (shadows and styling stay) — separate from **Economy mode**, which strips motion *and* shadows for weak PCs. Everything also honours the system "reduce motion" setting.

### Fixes in 3.1.0
- **Updates in one place, with honest messages.** The update check and install now live together on the About page. Instead of a misleading "no internet", you get the real reason — no connection, a secure-connection/date-and-time problem, or GitHub temporarily rate-limiting requests (often a VPN) — and a **"Retry"** button.

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
