---
name: add-ui-string
description: Add a new front-end UI string to iActivator's page.html in all languages at once — the Russian source plus EN/UK/PL/ES/DE entries in the JS T_* tables — then verify. Use for any text shown by page.html's JavaScript (wrapped in T("...")) or any static Russian label in the page's HTML. For back-end strings wrapped in t(...) in *.py, use add-translation instead.
---

# Add a translated string to the page (front-end)

iActivator has **two** separate translation systems. This skill is for the **front-end**
one in `iactivator/page.html`; for the back-end (`t(...)` in `*.py`) use **add-translation**.

In `page.html`, Russian is the **source**. Strings reach the user two ways, both backed by
the same JS tables:
- **Dynamic text** built in JavaScript is wrapped in `T("Русский текст")`. `T()` returns the
  Russian unchanged when the language is `ru`, otherwise looks the Russian up in the table
  for the current language (falling back to `T_EN`, then to the Russian itself).
- **Static Russian text** written directly in the HTML is swapped in place by
  `translateStatic()` / `applyLang()` using the **same** tables — so a static label **also**
  needs entries, keyed by its exact Russian text.

The five tables live in `page.html`:
```
const T_EN = {
const T_UK = {
const T_PL = {
const T_ES = {
const T_DE = {
```
Each is a JS object literal of `"<Russian source>": "<translation>",` pairs, indented **two
spaces**. Russian itself needs **no** entry (it is the key). Key order does not matter.

## Inputs you need
1. The **exact** Russian source string, character-for-character — same punctuation, em dashes
   `—`, and any emoji (`👋`, `🎉`, …) as in the `T("...")` call or the HTML.
2. Translations for **EN, UK, PL, ES, DE**. If only Russian was given, translate into all five:
   - keep any emoji and symbols identical;
   - keep the **honest** framing — iActivator does **not** bypass iCloud Activation Lock /
     MDM / supervision; never imply otherwise;
   - good Ukrainian (the author is in Ukraine); hryvnia is `₴`;
   - natural, app-appropriate tone, not word-for-word.

## How to insert (reliable anchors)
Insert the new pair on the line **right after** each table's opening line. With the Edit tool,
once per table, e.g. for EN:

- old: `const T_EN = {`
- new:
  ```
  const T_EN = {
    "<RUSSIAN SOURCE>": "<ENGLISH>",
  ```
Repeat for `T_UK` / `T_PL` / `T_ES` / `T_DE` with that language's translation (two-space indent).

### Escaping (important)
- These are **double-quoted JS strings**. In both key and value, escape any literal `"` as
  `\"` and any backslash as `\\`.
- Leave emoji and non-ASCII letters as-is (the file is UTF-8).
- Do not change whitespace inside the string: the key must match the `T(...)` argument (or the
  HTML text, trimmed) exactly.
- `T()` does **not** do placeholder formatting — any dynamic value is concatenated outside
  `T(...)` in the JS. So the table value has no `{name}` slots; translate the fixed text only.

### Batch helper (optional, for several strings)
Write this to the scratchpad and feed it JSON `{russian: {en,uk,pl,es,de}}`:
```python
import json, sys
PATH = "iactivator/page.html"
pairs = json.load(open(sys.argv[1]))           # {ru: {"en":..,"uk":..,"pl":..,"es":..,"de":..}}
src = open(PATH, encoding="utf-8").read()
def esc(s): return s.replace("\\", "\\\\").replace('"', '\\"')
for lang in ("EN", "UK", "PL", "ES", "DE"):
    anchor = f"const T_{lang} = {{\n"
    add = "".join(f'  "{esc(ru)}": "{esc(tr[lang.lower()])}",\n' for ru, tr in pairs.items())
    assert anchor in src, f"anchor not found for T_{lang}"
    src = src.replace(anchor, anchor + add, 1)
open(PATH, "w", encoding="utf-8").write(src)
print("inserted", len(pairs), "string(s) x5 languages")
```

## After inserting
1. Run the **i18n-check** skill (it also covers the front-end tables).
2. Run the **run-tests** skill. The relevant front-end subtests are in `tests/test_i18n.py`:
   - `test_every_T_call_has_an_entry` — every `T("…")` call with Cyrillic has a `T_EN` key;
   - `test_every_language_covers_english` — every `T_EN` key exists in all five tables.
   A new `T(...)` call without a matching entry, or a missing language, fails these.
3. If the string is new in the page too, make sure the call site wraps it in `T("<same Russian>")`,
   or that the static HTML carries that exact Russian text so `translateStatic()` can swap it.

## Shared strings (same Russian in i18n.py too)
If the Russian source is **also** translated in the back end (`iactivator/i18n.py`), the two layers
must agree: `i18n.py` is the source of truth. Use the **same** translation here as there, or the
`Shared` drift-guard in `tests/test_i18n.py` fails. The only sanctioned exceptions are listed in that
test's `SHARED_MAY_DIFFER` (e.g. a language's own name, shown as an endonym in the picker but
translated in a report) — add a key there only for a genuine reason, not to silence a mismatch.
