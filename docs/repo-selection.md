# Repo selection methodology

SIM audits one repository at a time. Any claim about *Python* rather than about
*this repo* needs a corpus, and a corpus needs a defensible selection rule —
otherwise the finding is "the idioms are adopted in the repos we happened to
pick".

**This document is the rationale. The executable spec is
[`../mining-criterion/criterion-v1.yaml`](../mining-criterion/criterion-v1.yaml)** —
a run reads that file and nothing else. Where the two disagree, the YAML wins and
this document is stale.

## What changed, and why

The first version of this document adopted TypyBench's composite:

```text
S(repo) = α · S_coverage + β · S_popularity + γ · S_complexity
```

on the reasoning that it was the only peer-reviewed scheme doing precisely this
job — selecting Python repositories for a typing benchmark — and that borrowing a
published structure beats inventing one.

That reasoning was right in general and wrong about this paper. The audit in
[`../../reproductions/typybench-icml2025/AUDIT.md`](../../reproductions/typybench-icml2025/AUDIT.md)
found the criterion **describable but not reproducible**: α, β and γ are never
published, none of the three terms is ever defined, the candidate pool has no
snapshot date (and GitHub trending is a rolling list, so it cannot be
reconstructed afterwards at all), and nothing is commit-pinned.

So the formula looked like rigour while carrying no information. Every number in
it would have been ours, and we would have been borrowing the *appearance* of
precedent.

Two further problems with inheriting it:

**Gate-then-rank is not TypyBench's idea.** It is the sound part of the structure
and it long predates them — reaper does it, and the staging below justifies it
from cost alone.

**`S_coverage` is the trap.** TypyBench defines it as the percentage of typed
functions. For *type inference* that is a defensible ground-truth requirement. For
*idiom adoption* it is selection on the outcome, and the section below exists
entirely to make a borrowed term safe. The term is now gone, which is a better
answer than defending it.

**What we do still take from TypyBench** is the one thing the audit found worth
copying outright: splitting the test set by repository creation date so
contamination is **measured rather than asserted**.

## The five terms

Each is converted to a percentile rank in [0, 1] and averaged with **equal
weights**, stated rather than tuned. Every term depends only on whether the repo
gives an idiom a *chance* to appear — never on whether it did.

| term | measure | shape | why |
|---|---|---|---|
| popularity | `log10(1 + stars)` | monotonic | stars span four orders of magnitude; raw values let a handful of mega-repos saturate the term |
| activity | `log10(1 + commits)` | monotonic | separates "big and busy" from "big and dead", which are identical on stars |
| collaboration | `log10(1 + committers)` | monotonic | Dyer (ICSE 2014) reports adoption per committer, not only per project and per file |
| size | `py_files` | **target band** | peaks at the median and falls off at both tails |
| longevity | first → last commit | monotonic | a long history is what makes a temporal claim possible at all |

`size` is a band, not a monotonic term, for a measured reason: `pydantic/pydantic`
is 460,642 KB against `psf/requests` at 13,632 KB — roughly 35×. Under a monotonic
size term, a corpus-level "adoption rate" would be pydantic's rate wearing a
trenchcoat. The band keeps it in the corpus without letting it speak for everyone.

```text
S_size = 1 - | percentile_rank(py_files) - 0.5 | · 2
```

If you genuinely want the largest repos, say so and use a monotone term — but then
report the per-repo weight in every aggregate.

## Selecting on the denominator, never the numerator

SIM reports an **adoption rate**: modern sites over (modern + legacy) sites. The
selection score must depend only on the **denominator** — whether the repo has
opportunities at all — and never on the **numerator**.

Score a repo higher because it *already uses* the modern form and the corpus is
guaranteed to show high adoption. That is not a finding about Python; it is the
selection rule reflected back. It would produce exactly the result the project's
thesis predicts, for entirely the wrong reason, and it would be invisible in the
output.

Concretely:

| | legitimate | circular |
|---|---|---|
| count of sites where the idiom *could* apply (modern + legacy) | ✅ | |
| count of *modern* sites only | | ❌ |
| adoption percentage | | ❌ |
| age-fair denominator size | ✅ | |
| **fraction of annotations already using the modern form** | | ❌ |

All five terms above are on the left-hand column by construction, which is the
main practical gain from dropping `S_coverage`: the rule is now safe by design
rather than safe by argument. Assert it in code anyway, rather than trusting the
comment.

## Confounds to record

**Popularity correlates with age, and age drives idiom adoption.** A 2012 project
has more legacy code than a 2023 one, and also more time to accumulate stars. So
the popularity term does not merely weight influence — it smuggles in an age bias
that pushes measured adoption *down*.

Measured on the live frame: of 22,885 Python repos with ≥500 stars, only **2,773
(12%) existed before PEP 484 shipped in 2015**, while 5,580 were created in
2024–2026. Sample size therefore differs enormously by idiom, and a single
corpus-wide number hides that.

SIM's age-fairness already handles this *within* a repo, by excluding legacy lines
that predate their own idiom. It does **not** handle it *across* a corpus. Two
mitigations, and they compose:

1. Record `first_commit_date` per repo and **stratify by cohort** rather than
   pooling. Report adoption per era.
2. Report both `adoption_pct` and `adoption_agefair_pct` at corpus level. The gap
   between them is itself the finding, exactly as it is per-repo.

Age is a **covariate to stratify on, never a filter**: a young repository yields
zero eligible rows for an old idiom without being selected against.

**Python floor is a hard gate, not a score term** — and it is a *step function*,
not a scalar. `psf/requests` moved 3.3 → 3.4 → 3.5 → 3.6 → 3.7 → 3.8 → 3.9 → 3.10
across the study window. A PEP newer than the repo's floor *at that commit* cannot
be used unconditionally, so its absence is correct rather than a defect. Evaluate
the floor at commit time; judging a 2016 commit against a 2026 floor marks
thousands of files eligible for idioms that did not exist when they were written.

**Vendored and generated code inflates everything.** Vendored dependencies (the
RIdiom corpus is full of `.../vendored/requests/...`) and generated protobuf stubs
are somebody else's idiom choices. Exclude them at discovery, and record how many
files were excluded.

## Why not just take the top N by stars

That is the default in most empirical-SE papers, and it has three failures this
scheme avoids: it selects for age (understating adoption), it selects for size (a
few repos dominate), and it says nothing about whether the repo exercises the
idioms under study.

reaper measured the star gate directly against 200 hand-labelled repositories:
**≥10 stars gives 96% precision but 27% recall**; at ≥50 it is 100% / 11%. A star
threshold is a precision instrument that discards most real projects. That is an
acceptable trade when stated as one — and it is why the five-term score exists
rather than a single sort.

## Staging

All five terms come from metadata and commit history. **None needs a clone**,
which is the second practical gain from dropping `S_coverage` — the old staging
required a full SIM run on every candidate before the ranking could be computed at
all.

| stage | cost per repo | inputs | keeps |
|---|---|---|---|
| 1. frame | one query | language, stars, fork | the candidate pool, with its snapshot date |
| 2. hard gates | 1 API call | committers, file count, licence, packaging manifest, non-software | hard gates only |
| 3. rank | 0 | all five terms | the corpus |
| 4. acquire | minutes, ~10–200 MB | full-history clone, pinned SHA | what gets analysed |

Every stage's decisions go in a corpus manifest — repo, pinned SHA, all five
sub-scores, and the stage at which anything was dropped. A corpus without pinned
SHAs is not reproducible: SIM's own reference run moved from `5460f46` to
`dae7ef6` in three weeks.

## Hard gates, applied before any scoring

Cheap, and they remove candidates no weighting should rescue:

- Python is the primary language, and there is importable Python (not just
  notebooks or config)
- **an installable packaging manifest at the repo root** — see below
- a `requires-python` or equivalent floor can be determined — without it, age-fair
  scoring is unavailable and the repo produces a weaker row
- not a fork, not a mirror, not a monorepo of unrelated projects
- an OSI licence, so the corpus is redistributable
- parses under the analysis interpreter: a repo whose files raise `SyntaxError`
  cannot be AST-analysed, and a partial parse silently undercounts

Archived repositories are **kept**, deliberately. A temporal study wants finished
history; excluding them biases the corpus toward survivors.

## The non-library problem

The first live run of `corpus_select.py` against `language:python stars:>2000`
returned this top of ranking:

```text
TheAlgorithms/Python            0.967
github/spec-kit                 0.850
public-apis/public-apis         0.767
Shubhamsaboo/awesome-llm-apps   0.500
swisskyrepo/PayloadsAllTheThings 0.500
```

Most are **not libraries**. `public-apis` and `awesome-llm-apps` are curated
markdown lists; `TheAlgorithms/Python` is a teaching collection of standalone
scripts; `PayloadsAllTheThings` is a security cheat-sheet. None represents the
engineering practice the study is about, and `TheAlgorithms` would actively
distort results: thousands of small self-contained functions with no shared
conventions and no dependency graph.

The starkest case found since: **`vinta/awesome-python` has 323,501 stars**, is
not a fork, and GitHub reports its primary language as Python — yet it contains
**9 `.py` files** (all building the list's own website) against **88 markdown
files**. On stars alone it would rank first in the entire corpus.

**The missing gate is "is this an installable Python package".** Require a
packaging manifest — `pyproject.toml`, `setup.py` or `setup.cfg` — at the repo
root. That single check removes every repo named above, and it is the same
artifact the `requires-python` gate already needs, so it costs one API call per
candidate rather than a clone. A `≥30 .py files` gate catches `awesome-python`
independently.

## Status

**Not implemented.** This document is the rationale; the executable spec is
[`../mining-criterion/criterion-v1.yaml`](../mining-criterion/criterion-v1.yaml),
which is itself a **draft** — `preregistered: null` blocks mining by design until
it is dated and committed.

Weights are equal and stated. That is a deliberate change from "unset on purpose":
an unset weight is not a research decision deferred, it is a number someone will
invent later without a record. If a future goal — "characterise adoption in
influential libraries" versus "across the ecosystem" — calls for a different
triple, change it in the YAML, publish the change, and bump the criterion version.
