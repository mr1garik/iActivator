## iActivator 3.0.6

**Download:** Windows — `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no installation). macOS — `iActivator-macos.zip`.

### ⚠️ Windows: if you are still on 3.0.3 or older, install this by hand once
The stuck-on-"Installing…" update was fixed in 3.0.4. If you are already on 3.0.4 or later, the in-app update installs itself. If you are on 3.0.3 or older, the update that brings you up still uses the old updater and can stall, so **close the app, download `iActivator-windows-setup.exe` and run it once.** Your history and settings are kept. On macOS the in-app update works as usual.

### What's new
- **Opens faster on Windows.** The heavy device library now loads in the background instead of before the window, so the program's window appears right away; the first device read loads it just-in-time.
- **New "Economy mode" for weak or old PCs.** Settings → Appearance has a switch that turns off all animations, shadows and smooth transitions and reads the journal less often, so the interface stays responsive on low-end machines (for example a 2nd-generation Core i5). On a weak PC it switches itself on the first time, and your own choice is always remembered afterwards.
- **No wasted CPU while minimised.** When the window is hidden in the tray, iActivator now stops scanning USB and refreshing in the background, and picks up again the moment you bring it back — so a shop can leave it open all day without it loading an old PC.
- **Lighter start and lighter idle.** The History and Statistics pages now build only when you open them (their counters still appear right away), so the first screen is ready sooner on a slow machine. In economy mode the USB scan also runs a little less often (every 6.5 s instead of 3 s) — a connected iPhone still shows up within a couple of seconds.
- **Graphics acceleration switch (Windows).** Settings → Appearance lets you hand the drawing to the graphics chip instead of the CPU. By default the CPU draws everything (safe on old Intel drivers); if the picture stutters, turning this on can offload the CPU, and if it ever shows glitches you turn it back off. Takes effect after a restart.
- **Clear messages instead of error dumps for two normal states.** An iPhone **in recovery mode or still booting**, and an iPhone **not yet trusted** ("Trust This Computer" not tapped), used to show a long technical error. Now they show a calm, plain hint that tells you what to do, and reading a not-yet-trusted iPhone no longer fails outright.
- **Fixed a rare history glitch.** Opening the History page at the exact moment a phone was being read could occasionally fail to refresh; the list now always loads.
- **No more duplicate copies in the tray.** Launching iActivator again while it was minimized to the tray (a shortcut, autostart, or a double click) used to start another copy and add another tray icon. Now the running window simply comes back to the front.
- **More reliable activation on Windows.** When the first activation attempt fails for a transient reason (the Apple USB service or the device not ready yet, a blip mid-handshake), the app now reconnects and retries automatically instead of failing, so iPhones activate on the first go more often. Activation Lock and other clear problems are reported at once, not retried.
- **Errors are surfaced automatically.** On any error a small notice appears with a one-tap button to open the report (device numbers hidden), so a problem can be sent without hunting for the button.
- **A fresh, hand-crafted look with subtle motion.** New warm colour identity in light and dark, a monospaced font for serial numbers, IMEIs and capacities, a cleaner device panel, and gentle touches throughout — a battery-health ring, device details that fade in on connect, a drawn check on each finished step and a short "done" flourish, smooth page transitions, loading placeholders and animated charts. All of it respects the system "reduce motion" setting.

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
