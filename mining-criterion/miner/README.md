# miner/ — layer-1 code salvaged from the prototype

These five modules were `analyzers/` and `corpus_select.py` in SIM's first
pipeline. That pipeline is being replaced by `sim_miner/` (PR #1), which deletes
them — correctly, because most of it was detection, and detection is not this
layer.

**But five of the eleven deleted modules are layer 1, not detection.** They are
copied here rather than lost. The originals stay where they are; PR #1 removes
them, and this directory is the surviving home.

Everything here is stdlib-only — no imports from `taxonomy/`, `analyzers/` or
anything else PR #1 removes — so the copy needed no surgery.

| module | lines | what it does | state |
|---|---|---|---|
| `age_fairness.py` | 161 | **the eligibility core** — an idiom cannot be "not adopted" before it exists | ⚠ two known-wrong assumptions, below |
| `git_history.py` | 160 | author dates, blame, release-date loading | usable |
| `acquire.py` | 127 | clone and pin to a SHA | usable |
| `discover.py` | 154 | source-tree discovery, vendored/generated exclusion | usable |
| `corpus_select.py` | 296 | stage 1–2 gates and CLI plumbing | ⚠ scoring is superseded, below |

## What is known wrong, and why it is still worth keeping

### `age_fairness.py` — right idea, two stale assumptions

Its core is exactly what [`../criterion-v1.yaml`](../criterion-v1.yaml) calls
`elig.site_predates_idiom_policy`:

```
available_when_written = line_date >= python_release_date(idiom.pep)
```

Both corrections come from work done after this module was written:

1. **It cuts at the final release date. It should cut at the pre-release date.**
   Dyer (ICSE 2014) found *"All language features were used prior to their
   official release, indicating anticipation of such features."* The pre-release
   window is 7–13 months per version and has been growing — 217 days for 3.5,
   364 for 3.10. Cutting at the final release deletes every anticipation event
   the study exists to find. The dates are in
   [`../prerelease-dates.json`](../prerelease-dates.json).

2. **It treats the interpreter floor as a scalar. It is a step function.**
   `psf/requests` moved 3.3 → 3.4 → 3.5 → 3.6 → 3.7 → 3.8 → 3.9 → 3.10 across the
   study window, and the *declaring file* moved with it (`setup.py` →
   `pyproject.toml`). A scalar can only mean the floor at HEAD, which scores a
   2016 commit against a 2026 floor.

Neither is a reason to rewrite from scratch — the join, the exclusion logic and
the reporting split are all correct and tested.

### `corpus_select.py` — plumbing survives, scoring does not

It implements `S = α·S_coverage + β·S_popularity + γ·S_complexity`, the TypyBench
composite that [`../../docs/repo-selection.md`](../../docs/repo-selection.md) has
since dropped: the paper never publishes the weights or defines the terms, and
`S_coverage` is selection on the outcome for an adoption study.

Its 4× over-sampling exists only because the coverage term needed a clone and
could reorder the ranking. With the five-term score, **ranking needs no clone at
all**, so the over-sample has no remaining justification.

Keep: the hard gates, the GitHub search plumbing, the manifest writer, the CLI.
Replace: the scoring, with the five equally-weighted percentile terms.

## Not salvaged, deliberately

`analyzers/pep_coverage.py` looked like layer 1 and is not. Its buckets are keyed
on **detector** coverage — *"covered: an idiom in the taxonomy detects it"*,
*"residual: Final + Standards Track + within floor + unchecked"*. That answers
"what can our detectors see", which belongs to the detection layer, not to
selecting target repositories. Its one layer-1 idea — `out-of-range`, where a PEP
needs a Python newer than the project floor so its absence is correct rather than
a defect — is already carried by `age_fairness.py` and by
`eligibility` in [`../criterion-v1.yaml`](../criterion-v1.yaml).

PR #1 deletes it. That is the right outcome.

## Paths to repoint before use

- `git_history.load_release_dates(taxonomy_dir)` takes a directory — pass
  `../data/`, not `sim/taxonomy/`.

## Status

**Salvaged, not yet wired up.** Nothing here runs as part of the criterion yet —
`criterion-v1.yaml` is still a draft with `preregistered: null`. This directory
exists so that the working parts of layer 1 survive PR #1 and the corrections
above are recorded against the code they apply to, rather than being rediscovered.
