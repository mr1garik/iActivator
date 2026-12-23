---
name: release
description: Cut an iActivator release — bump the version, update release notes, run tests, push to main, trigger the CI build, and hand the draft release to the user to publish. Use when the user asks to release, ship, build, or cut a new version.
---

# Release iActivator

iActivator ships a Windows + macOS desktop build via GitHub Actions. CI produces a
**draft** GitHub Release with the installers; a human publishes it. Follow these steps.

## 1. Bump the version
- Single source of truth: `iactivator/__init__.py` → `__version__ = "X.Y.Z"`.
- Never reuse a version that was already published. If a draft for the next number
  already exists, fold new work into it rather than making another number.

## 2. Update the release notes
- `RELEASE_NOTES.md` is the **body** of the GitHub Release (CI passes it as `body_path`).
- First line must be `# iActivator X.Y.Z` matching the version.
- Group changes under `## ✨ New` / `## ✨ Improved`. Write for end users, in plain language.
- **Honesty rule (hard):** iActivator activates/sets up iPhones through Apple's own
  servers. It does **not** bypass iCloud Activation Lock, MDM or supervision. Never
  write or imply otherwise anywhere.

## 3. Test
- Run the `run-tests` skill. Do not proceed on a red suite.
- If UI changed, use `ui-preview` to eyeball the screens; if strings changed, run `i18n-check`.

## 4. Commit & push to main
- Commit on `main` (if you're not on it, branch per the repo's rules, but this project
  releases from `main`). Follow the session's commit-attribution guidance if any is given.
- Push with a retry loop (the remote occasionally blips, and prints a harmless
  `remote: This repository moved...` notice that does **not** mean failure):
  ```bash
  for i in 1 2 3 4; do git push origin main && break || sleep $((i*3)); done
  ```

## 5. Trigger the build
- **Do not push a git tag** — pushing tags is blocked for automated sessions. Trigger
  the workflow directly instead:
  ```bash
  gh workflow run build.yml --ref main
  sleep 6 && gh run list --workflow=build.yml --limit 1   # grab the run id
  ```
- The workflow (`.github/workflows/build.yml`) runs `build-windows`, `build-macos`,
  then `release` (derives the version from `__init__.py`, creates/updates a **draft**
  release tagged `vX.Y.Z` with `RELEASE_NOTES.md` as the body and the installers attached).

## 6. Watch it, and nurse the macOS runner
```bash
gh run watch <run-id> --exit-status --interval 45
```
- **Known flake:** the `build-macos` job sometimes gets cancelled at ~15m01s with 0 steps
  — that's a GitHub runner shortage, not our code. Re-run just the failed job until a
  runner picks it up:
  ```bash
  gh run rerun <run-id> --failed
  ```
- `build-windows` and `release` are reliable.

## 7. Hand off publishing (the part a session CANNOT do)
- **Publishing / editing / deleting releases returns HTTP 403** for this session type.
  You cannot flip the draft to published, and you cannot push the `vX.Y.Z` tag. Do **not**
  keep retrying — tell the user and give exact manual steps:
  1. Open **Releases** on GitHub.
  2. Edit the top **iActivator vX.Y.Z** draft.
  3. Confirm the tag is `vX.Y.Z` and the 4 assets are attached
     (`...-windows-setup.exe`, `...-windows-portable.zip`, `...-macos.zip`, `SHA256SUMS.txt`).
  4. Tick **Set as the latest release** → **Publish release**.
- The in-app auto-updater picks up the new version for users on 3.0.4+ once it's the
  latest published release.

## Gotchas
- GitHub **GraphQL is blocked** (`gh issue list` fails) — use REST:
  `gh api repos/mr1garik/iActivator/...`.
- Don't post issue comments or close issues without the user's explicit go-ahead.
- Don't create a PR unless asked; this project commits to `main`.
- Clean up stale drafts only when the user confirms.
