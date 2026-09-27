# idiom-analysis

Static **and** dynamic audit of Python idiom adoption in a GitHub repo, scored per
PEP, exported to Excel.

It answers *"what is idiomatic here and what is not"* — not *"how many lint errors
are there"*. Every idiom is a **(modern form, legacy form)** pair, so the output is
an **adoption rate**, not a raw count: "1,126 f-strings" only means something next
to "12 `%`/`.format()` calls".

And it is **age-fair**. An idiom cannot be "not adopted" before it exists. `X | None`
(PEP 604) shipped 2021-10-04; a line written in March 2021 that says `Optional[str]`
had no alternative. Legacy lines that predate their idiom are excluded from the
age-fair denominator, so the tool does not fault a codebase for its own age.

## Run

```bash
python pipeline.py --repo stanfordnlp/dspy
python pipeline.py --repo psf/requests --ref v2.32.3
python pipeline.py --repo https://github.com/pallets/flask --skip-dynamic

python verify.py                    # structural / parity / integrity checks
python verify_detectors.py          # do the detectors themselves still work?
python verify_reference.py          # is the vendored release table complete and correctly built?
python refresh_reference_data.py    # re-vendor the PEP index + release dates
python refresh_reference_data.py --releases-only   # release dates only; leave the PEP index
```

`--repo` takes `owner/name`, a GitHub URL, or a path to an existing clone.
Output lands in `output/<owner>__<repo>@<sha7>/`.

| flag | effect |
|---|---|
| `--ref` | tag, branch or SHA (default: default branch) |
| `--trees` | override the discovered source dirs |
| `--skip-dynamic` | skip import-and-introspect (fully deterministic run) |
| `--skip-history` | skip git blame; disables age-fair scoring |
| `--refresh` | re-clone instead of reusing the cache |

## Stage order

```
 1  acquire      clone and PIN to a concrete SHA          <- reproducibility anchor
 2  discover     package, trees and Python floor FROM the repo
 3  reference    vendored PEP index + Python release dates
 4  static-ast   parse every file; instances with exact line spans
 5  static-ruff  ruff --isolated for idioms; ruff-as-configured for compliance
 6  merge        cross-detector dedupe
 7  history      git blame at the pinned SHA -> per-line dates
 8  age-fair     instances x line dates x PEP release dates
 9  dynamic      optional: import the package, introspect live objects
10  coverage     classify every PEP as covered / excluded / residual
11  report       raw JSON + formatted workbook
```

Stage 1 is what makes it reproducible — every later stage is keyed to the pinned
commit. Stage 7 is what makes it fair.

## Layout

```
pipeline.py                 ordered orchestrator + CLI
sheets.py                   stage output -> workbook sheets (incl. the limitations list)
verify.py                   checks EVERY workbook under output/, not just the newest
verify_detectors.py         contract tests for the detectors: verify.py checks the
                            output, this checks that the detectors are still right
verify_reference.py         contract checks for the vendored release table and its builder
refresh_reference_data.py   the only networked script; re-vendors reference data

analyzers/acquire.py        clone, resolve ref, pin SHA
analyzers/discover.py       package / trees / requires-python floor
analyzers/static_ast.py     AST visitor - exact spans, never fires inside strings
analyzers/static_ruff.py    ruff-backed detection, compliance, format drift
analyzers/git_history.py    blame at the pinned commit; snapshot->commit resolution
analyzers/age_fairness.py   availability join and dual scoring
analyzers/pep_coverage.py   deterministic PEP classification
analyzers/dynamic_probe.py  subprocess import + live-object introspection
report/workbook.py          generic formatted-xlsx writer

taxonomy/idioms.py          54 idioms: modern, legacy, bucket, static|dynamic
taxonomy/peps.py            PEP registry (titles/versions read from the index)
taxonomy/peps_index.json    738 PEPs, vendored from peps.python.org/api/peps.json
taxonomy/python_releases.json  release dates from the official schedule PEPs
```

## Reading the workbook

Start at **01_Limitations**. Each entry states whether it is *deterministic* —
several are explicitly human judgement, and say so.

Then **07_Idiom_Summary** sorted by `adoption_agefair_pct` ascending, and drill into
**06_Instances** filtered to the idiom you care about.

Three columns decide how a row reads:

- `paired = yes` — both sides detected; adoption is meaningful.
- `paired = no` — no legacy counterpart exists; a usage count only, adoption blank.
- `paired = legacy-only` — **only the legacy side is detectable**. Adoption is
  deliberately blank. **A blank cell is never 0%.**

That last case matters: ruff reports violations, never correct usages, so scoring a
ruff-only idiom naively would claim pathlib is never used when there are in fact
`Path()` call sites alongside the `os.path` ones.

Two adoption columns:

| column | denominator |
|---|---|
| `adoption_pct` | all legacy occurrences |
| `adoption_agefair_pct` | only legacy that *could* have been idiomatic |

The gap between them is itself a finding.

## Determinism

Everything except one stage is deterministic given the pinned SHA:

| stage | deterministic | note |
|---|---|---|
| acquire → coverage | yes | keyed to the pinned commit |
| history / age-fair | yes | blame is reproducible at a fixed SHA |
| **dynamic** | **no** | depends on which dependencies are installed |

Use `--skip-dynamic` for a fully deterministic run. Non-deterministic elements are
flagged in the Limitations sheet with a `deterministic` column rather than buried.

Two judgement calls are deliberately *not* automated, and are labelled as such:
the `residual-unchecked` PEP bucket, and whether a flagged legacy form is actually
a mistake.

## Reference data

PEP titles, versions and status come from `peps.python.org/api/peps.json`. Python
release dates come from `peps.python.org/api/python-releases.json`: each version's
`X.Y.0 final` stage, tagged `actual` or `expected`, so a scheduled release is never
mistaken for a shipped one. Every date is cross-checked against endoflife.date and
disagreements are recorded, never averaged. Both are vendored so analysis runs offline.

An earlier version scraped the *"Python X.Y Release Schedule"* PEP pages instead. It
silently missed PEP 361 (*"Python 2.6 and 3.0 Release Schedule"*) and the prose-dated
2.0–2.5 schedules, which left a third of all shipped Standards Track PEPs undated,
including every Python 3.0 PEP in the registry. `verify_reference.py` now fails if any
version the registry depends on has no date.

This is deliberate: an earlier hand-written registry had PEP 3119 at Python 2.6
(actually 3.0) and PEP 594 at 3.13 (actually 3.11) — the latter lands in the wrong
usability bucket entirely.

`usable_at_floor` reflects the repo's own `requires-python`. Anything newer than
the floor cannot be used unconditionally, so its **absence is correct, not a
defect** — zero `match`/`case` statements is legal-but-unused, not a finding.
