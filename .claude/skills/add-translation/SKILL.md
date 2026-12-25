---
name: add-translation
description: Add a new user-facing string to iActivator in all languages at once — the Russian source key plus EN/UK/PL/ES/DE translations — into iactivator/i18n.py, then verify. Use when adding or translating any new UI/message string.
---

# Add a translated string to all languages

Every user-facing string in iActivator is written in Russian in the code and wrapped
in `t("...")` (or `t("...", name=value)` for placeholders). The Russian text is the
**source key**; each language has a dict in `iactivator/i18n.py` keyed by that exact
Russian string:

- `EN` / `UK` / `PL` / `ES` / `DE` — dicts `dict[str, str]`, keyed by the Russian source.
- Russian itself needs **no** entry (it's the key).

## Inputs you need
1. The **exact** Russian source string, character-for-character as it is (or will be)
   passed to `t(...)` in the code — including punctuation, em dashes `—`, and any
   `{named}` placeholders.
2. Translations for **EN, UK, PL, ES, DE**. If the user gave only the Russian, translate
   it yourself into all five, keeping:
   - every `{named}` placeholder **identical** (same spelling, same braces) in all languages;
   - the honest framing — iActivator does **not** bypass iCloud Activation Lock / MDM;
   - Ukrainian quality (the author is in Ukraine); hryvnia is `₴`.
   - natural, app-appropriate tone, not literal word-for-word.

## How to insert (reliable anchors)
Each table opens with a unique line:
```
EN: dict[str, str] = {
UK: dict[str, str] = {
PL: dict[str, str] = {
ES: dict[str, str] = {
DE: dict[str, str] = {
```
Dict key order does not matter for lookup, so insert the new entry on the line **right
after** each table's opening `{`. Use the Edit tool once per table, e.g. for EN:

- old: `EN: dict[str, str] = {`
- new:
  ```
  EN: dict[str, str] = {
      "<RUSSIAN SOURCE>": "<ENGLISH>",
  ```
Repeat for UK/PL/ES/DE with that language's translation.

### Escaping (important)
- The file uses double-quoted Python strings. In both the key and the value, escape any
  literal `"` as `\"` and any backslash as `\\`.
- Keep `{` / `}` only where they are real `{named}` placeholders — they are not escaped.
- Do not alter whitespace inside the string; the key must match the `t(...)` argument byte-for-byte.

### Batch helper (optional, for several strings)
Write this to the scratchpad and feed it JSON `{russian: {en,uk,pl,es,de}}`:
```python
import json, re, io, sys
PATH = "iactivator/i18n.py"
pairs = json.load(open(sys.argv[1]))           # {ru: {"en":..,"uk":..,"pl":..,"es":..,"de":..}}
src = open(PATH, encoding="utf-8").read()
def esc(s): return s.replace("\\", "\\\\").replace('"', '\\"')
for lang in ("EN","UK","PL","ES","DE"):
    anchor = f"{lang}: dict[str, str] = {{\n"
    add = "".join(f'    "{esc(ru)}": "{esc(tr[lang.lower()])}",\n' for ru, tr in pairs.items())
    assert anchor in src, f"anchor not found for {lang}"
    src = src.replace(anchor, anchor + add, 1)
open(PATH, "w", encoding="utf-8").write(src)
print("inserted", len(pairs), "string(s) x5 languages")
```

## After inserting
1. Run the `i18n-check` skill — confirm all tables are still at equal key counts with
   `missing=0 extra=0`, and that your new key isn't flagged `UNTX` (value == Russian).
2. Run the `run-tests` skill — i18n has its own tests.
3. If the string is new in the code too, make sure the call site uses `t("<same Russian>")`.
4. If the **same** Russian is also shown in the page (`page.html` T_* tables — see the
   `add-ui-string` skill), use the identical translation in both. `i18n.py` is the source of truth,
   and the `Shared` test in `tests/test_i18n.py` fails on any mismatch (bar the `SHARED_MAY_DIFFER`
   allowlist).
