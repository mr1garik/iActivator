# iActivator 3.1.7

A free, open-source desktop app (Windows, macOS & Linux) for activating and setting up iPhones and iPads over USB. It works through Apple's own servers — it does **not** bypass iCloud Activation Lock, MDM or supervision.

**Download**
- **Windows:** `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no install)
- **macOS (Apple Silicon):** `iActivator-macos.zip`
- **Linux (beta):** `iActivator-linux-x86_64.AppImage` — `chmod +x` it and run; opens its interface in your browser; needs `usbmuxd` installed

Already on 3.0.4 or later? The in-app update installs itself and keeps your history and settings — on Windows and macOS.

## ✨ New
- **iPad support.** When you connect an iPad (or iPod touch), the whole screen now says "iPad" instead of "iPhone" — the steps, buttons, status and messages all follow the connected device. With nothing connected the wording is simply "iPhone or iPad". Activation itself works the same way through Apple's servers.
- **New device artwork.** The device card now shows a cleaner front-view render that matches the connected model — every iPhone generation, plus iPads (home-button and modern bezel-less bodies).
- **Linux support (beta).** A packaged `iActivator-linux-x86_64.AppImage` now runs on Linux (x86_64) — download, make it executable, and run, no install needed. It opens its interface in your default browser (the most reliable option across Linux setups). Make sure `usbmuxd` is installed so the device is detected. (Running from source, with a native window, is still supported too; see the README.)

## ✨ Improved
- **A cleaner, roomier Activation screen.** When no phone is connected you now see a single focused card instead of a duplicated "connect your iPhone" message, so the compact window reads in full without scrolling. With a phone connected, the run-summary panel sizes to its content instead of stretching into a big empty box.
- **Size the Activation screen to taste.** It fills the full window width by default; a new **"Широкий экран активации"** switch in Settings turns that off for a narrower, centered layout. And you can now **drag the divider** between the device card and the run panel to make the card as wide or narrow as you like (double-click it to reset). Your layout is remembered.
- **A missing Wi-Fi password no longer stops activation.** Wi-Fi is optional — activation runs over the computer's internet — so if the selected network has no usable password, the app just skips setting Wi-Fi and activates anyway, with a calm note instead of a blocking red warning. (In Supervised mode, where Wi-Fi is required, it still asks you to fix the password first.)

## 🐛 Fixed
- **Wi-Fi passwords save again on macOS.** On some Macs the system keychain refused to store the password ("Can't store password on keychain… -67030"), so activation then failed with "password must be 8 to 63 characters" even when your password was correct. The app now keeps the password in a protected local file when the keychain won't take it, so your saved network works.
- **Low charge no longer blocks activation.** A phone at low battery (even 3%) can be activated again — the app shows the charge but doesn't stop you.
- **Language switching is more reliable.** Changing the interface language now takes effect immediately instead of waiting on a background save — fixing a case (reported on Linux) where the UI could stay on the previous language.
- **Device languages show by name.** When you read all languages from a device, the list now shows readable names (e.g. "Українська", "Español") instead of raw codes like `uk` or `es`, and they follow the interface language.

---

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
