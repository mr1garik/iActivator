---
name: i18n-check
description: Check translation parity across all iActivator languages (EN/UK/PL/ES/DE vs the Russian source keys). Use after adding or changing any user-facing string, before a release, or when the user asks about translations.
---

# Check iActivator translations

All UI text lives in `iactivator/i18n.py`. The Russian string is the **source key**;
each language is a dict keyed by that exact Russian string:

- `LANGS = ("ru", "en", "uk", "pl", "es", "de")`
- `TABLES = {"en": EN, "uk": UK, "pl": PL, "es": ES, "de": DE}`
- `t(ru_string, **kw)` returns the translation for the active language.

When you add a user-facing string in the code, you must add the **same Russian key**
to all five tables (EN, UK, PL, ES, DE). This skill finds keys that are missing or
left untranslated (value identical to the Russian key, which usually means "not translated").

## Run the check

```bash
python - <<'PY'
from iactivator import i18n
base = set(i18n.EN)  # EN is the fullest table; treat its keys as the expected set
for name, tbl in i18n.TABLES.items():
    missing = base - set(tbl)
    extra   = set(tbl) - base
    untx    = [k for k, v in tbl.items() if v == k]  # value == Russian key = likely untranslated
    print(f"[{name}] keys={len(tbl)} missing={len(missing)} extra={len(extra)} untranslated~={len(untx)}")
    for k in list(missing)[:10]:
        print("   MISSING:", k[:80])
    for k in untx[:10]:
        print("   UNTX   :", k[:80])
PY
```

## Fixing
- Add any `MISSING` key to that language's dict with a real translation.
- `UNTX` means the value equals the Russian source — translate it properly
  (for a short proper noun that is the same in every language, that can be fine).
- Keep `{named}` placeholders identical across languages — they are filled at call time.
- The user is in Ukraine; Ukrainian (`uk`) quality matters. Currency is the hryvnia (₴).
- After fixing, run the `run-tests` skill — i18n has its own tests.
