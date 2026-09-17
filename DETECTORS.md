# Known detector failures

`verify_detectors.py` exits **1** with **4 failures out of 77 checks** (73 pass,
68 fixtures, 54 idioms). Confirmed pre-existing: the same 4 fail identically in
the pre-move `11-632-634/idiom-analysis` tree, so they are detector bugs, not
fallout from repackaging.

All four are **false positives** — the detector fires where it should stay quiet.
That direction matters: a false positive inflates the legacy count, which
*understates* the adoption rate. Any figure involving these two idioms is
therefore conservative rather than optimistic, but it is still wrong.

## 1-2. `resource-management` — contextlib-managed handles

| fixture | why the detector is wrong |
|---|---|
| `closing(open())` | `contextlib.closing` takes ownership of the handle and closes it on exit. The handle IS managed. |
| `ExitStack.enter_context(open())` | `ExitStack` takes ownership identically. The handle IS managed. |

The detector appears to look for a bare `open()` call not directly inside a
`with` statement, and misses that a `contextlib` helper in the call chain
transfers ownership.

## 3-4. `timezone-aware-datetime` — unrelated method names

| fixture | why the detector is wrong |
|---|---|
| an unrelated `.now()` | matched on method name alone; the receiver is not `datetime`. |
| an unrelated `.fromtimestamp()` | same. |

The detector matches the attribute name without checking what it is called on,
so any object with a `.now()` method trips it.

## Fixing these

Both clusters need receiver-type awareness in `analyzers/static_ast.py`, which is
a change to the measurement itself — it will move the adoption numbers for those
two idioms. So it needs a fresh reference run and a note in the workbook's
`01_Limitations` sheet, not just a patch.

Until then `verify_detectors.py` runs `continue-on-error: true` in CI. Flip that
off in `.github/workflows/verify.yml` once these are green.
