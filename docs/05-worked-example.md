# The criterion, stage by stage, with real repositories

A walkthrough of [`../criterion-v1.yaml`](../criterion-v1.yaml) against five real GitHub
repositories. **All metadata below was fetched from the GitHub API on 2026-09-27** and is
reproduced as returned, so the examples are checkable rather than illustrative.

| repo | stars | language | licence | created | note |
|---|---|---|---|---|---|
| `vinta/awesome-python` | 323,501 | Python | NOASSERTION | 2014-06-27 | a curated link list |
| `TheAlgorithms/Python` | 225,060 | Python | MIT | 2016-07-16 | teaching collection |
| `pallets/flask` | 74,797 | Python | BSD-3-Clause | 2010-04-06 | library |
| `psf/requests` | 54,351 | Python | Apache-2.0 | 2011-02-13 | library |
| `pydantic/pydantic` | 28,889 | Python | MIT | 2017-05-03 | library, typing-heavy |

---

## Stage 1 — Frame

**What it does.** Asks one indexed source for every repository that could possibly qualify, and
records the question and the date it was asked.

**Example.** The query `language:Python stars:>=500 fork:false` against SEART GHS returns a
candidate pool. All five repos above are in it.

**Why `snapshot_date` is mandatory.** `pydantic/pydantic` was pushed to on 2026-09-27 — the day
this was written. Star counts, file counts and default branches all move. Re-running the same
query in three months gives a different pool, and without the date nobody can tell whether a
difference is a finding or drift. TypyBench omitted this and its candidate pool can never be
reconstructed.

**What goes wrong without it.** "We took the top Python repos" is not a method; it is a
description of something that happened once.

---

## Stage 2 — Hard gates

**What it does.** Twelve pass/fail checks. No scoring, no ranking. A repository fails if it
fails any one, and the count removed by each gate is recorded.

**Example — the gate that earns its keep.** `vinta/awesome-python` has **323,501 stars**, is not
a fork, is not archived, and GitHub reports its primary language as Python (152,585 bytes of it).
On stars alone it would rank **first in the entire corpus**.

It contains **9 `.py` files** — all under `website/`, which builds the list's own site — against
**88 `.md` files**. It is a curated list of links, not a software project.

Two independent gates catch it:

- `py_files_min: 30` → 9 < 30, fails
- `non_software: exclude` → fails

**The borderline case.** `TheAlgorithms/Python` (225,060 stars, MIT) is genuinely thousands of
Python files. It passes `py_files_min` easily. But it is a teaching collection of standalone
algorithm implementations, not an engineered project with dependents — the idioms in it reflect
contributor exercises, not production maintenance decisions. This is a judgement call, it will
be made by `non_software`, and **it must be recorded with a reason** so the decision is
auditable rather than silent.

**Why `is_archived: keep`.** An archived repo is finished history, and a temporal study wants
it. Excluding archived repos would bias the corpus toward survivors — projects that lasted are
not representative of projects that existed.

**Why `committers_window: ever` and not Nagappan's 12 months.** Nagappan's definition
(≥1 commit and ≥2 committers in the last 12 months) selects a *currently active* universe. Our
question is historical: a project that was vigorous 2015–2019 and is now quiet is exactly the
evidence we want for PEP 484 adoption. We keep the ≥2 committers and drop the recency clause,
and we say so.

---

## Stage 3 — Rank, then cut to 200

**What it does.** Scores every survivor on five terms, each converted to a percentile rank in
[0,1] and averaged with equal weights, then keeps the top 200.

| term | measure | why |
|---|---|---|
| popularity | `log10(1 + stars)` | stars span four orders of magnitude; raw values let one repo saturate the term |
| activity | `log10(1 + commits)` | separates "big and busy" from "big and dead" — identical on stars |
| collaboration | `log10(1 + committers)` | Dyer reports adoption per committer, not just per project |
| size | `py_files`, **target band** | peaks at the median and falls off at both tails |
| longevity | first → last commit | a long history is what makes a temporal claim possible |

**Example of why `size` is a band, not a monotonic term.** `pydantic/pydantic` is 460,642 KB —
roughly 35× the size of `psf/requests` (13,632 KB). Under a monotonic size term pydantic would
dominate every corpus-level average, and a "corpus adoption rate" would really be pydantic's
adoption rate wearing a trenchcoat. The band keeps it in the corpus without letting it speak
for everyone.

**Example of why `activity` is separate from `popularity`.** `pallets/flask` (74,797 stars, last
push 2026-09-08) and `psf/requests` (54,351 stars, last push 2026-09-21) look similar on stars.
Their commit and committer counts are what distinguish a heavily-maintained project from a
stable one that has stopped changing — and idiom adoption only happens when code is written.

**The one rule.** Every term is a **denominator** term: it depends on whether the repo gives
the idiom a chance to appear, never on whether it appears. Adding "fraction of annotations that
use `X | Y`" here would guarantee a high measured adoption rate — and it would be invisible in
the output, because the corpus would simply look like a set of modern projects.

---

## Stage 4 — Acquire

**What it does.** Full-history clone, pinned to a SHA, with vendored and generated paths
excluded.

**Example.** `psf/requests` has been committed to since 2011-02-13. A shallow clone gives HEAD
and answers nothing about when `X | Y` first appeared. Full history is the only option that
supports the question.

**Why the SHA matters.** Default branches move. SIM's own reference run moved from `5460f46` to
`dae7ef6` in three weeks. A corpus row without a SHA cannot be re-measured.

**What gets excluded.** `vendor/`, `third_party/`, `_vendor/`, `site-packages/`, `*_pb2.py`,
`migrations/`. A vendored copy of `requests` inside another project is *that project's*
dependency choice, not its idiom choice — counting it attributes `requests`' style to someone
else, and counts the same code many times over.

---

## Stage 5 — Deduplicate *(the stage that fails silently)*

**What it does.** Exact match on normalised content, then MinHash-LSH near-duplicate detection,
within each repo and across the whole corpus, **before anything is counted or split**.

**Example.** If three corpus repos each vendor a copy of the same utility module, and that
module uses `Optional[X]`, the legacy form is counted three times. Adoption of PEP 604 comes out
lower than reality, and nothing in the output looks wrong.

**The scale of the problem.** DéjàVu measured 4.5M projects and 428M files: **70% of files on
GitHub are clones**. The rate varies enormously by language — JavaScript 6% distinct, Java 60%
distinct. **No Python figure exists**, which is why `publish_rate: true` — ours gets measured
and reported, not assumed.

**Why it must come before splitting.** Nie et al. (ACL 2022): deduplicate first, or the same
code lands in both train and test and every evaluation is inflated.

---

## Stage 6 — Time

**What it does.** Uses the author date in UTC, drops impossible timestamps, excludes merges,
and applies **no window at all**.

**Why `window: none`.** The ±1 year analysis window is applied when reporting, not when mining.
Wave 1's five windows union to 2014-09-13 → 2024-10-02, and all 27 idioms union to essentially
all history — so windowing saves nothing at clone time. More importantly, **a date filter during
mining would delete the observations the study exists to make.**

**Author date, not committer date.** A rebase or cherry-pick rewrites the committer date and
leaves the author date intact. `psf/requests` has fifteen years of history that has been rebased,
squashed and migrated; committer dates would tell you when maintainers ran commands, not when
code was written.

**`out_of_order: flag_and_keep` — a deliberate deviation.** Flint et al. found that dropping
everything up to 2013-12-31 removes 98.28% of out-of-order commits. It would also remove most
pre-PEP-484 history, which is our baseline. We keep those commits, flag them, and report results
with and without them.

---

## Stage 7 — Eligibility *(the denominator, and our contribution)*

**What it does.** For every `(repo, idiom, file, commit)`, decides whether the idiom *could*
have been used — and this is the only stage where a date is allowed to exclude anything.

**Worked example, with real floors.** All three libraries declare the same floor at HEAD:

| repo | `requires-python` |
|---|---|
| `psf/requests` | `>=3.10` |
| `pallets/flask` | `>=3.10` |
| `pydantic/pydantic` | `>=3.10` |

Against three idioms:

| idiom | needs | eligible in these three? |
|---|---|---|
| PEP 484 Type Hints | 3.5 | **yes** — floor is far above it |
| PEP 604 `X \| Y` | 3.10 | **yes** — floor exactly meets it |
| PEP 695 Type Parameter Syntax | 3.12 | **no** — floor too low; absence is not a choice |

That last row is the whole point. If `pydantic` contains no PEP 695 syntax, that is **not**
evidence against PEP 695 — the project cannot use it without dropping 3.10 and 3.11 users.
Scoring it as non-adoption would manufacture a finding. This is also the power problem in
miniature: **10 of the 27 idioms need 3.12+**, and a ≥500-star gate selects exactly the
widely-depended-on projects that keep conservative floors.

**Why the floor is read at commit time, not at HEAD.** `requests` was created in 2011. Its floor
was Python 2-compatible for most of its life and is `>=3.10` only recently. Judging a 2016 commit
against a 2026 floor would mark thousands of files eligible for idioms that did not exist when
they were written.

**Why `requires-python` is not trusted alone.** Peng et al. (ICSE 2024) found 54% of releases
have potential configuration issues and **68% are invisible to version-level checks**. So
`floor_trust: declared_plus_source_validation` — we cross-check the declared floor against what
the source actually uses.

**`future_import_scan`.** A file in a 3.7-floor repo that begins `from __future__ import
annotations` **can** write `X | Y` in annotation position, years before 3.10. Without this scan
those files are wrongly marked ineligible and the early-adopter signal is destroyed.

**`level_aware`.** Of the 27, 23 are file-level, 2 are cross-file (PEP 544, PEP 698), 1 is
package-level (PEP 561 — a `py.typed` marker, which has no line span) and 1 is interpreter-level
(PEP 749 — invisible in source). The eligibility row shape has to accommodate all four.

---

## Stage 8 — Output

**What it does.** Writes two files; detection writes the third.

```
corpus.jsonl     one row per repository        (mining)
eligible.jsonl   one row per repo×idiom×file×commit  (mining)
instances.jsonl  one row per detected site     (detection: Aditya, Adarsh)
```

Joined on `(repo_url, commit_sha, file_path)`.

**Example of the join.** Mining says: *`pydantic`, commit `abc123`, `main.py`, PEP 604 eligible
since the floor is 3.10.* Detection says: *same file, line 42, PEP 604, form=`modern`.* The
adoption rate is computed at join time, over eligible rows only — never inside a detector, and
never over all rows.

**The rule.** Detection never filters the corpus; mining never detects idioms. If a detector
needs a repo mining excluded, that is a criterion change — versioned, dated, re-run — not a
local override.

---

## Pre-flight, before any of this counts

Three checks, one metadata pass each:

1. **Interpreter-floor distribution** — how many of the 200 repos are eligible per idiom. The
   three libraries above are all `>=3.10`; if that generalises, every 3.12+ idiom is in trouble
   and we need to know before mining, not after.
2. **Star-gate validation** — hand-label the 200 and measure what ≥500 stars actually bought.
   reaper's 96%/27% is 2015, seven languages pooled, n=200; no Python-specific replication
   exists.
3. **Duplication rate** — the number nobody has for Python.

All three use the same hand-labelled sample the detectors need anyway. Label once.
