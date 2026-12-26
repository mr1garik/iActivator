# iActivator 3.1.6.2

A free, open-source desktop app (Windows & macOS) for activating and setting up iPhones over USB. It works through Apple's own servers — it does **not** bypass iCloud Activation Lock, MDM or supervision.

**Download**
- **Windows:** `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no install)
- **macOS:** `iActivator-macos.zip`

Already on 3.0.4 or later? The in-app update installs itself and keeps your history and settings — on Windows and macOS.

## ✨ Improved
- **A cleaner, roomier Activation screen.** When no phone is connected you now see a single focused card instead of a duplicated "connect your iPhone" message, so the compact window reads in full without scrolling. With a phone connected, the run-summary panel sizes to its content instead of stretching into a big empty box.
- **Size the Activation screen to taste.** It fills the full window width by default; a new **"Широкий экран активации"** switch in Settings turns that off for a narrower, centered layout. And you can now **drag the divider** between the device card and the run panel to make the card as wide or narrow as you like (double-click it to reset). Your layout is remembered.
- **Catch a Wi-Fi password problem before you start.** If the selected network has no saved password — or it can't be read from the system store — or the password is the wrong length, the screen now says so up front with a clear "fix this" hint, instead of letting the run fail partway through with a cryptic message.

## 🐛 Fixed
- **Wi-Fi passwords save again on macOS.** On some Macs the system keychain refused to store the password ("Can't store password on keychain… -67030"), so activation then failed with "password must be 8 to 63 characters" even when your password was correct. The app now keeps the password in a protected local file when the keychain won't take it, so your saved network works.
- **Low charge no longer blocks activation.** A phone at low battery (even 3%) can be activated again — the app shows the charge but doesn't stop you.

---

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
