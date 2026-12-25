---
name: run-tests
description: Run the iActivator test suite (pytest + subtests) and report pass/fail honestly. Use before any commit, release build, or when the user asks to run or check the tests.
---

# Run the iActivator tests

The project uses `pytest` with the `unittest` subtest style. The suite is fast
(~7s) and covers core device-state hints, i18n, the bug reporter, URL opening and more.

## Steps

1. From the repo root, run:
   ```bash
   python -m pytest -q
   ```
2. Report the real result — the final line looks like
   `263 passed, 1 skipped, 2367 subtests passed`. If anything fails, show the
   failing test name and its assertion output; never say "tests pass" unless the
   run actually ended green.
3. To run one file or test while debugging:
   ```bash
   python -m pytest -q tests/test_devicestate.py
   python -m pytest -q tests/test_devicestate.py -k DropStreak
   ```

## Notes
- Tests stub the native libs (`pywebview`, `pystray`, `keyring`) — this container
  has no GUI, so never try to launch the real app from a test.
- New behaviour in `iactivator/core.py` or `iactivator/webui.py` should come with
  a test in `tests/`. New user-facing strings need matching i18n keys — run the
  `i18n-check` skill too.
