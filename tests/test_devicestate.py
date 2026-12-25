"""Tests for the calm device-state hints. Run: python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp())
for _name in ("pymobiledevice3", "pymobiledevice3.usbmux", "pymobiledevice3.ca", "pymobiledevice3.exceptions",
              "pymobiledevice3.lockdown", "pymobiledevice3.services", "pymobiledevice3.services.diagnostics",
              "pymobiledevice3.services.mobile_activation", "pymobiledevice3.services.mobile_config",
              "cryptography", "cryptography.x509", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization"):
    sys.modules.setdefault(_name, MagicMock())

from iactivator import core, i18n  # noqa: E402


class DeviceStateHint(unittest.TestCase):
    def setUp(self):
        i18n.set_lang("ru")

    def test_restore_mode_is_recognised(self):
        e = Exception("Incorrect mode returned. Got: {'Type': 'com.apple.mobile.restored', "
                      "'HardwareModel': 'V64sAP'}")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("восстановлен", hint.lower())

    def test_prohibited_read_is_treated_as_not_paired(self):
        e = Exception("lockdownd does not allow reading this value.")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("довер", hint.lower())

    def test_explicit_not_paired(self):
        self.assertIsNotNone(core.device_state_hint(Exception("Device is not paired.")))

    def test_mdm_configuration_profile_is_recognised(self):
        # Issue #4: a supervised / MDM-managed iPhone refuses pairing with a new host.
        e = Exception("A configuration profile on the device prohibits this action.")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("организац", hint.lower())
        i18n.set_lang("en")
        self.assertIn("managed by an organization", core.device_state_hint(e))

    def test_dep_enrollment_is_recognised(self):
        # Issue #19: SetCloudConfiguration is rejected on a DEP-enrolled device with
        # MCCloudConfigErrorDomain code 33004. The device's own LocalizedDescription is in the
        # user's chosen device locale (here Ukrainian), so detect by the stable English text/domain.
        e = Exception("The device rejected the profile request: {'ErrorChain': [{'ErrorCode': 33004, "
                      "'ErrorDomain': 'MCCloudConfigErrorDomain', "
                      "'LocalizedDescription': 'Цей пристрій потрібно налагодити через Програму реєстрації пристроїв.', "
                      "'USEnglishDescription': 'This device must be configured using the Device Enrollment Program.'}], "
                      "'Status': 'Error'}")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("dep", hint.lower())
        self.assertIn("не обходит", hint.lower())  # honest: iActivator does not bypass it
        i18n.set_lang("en")
        en = core.device_state_hint(e)
        self.assertIn("Device Enrollment Program", en)
        self.assertIn("does not bypass", en.lower())

    def test_transient_usbmux_rejection_is_recognised(self):
        e = Exception("usbmuxd rejected the Connect request: {'MessageType': 'Result', 'Number': 3}")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("не готов", hint.lower())
        self.assertTrue(core._is_transient_usbmux(str(e)))

    def test_device_gone_is_recognised(self):
        # The iPhone was unplugged between being listed and the check running.
        e = Exception("Device not found: usbmux has no device matching udid 00008130-000E59411A0B803A")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertTrue(core._is_device_gone(str(e)))
        i18n.set_lang("en")
        self.assertIn("disconnected", core.device_state_hint(e).lower())

    def test_savepairrecord_rejection_is_recognised(self):
        # Issue #10: usbmuxd refuses to persist the pair record ("rejected the SavePairRecord request").
        e = Exception("usbmuxd rejected the SavePairRecord request")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertTrue(core._is_pair_save_rejection(str(e)))
        i18n.set_lang("en")
        self.assertIn("Trust This Computer", core.device_state_hint(e))

    def test_service_unavailable_is_recognised(self):
        # Issue #12: "The device does not offer the requested service" — some lockdown
        # services aren't offered until the iPhone is unlocked/trusted or activated.
        e = Exception("The device does not offer the requested service")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertTrue(core.is_service_unavailable(e))
        self.assertIn("сервис", hint.lower())
        i18n.set_lang("en")
        self.assertIn("Trust This Computer", core.device_state_hint(e))

    def test_connection_dropped_is_recognised(self):
        # usbmux drops the live connection mid-operation — an expected transient state.
        for msg in ("usbmuxd closed the connection.",
                    "Connection was terminated abruptly."):
            hint = core.device_state_hint(Exception(msg))
            self.assertIsNotNone(hint, msg)
            self.assertIn("отключ", hint.lower())
        self.assertTrue(core._is_connection_dropped("usbmuxd closed the connection."))

    def test_password_protected_is_recognised(self):
        e = Exception("Device is password protected. Please unlock and retry.")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("код-парол", hint.lower())
        i18n.set_lang("en")
        self.assertIn("passcode", core.device_state_hint(e).lower())

    def test_trust_pending_is_recognised(self):
        for msg in ("Waiting for the user to answer the Trust dialog on the device.",
                    "The user refused to trust this computer."):
            hint = core.device_state_hint(Exception(msg))
            self.assertIsNotNone(hint, msg)
            self.assertIn("довер", hint.lower())
        self.assertTrue(core._is_trust_pending("The user refused to trust this computer."))

    def test_pairing_record_not_recognised_is_treated_as_not_paired(self):
        e = Exception("The device does not recognize this computer's pairing record. Pair it again.")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("довер", hint.lower())

    def test_generatorexit_glitch_is_recognised(self):
        e = Exception("coroutine ignored GeneratorExit")
        hint = core.device_state_hint(e)
        self.assertIsNotNone(hint)
        self.assertIn("ещё раз", hint.lower())

    def test_real_error_gets_no_hint(self):
        self.assertIsNone(core.device_state_hint(Exception("totally unexpected failure")))
        self.assertFalse(core._is_transient_usbmux("totally unexpected failure"))
        self.assertFalse(core._is_pair_save_rejection("totally unexpected failure"))
        self.assertFalse(core._is_device_gone("totally unexpected failure"))
        self.assertFalse(core._is_connection_dropped("totally unexpected failure"))
        self.assertFalse(core._is_trust_pending("totally unexpected failure"))

    def test_hint_is_translated(self):
        i18n.set_lang("en")
        hint = core.device_state_hint(Exception("Device is not paired."))
        self.assertIn("Trust This Computer", hint)


class DropStreakEscalation(unittest.TestCase):
    """Repeated connection drops escalate from the calm hint to a specific cable/port tip."""
    def setUp(self):
        i18n.set_lang("ru")
        core._drop_streak = 0
        core._drops_total = 0

    def _drop(self):
        return core.device_state_hint(Exception("usbmuxd closed the connection."))

    def test_first_drops_stay_calm(self):
        self.assertNotIn("USB", self._drop())   # 1st
        self.assertNotIn("USB", self._drop())   # 2nd

    def test_third_drop_in_a_row_escalates(self):
        self._drop(); self._drop()
        hint = self._drop()                     # 3rd in a row
        self.assertIn("кабель", hint.lower())
        self.assertIn("usb", hint.lower())

    def test_success_resets_the_streak(self):
        self._drop(); self._drop()
        core._note_connection_ok()              # a connection succeeded
        self.assertNotIn("USB", self._drop())   # streak restarted at 1

    def test_escalation_is_translated(self):
        i18n.set_lang("en")
        self._drop(); self._drop()
        self.assertIn("usb problem", self._drop().lower())


class UsbConnectionCheck(unittest.TestCase):
    """The diagnostics report whether the USB link held this session."""
    def setUp(self):
        i18n.set_lang("ru")
        core._drops_total = 0

    def test_ok_when_no_drops(self):
        c = core._usb_connection_check()
        self.assertEqual(c["status"], "ok")
        self.assertIn("стабильно", c["detail"].lower())

    def test_warns_with_count_after_drops(self):
        core.device_state_hint(Exception("usbmuxd closed the connection."))
        core.device_state_hint(Exception("usbmuxd closed the connection."))
        c = core._usb_connection_check()
        self.assertEqual(c["status"], "warn")
        self.assertIn("2", c["detail"])
        self.assertIn("кабель", c["detail"].lower())

    def test_translated(self):
        core.device_state_hint(Exception("usbmuxd closed the connection."))
        i18n.set_lang("en")
        c = core._usb_connection_check()
        self.assertIn("USB connection", c["name"])


class SimKind(unittest.TestCase):
    def test_dual_when_second_imei_present(self):
        self.assertEqual(core.sim_kind({"InternationalMobileEquipmentIdentity": "35",
                                         "InternationalMobileEquipmentIdentity2": "35"}), "dual")

    def test_single_when_only_one_imei(self):
        self.assertEqual(core.sim_kind({"InternationalMobileEquipmentIdentity": "35"}), "single")

    def test_single_when_telephony_but_no_imei_yet(self):
        self.assertEqual(core.sim_kind({"TelephonyCapability": True}), "single")

    def test_none_without_cellular(self):
        self.assertIsNone(core.sim_kind({"TelephonyCapability": False}))
        self.assertIsNone(core.sim_kind({}))


class ConnectRetry(unittest.TestCase):
    """take() retries the transient usbmux rejection and eventually connects."""

    def _run(self, coro):
        import asyncio
        return asyncio.new_event_loop().run_until_complete(coro)

    async def _nosleep(self, *_a, **_k):
        return None

    def test_retries_transient_then_succeeds(self):
        from unittest.mock import patch
        calls = {"n": 0}

        async def flaky(**kw):
            calls["n"] += 1
            if calls["n"] < 3:  # fail twice, succeed on the third
                raise Exception("usbmuxd rejected the Connect request: {'MessageType': 'Result', 'Number': 3}")
            return "LOCKDOWN"

        conns = core._Connections()
        with patch.object(core, "_ensure_backend", lambda: None), \
             patch.object(core, "create_using_usbmux", flaky, create=True), \
             patch("asyncio.sleep", self._nosleep):
            result = self._run(conns.take("SER"))
        self.assertEqual(result, "LOCKDOWN")
        self.assertEqual(calls["n"], 3)

    def test_retries_savepairrecord_then_succeeds(self):
        from unittest.mock import patch
        calls = {"n": 0}

        async def flaky(**kw):
            calls["n"] += 1
            if calls["n"] < 3:  # fail twice, succeed on the third
                raise Exception("usbmuxd rejected the SavePairRecord request")
            return "LOCKDOWN"

        conns = core._Connections()
        with patch.object(core, "_ensure_backend", lambda: None), \
             patch.object(core, "create_using_usbmux", flaky, create=True), \
             patch("asyncio.sleep", self._nosleep):
            result = self._run(conns.take("SER"))
        self.assertEqual(result, "LOCKDOWN")
        self.assertEqual(calls["n"], 3)

    def test_retries_connection_dropped_then_succeeds(self):
        # Many phones plugged/unplugged in a row make usbmuxd churn and close connections
        # mid-handshake; the reconnect must be retried, not reported as an error.
        from unittest.mock import patch
        calls = {"n": 0}

        async def flaky(**kw):
            calls["n"] += 1
            if calls["n"] < 3:  # fail twice, succeed on the third
                raise Exception("usbmuxd closed the connection.")
            return "LOCKDOWN"

        conns = core._Connections()
        with patch.object(core, "_ensure_backend", lambda: None), \
             patch.object(core, "create_using_usbmux", flaky, create=True), \
             patch("asyncio.sleep", self._nosleep):
            result = self._run(conns.take("SER"))
        self.assertEqual(result, "LOCKDOWN")
        self.assertEqual(calls["n"], 3)

    def test_gives_up_and_raises_after_retries(self):
        from unittest.mock import patch

        async def always_fail(**kw):
            raise Exception("usbmuxd rejected the Connect request: {'MessageType': 'Result', 'Number': 3}")

        conns = core._Connections()
        with patch.object(core, "_ensure_backend", lambda: None), \
             patch.object(core, "create_using_usbmux", always_fail, create=True), \
             patch("asyncio.sleep", self._nosleep):
            with self.assertRaises(Exception):
                self._run(conns.take("SER"))


if __name__ == "__main__":
    unittest.main()
