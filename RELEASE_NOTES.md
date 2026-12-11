## iActivator 3.0.7

**Download:** Windows — `iActivator-windows-setup.exe` (installer, recommended) or `iActivator-windows-portable.zip` (no installation). macOS — `iActivator-macos.zip`.

If you are already on 3.0.4 or later, the in-app update installs itself and keeps your history and settings. On macOS the in-app update works as usual.

### What's new
- **Device Passport (PDF).** A new one-page passport for selling or handing over a phone, next to the usual PDF report. It leads with the two things a buyer checks first — whether the iPhone is **activated** and whether **Activation Lock (Find My)** is clear — then lists the identity (serial, IMEI/IMEI 2, model, iOS, modem), battery health and cycles, and the inspection verdict. A **QR code of the serial and IMEI** sits in the corner so a buyer can scan and verify the numbers, a large coloured verdict band (Pass / Pass with notes / Fail) shows the result at a glance, and there is a framed space for a photo of the device. As always, iActivator only reports what the phone shows — it does not bypass Activation Lock.
- **See what's new before you update.** The update banner now has a "What's new" section with the changes from the release, so you know what an update brings before installing it.
- **Urgent updates.** A release can be marked urgent; the update banner then turns red and recommends installing it right away.
- **Faster hotfixes.** An urgent fix can now ship under the same visible version with a build number (for example 3.0.7 → 3.0.7.1), so important fixes reach you without waiting for a full version change.
- **A small thank-you prompt.** After updating, a calm one-time banner invites you to star the project on GitHub — it genuinely helps. "Later" hides it until the next version, and it never nags.

### Fixes
- **Managed (MDM) iPhones now get a clear explanation.** A phone managed by an organisation (a configuration profile / supervised mode) blocks pairing with new computers, so it can't be activated or read over USB. Instead of a technical error, iActivator now says exactly that and what to do.
- **Clearer messages when the Apple driver repair can't run.** If repairing the Apple USB driver fails to start with administrator rights, or starts but is interrupted (for example by antivirus), you now get a plain hint about the cause and the next step instead of a raw error.
- **Fixed a rare crash when a device read was interrupted** (`coroutine ignored GeneratorExit`). Cancelling or disconnecting mid-read is now handled cleanly.
- **Calmer messages, fewer scary pop-ups.** On new iOS (for example iPhone 16 Pro on iOS 26) the Activation-Lock status can't be read over USB before activation; instead of a raw English error, the Find My check now shows a plain note to check it on the iPhone after activation. The brief "just plugged in" USB hiccup is also shown as a one-line hint rather than a red error toast.

iActivator activates and sets up iPhones through Apple's servers. It does not bypass iCloud Activation Lock.
