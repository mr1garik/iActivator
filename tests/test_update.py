"""Tests for the self-update safety checks. Run: python -m unittest discover tests"""
import base64
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp())
os.environ.setdefault("APPDATA", os.environ["HOME"])
# The updater itself needs none of the device libraries; stub them so the tests run anywhere.
for _name in ("pymobiledevice3", "pymobiledevice3.usbmux", "pymobiledevice3.ca", "pymobiledevice3.exceptions",
              "pymobiledevice3.lockdown", "pymobiledevice3.services", "pymobiledevice3.services.diagnostics",
              "pymobiledevice3.services.mobile_activation", "pymobiledevice3.services.mobile_config",
              "cryptography", "cryptography.x509", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization"):
    sys.modules.setdefault(_name, MagicMock())
for _exc in ("CloudConfigurationAlreadyPresentError", "MobileActivationException", "ProfileError"):
    setattr(sys.modules["pymobiledevice3.exceptions"], _exc, type(_exc, (Exception,), {}))

from iactivator import update  # noqa: E402

BIG = update.MIN_UPDATE_BYTES + 1024


class VerifyDownload(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def exe(self, body: bytes) -> Path:
        p = self.dir / update.ASSET_WINDOWS
        p.write_bytes(body)
        return p

    def zip(self, with_app=True, size=BIG) -> Path:
        p = self.dir / update.ASSET_MACOS
        with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
            z.writestr("iActivator.app/Contents/MacOS/iActivator" if with_app else "readme.txt", b"x" * size)
        return p

    def test_good_exe_passes(self):
        body = b"MZ" + b"\0" * BIG
        p = self.exe(body)
        update._verify_download(p, len(body), "sha256:" + hashlib.sha256(body).hexdigest())

    def test_no_size_or_digest_from_github_still_passes(self):
        update._verify_download(self.exe(b"MZ" + b"\0" * BIG), None, None)

    def test_truncated_download_is_refused(self):
        body = b"MZ" + b"\0" * BIG
        with self.assertRaises(update.UpdateError):
            update._verify_download(self.exe(body[: len(body) // 2]), len(body), None)

    def test_tiny_file_is_refused(self):
        with self.assertRaises(update.UpdateError):
            update._verify_download(self.exe(b"MZ<html>error</html>"), None, None)

    def test_wrong_checksum_is_refused(self):
        body = b"MZ" + b"\0" * BIG
        with self.assertRaises(update.UpdateError):
            update._verify_download(self.exe(body), len(body), "sha256:" + "0" * 64)

    def test_not_a_windows_program_is_refused(self):
        with self.assertRaises(update.UpdateError):
            update._verify_download(self.exe(b"PK" + b"\0" * BIG), None, None)

    def test_good_zip_passes(self):
        update._verify_download(self.zip(), None, None)

    def test_zip_without_app_is_refused(self):
        with self.assertRaises(update.UpdateError):
            update._verify_download(self.zip(with_app=False), None, None)

    def test_broken_zip_is_refused(self):
        p = self.zip()
        data = p.read_bytes()
        p.write_bytes(data[: len(data) - 4000])
        with self.assertRaises(update.UpdateError):
            update._verify_download(p, None, None)


class WindowsUpdate(unittest.TestCase):
    def test_installer_is_launched_directly_with_the_silent_flags(self):
        setup = Path("C:/Users/Ігор O'Neil/AppData/Local/Temp/iactivator-update-x/iActivator-windows-setup.exe")
        cmd = update.windows_update_command(setup)
        self.assertNotIn("powershell", cmd[0].lower())   # no PowerShell step to block or slow
        self.assertEqual(cmd[0], str(setup))             # the installer is run directly
        self.assertEqual(cmd[1:], ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG"])
        self.assertIn("Ігор O'Neil", cmd[0])             # the Cyrillic path is passed as one argument, unquoted

    def test_installed_or_portable(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        exe = d / "iActivator.exe"
        exe.write_bytes(b"MZ")
        self.assertFalse(update.installed_windows(exe))   # portable: updated by hand
        (d / "unins000.exe").write_bytes(b"MZ")
        self.assertTrue(update.installed_windows(exe))    # installed: silent update


class Versions(unittest.TestCase):
    def test_a_higher_version_is_newer(self):
        self.assertGreater(update._ver_tuple("3.1.0"), update._ver_tuple("3.0.9"))

    def test_a_build_bump_is_newer_than_the_plain_version(self):
        # An urgent fix ships under the same visible version with a fourth build
        # segment; the updater must see 3.0.7.1 as newer than 3.0.7.
        self.assertGreater(update._ver_tuple("3.0.7.1"), update._ver_tuple("3.0.7"))
        self.assertGreater(update._ver_tuple("3.0.7.2"), update._ver_tuple("3.0.7.1"))

    def test_trailing_zeros_do_not_look_like_a_new_build(self):
        # 3.0.7 and 3.0.7.0 are the same release packed with different padding.
        self.assertEqual(update._ver_tuple("3.0.7"), update._ver_tuple("3.0.7.0"))
        self.assertFalse(update._ver_tuple("3.0.7.0") > update._ver_tuple("3.0.7"))

    def test_v_prefix_is_ignored(self):
        self.assertEqual(update._ver_tuple("v3.0.7"), update._ver_tuple("3.0.7"))


class Urgent(unittest.TestCase):
    """check() flags a release urgent from a marker in its title or notes, but only
    when an update is actually available."""
    def setUp(self):
        self._orig = (update._cache, update._ver_tuple)
        update._cache = {}
        self.addCleanup(lambda: setattr(update, "_cache", self._orig[0]))

    def _check_with(self, name, body, latest="9.9.9"):
        import json, io
        payload = {"tag_name": "v" + latest, "name": name, "body": body, "html_url": "https://h", "assets": []}

        class _Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
            headers = {}
        orig = update.urllib.request.urlopen
        update.urllib.request.urlopen = lambda *a, **k: _Resp(json.dumps(payload).encode())
        self.addCleanup(lambda: setattr(update.urllib.request, "urlopen", orig))
        update._cache = {}
        return update.check(force=True)

    def test_marker_in_notes_marks_the_release_urgent(self):
        self.assertTrue(self._check_with("Fixes", "[urgent] Critical pairing fix").get("urgent"))

    def test_russian_marker_is_recognised(self):
        self.assertTrue(self._check_with("[срочно] Исправление", "").get("urgent"))

    def test_a_normal_release_is_not_urgent(self):
        self.assertFalse(self._check_with("Release 9.9.9", "Routine improvements").get("urgent"))

    def test_an_up_to_date_version_is_never_urgent(self):
        from iactivator import __version__
        self.assertFalse(self._check_with("[urgent]", "x", latest=__version__).get("urgent"))

    def test_release_notes_are_cleaned_for_the_banner(self):
        notes = self._check_with("Release", "## What's new\n[urgent]\n- **Fixed** pairing\n- Faster `start`").get("notes")
        self.assertIn("What's new", notes)
        self.assertIn("• Fixed pairing", notes)   # bullets kept, bold stripped
        self.assertNotIn("**", notes)
        self.assertNotIn("[urgent]", notes)        # marker removed from the shown text


class ErrorKind(unittest.TestCase):
    """A failed check is classified so the UI can say something true instead of always
    blaming the internet."""
    def test_github_rate_limit_is_recognised(self):
        import urllib.error
        self.assertEqual(update._error_kind(urllib.error.HTTPError("u", 403, "Forbidden", {}, None)), "rate_limited")
        self.assertEqual(update._error_kind(urllib.error.HTTPError("u", 429, "Too Many", {}, None)), "rate_limited")

    def test_tls_problems_are_recognised(self):
        import ssl, urllib.error
        self.assertEqual(update._error_kind(ssl.SSLError("bad")), "tls")
        self.assertEqual(update._error_kind(urllib.error.URLError(ssl.SSLError("bad"))), "tls")

    def test_no_connection_is_offline(self):
        import socket, urllib.error
        self.assertEqual(update._error_kind(urllib.error.URLError("refused")), "offline")
        self.assertEqual(update._error_kind(socket.timeout()), "offline")
        self.assertEqual(update._error_kind(socket.gaierror()), "offline")

    def test_check_reports_the_kind_on_failure(self):
        import urllib.error
        update._cache.clear()
        orig = update.urllib.request.urlopen
        update.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(
            urllib.error.HTTPError("u", 403, "Forbidden", {}, None))
        try:
            d = update.check(force=True)
        finally:
            update.urllib.request.urlopen = orig
            update._cache.clear()
        self.assertTrue(d["error"])
        self.assertEqual(d["error_kind"], "rate_limited")


class Banner(unittest.TestCase):
    def setUp(self):
        self._orig = (update.check, update.can_self_update)
        self.addCleanup(lambda: setattr(update, "check", self._orig[0]) or setattr(update, "can_self_update", self._orig[1]))
        update.can_self_update = lambda: True

    def test_release_without_our_file_offers_the_download_page(self):
        update.check = lambda force=False: {"available": True, "latest": "9.0", "page": update.RELEASES_PAGE}
        self.assertFalse(update.status()["can_install"])

    def test_release_with_our_file_installs_in_place(self):
        update.check = lambda force=False: {"available": True, "latest": "9.0", "download": "https://x/y"}
        self.assertTrue(update.status()["can_install"])

    def test_page_always_offers_the_download_page_when_an_update_fails(self):
        page = (ROOT / "iactivator" / "page.html").read_text(encoding="utf-8")
        fn = page[page.index("function updateFailed("):]
        fn = fn[:fn.index("\n}\n")]
        self.assertIn("/api/update/open", fn)
        self.assertEqual(page.count("alert(p.error)") + page.count("alert(res.error); return; }\n  pollUpdateProgress"), 0)


class Installer(unittest.TestCase):
    def setUp(self):
        self.iss = (ROOT / "installer" / "iActivator.iss").read_text(encoding="utf-8")

    def test_output_is_the_release_file_the_app_looks_for(self):
        self.assertIn(f"OutputBaseFilename={Path(update.ASSET_WINDOWS).stem}", self.iss)
        # Windows is built by the workflow; macOS is built locally (see build_mac.sh),
        # since GitHub's macOS runners are unavailable to this account.
        workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
        for name in (update.ASSET_WINDOWS, update.ASSET_WINDOWS_PORTABLE):
            self.assertIn(name, workflow)
        self.assertIn(update.ASSET_MACOS, (ROOT / "build_mac.sh").read_text(encoding="utf-8"))

    def test_installs_what_build_py_makes_for_the_current_user(self):
        self.assertIn(r'Source: "..\dist\iActivator\*"', self.iss)
        self.assertIn("PrivilegesRequired=lowest", self.iss)  # no administrator prompt for updates
        self.assertIn("AppId={{9B4A6E2C-3F1D-4C8E-A7B5-6D2E1F0C9A31}", self.iss)  # never change: links updates

    def test_restarts_the_app_after_a_silent_update(self):
        self.assertIn("Flags: nowait skipifnotsilent", self.iss)
        self.assertIn("Flags: nowait postinstall skipifsilent", self.iss)


@unittest.skipIf(sys.platform == "win32" or not shutil.which("bash"), "needs bash")
class MacHelper(unittest.TestCase):
    """Run the real helper script with stand-ins for the macOS-only tools."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="обновление тест "))  # spaces and Cyrillic on purpose
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        self.tool("ditto", 'cp -R "$1" "$2"')
        self.tool("xattr", "exit 0")
        self.tool("open", 'echo "$1" > "%s"' % (self.dir / "opened"))
        self.app = self.dir / "Programs" / "iActivator.app"
        self.new = self.dir / "extracted" / "iActivator.app"
        self.backup = self.dir / "data" / "previous-version" / "iActivator.app"
        for d, version in ((self.app, "old"), (self.new, "new")):
            d.mkdir(parents=True)
            (d / "version").write_text(version)
        self.backup.parent.mkdir(parents=True)
        self.helper = self.dir / "update.sh"
        self.helper.write_text(update._MAC_HELPER)

    def tool(self, name: str, body: str) -> None:
        p = self.bin / name
        p.write_text("#!/bin/bash\n" + body + "\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)

    def run_helper(self):
        env = dict(os.environ, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        subprocess.run(["bash", str(self.helper), "999999", str(self.new), str(self.app), str(self.backup)],
                       env=env, check=True, timeout=30)

    def test_update_replaces_app_and_keeps_previous_version(self):
        self.run_helper()
        self.assertEqual((self.app / "version").read_text(), "new")
        self.assertEqual((self.backup / "version").read_text(), "old")
        self.assertFalse(Path(str(self.app) + ".new").exists())
        self.assertEqual((self.dir / "opened").read_text().strip(), str(self.app))

    def test_failed_copy_leaves_the_old_app_working(self):
        self.tool("ditto", "exit 1")
        self.run_helper()
        self.assertEqual((self.app / "version").read_text(), "old")
        self.assertEqual((self.dir / "opened").read_text().strip(), str(self.app))

    def test_old_backup_is_replaced_by_the_latest_one(self):
        self.backup.mkdir()
        (self.backup / "version").write_text("ancient")
        self.run_helper()
        self.assertEqual((self.backup / "version").read_text(), "old")


class ReleaseNames(unittest.TestCase):
    def test_names_differ_from_the_ones_v3_0_looks_for(self):
        # v3.0's installer must never find these files (see update.ASSET_* comment).
        self.assertNotIn(update.ASSET_WINDOWS, ("iActivator.exe", "iActivator-mac.zip"))
        self.assertNotIn(update.ASSET_MACOS, ("iActivator.exe", "iActivator-mac.zip"))
        self.assertIn(update.ASSET_WINDOWS, (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8"))
        self.assertIn(update.ASSET_MACOS, (ROOT / "build_mac.sh").read_text(encoding="utf-8"))

    def test_asset_name_picks_the_linux_appimage(self):
        orig = update.sys.platform
        try:
            update.sys.platform = "linux"
            self.assertEqual(update._asset_name(), update.ASSET_LINUX)
            update.sys.platform = "win32"
            self.assertEqual(update._asset_name(), update.ASSET_WINDOWS)
        finally:
            update.sys.platform = orig
        # CI builds and attaches this asset, so the updater's name must match what's published.
        self.assertIn(update.ASSET_LINUX, (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8"))


@unittest.skipIf(sys.platform == "win32" or not shutil.which("zip") or not shutil.which("unzip"), "needs zip/unzip")
class ExtractedApp(unittest.TestCase):
    """The v3.0 bug: Python's zipfile drops the executable flag, so the updated app cannot start."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        app = self.dir / "src" / "iActivator.app"
        (app / "Contents" / "MacOS").mkdir(parents=True)
        main = app / "Contents" / "MacOS" / "iActivator"
        main.write_bytes(b"\xcf\xfa\xed\xfe")
        main.chmod(0o755)
        (app / "Contents" / "Frameworks").mkdir()
        os.symlink("../MacOS/iActivator", app / "Contents" / "Frameworks" / "link")
        self.zip = self.dir / update.ASSET_MACOS
        subprocess.run(["zip", "-qry", str(self.zip), "iActivator.app"], cwd=app.parent, check=True)

    def test_python_extraction_is_refused(self):
        out = self.dir / "py"
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(out)
        with self.assertRaises(update.UpdateError):
            update._check_extracted_app(out)

    def test_extraction_that_keeps_permissions_is_accepted(self):
        out = self.dir / "unz"
        subprocess.run(["unzip", "-q", str(self.zip), "-d", str(out)], check=True)  # keeps flags like ditto
        app = update._check_extracted_app(out)
        self.assertEqual(app.name, "iActivator.app")
        self.assertTrue((app / "Contents" / "Frameworks" / "link").is_symlink())

    def test_archive_without_app_is_refused(self):
        with self.assertRaises(update.UpdateError):
            update._check_extracted_app(self.dir / "empty-folder-does-not-exist")


class IflasherReady(unittest.TestCase):
    """The iFlasher cross-promo turns on only once iFlasher has a published release."""

    def setUp(self):
        update._cache.clear()
        self.addCleanup(update._cache.clear)

    def _status_cm(self, status):
        r = MagicMock(); r.status = status
        cm = MagicMock(); cm.__enter__.return_value = r; cm.__exit__.return_value = False
        return cm

    def _json_cm(self, payload):
        import json
        r = MagicMock(); r.read.return_value = json.dumps(payload).encode(); r.status = 200
        cm = MagicMock(); cm.__enter__.return_value = r; cm.__exit__.return_value = False
        return cm

    def test_published_release_is_ready(self):
        from unittest import mock
        with mock.patch.object(update.urllib.request, "urlopen", return_value=self._status_cm(200)):
            self.assertTrue(update._iflasher_ready())

    def test_no_release_yet_is_not_ready(self):
        import urllib.error
        from unittest import mock
        err = urllib.error.HTTPError(update._IFLASHER_API, 404, "Not Found", {}, None)
        with mock.patch.object(update.urllib.request, "urlopen", side_effect=err):
            self.assertFalse(update._iflasher_ready())

    def test_rate_limit_is_inconclusive(self):
        import urllib.error
        from unittest import mock
        err = urllib.error.HTTPError(update._IFLASHER_API, 403, "rate limited", {}, None)
        with mock.patch.object(update.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError):
                update._iflasher_ready()

    def test_check_enables_promo_when_ready(self):
        from unittest import mock
        payload = {"tag_name": "v0.0.1", "assets": [], "body": "", "html_url": "x", "name": ""}
        with mock.patch.object(update.urllib.request, "urlopen", return_value=self._json_cm(payload)), \
             mock.patch.object(update, "_iflasher_ready", return_value=True):
            info = update.check(force=True)
        self.assertEqual(info["iflasher"], update.IFLASHER_URL)

    def test_check_hides_promo_when_not_ready(self):
        from unittest import mock
        payload = {"tag_name": "v0.0.1", "assets": [], "body": "", "html_url": "x", "name": ""}
        with mock.patch.object(update.urllib.request, "urlopen", return_value=self._json_cm(payload)), \
             mock.patch.object(update, "_iflasher_ready", return_value=False):
            info = update.check(force=True)
        self.assertEqual(info["iflasher"], "")

    def test_check_keeps_promo_on_when_recheck_is_inconclusive(self):
        from unittest import mock
        update._cache.update({"iflasher": update.IFLASHER_URL})
        payload = {"tag_name": "v0.0.1", "assets": [], "body": "", "html_url": "x", "name": ""}
        with mock.patch.object(update.urllib.request, "urlopen", return_value=self._json_cm(payload)), \
             mock.patch.object(update, "_iflasher_ready", side_effect=Exception("boom")):
            info = update.check(force=True)
        self.assertEqual(info["iflasher"], update.IFLASHER_URL)


if __name__ == "__main__":
    unittest.main()
