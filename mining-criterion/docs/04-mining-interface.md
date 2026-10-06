# The mining unit, and the handoff to detection

**Audience: the project team** — mining (Anuj) and detection (Aditya, Adarsh).
This fixes one decision — *what a mining run iterates over* — and the contract between the two
halves, so neither side blocks the other.

## Decision: mine per **repository**, not per idiom

The idiom dimension is downstream. A mining run walks repositories once and is
**idiom-agnostic**.

### Why

**1. Repositories contain many idioms; the clone is the expensive part.** Per-idiom mining
would clone and re-walk the same history once per idiom. With 32 idioms that is 32× the cost
for the same bytes.

**2. Per-idiom corpora would select on the outcome.** Choosing repositories *because they
contain idiom X* makes any statement about X's adoption circular — standing rule 3, and the
trap already flagged in [`sim/docs/repo-selection.md`](../../sim/docs/repo-selection.md). One
corpus for all idioms also means cross-idiom differences are about **idioms**, not about
different corpora.

**3. The windows do not save anything at clone time.** Wave 1's five windows union to
**2014-09-13 → 2024-10-02**; all 32 union to **2007-12-03 → 2026-10-07**. Either way the clone
is full history. The ±1 year window is an **analysis-time slice**, not a mining filter — a
correction to how it reads in [`03-mining-criterion-v1.md`](03-mining-criterion-v1.md).

**4. It unblocks both halves.** Three of wave 1's five idioms have no detector yet. If mining
were per-idiom, mining would be blocked on detection. Idiom-agnostic mining ships the corpus
now; detectors plug in whenever they are ready, and a new idiom needs **no re-mining**.

### What is still per idiom — all of it downstream

| per-idiom thing | owner | when |
|---|---|---|
| eligibility — *could this file, at this commit, have used it?* | mining | computed during the run, stored as a table |
| detection — *does this code use it?* | detection | after mining, over the frozen corpus |
| window slice — release ± 1 year | analysis | at report time |
| the rate or count | analysis | at report time |

Eligibility is a **cross product** — `(repo × idiom × file × commit)` — carried as data in the
mining output. It is not a reason to run mining more than once.

---

## The handoff

Mining produces two frozen artifacts. Detection consumes them and writes a third. Neither side
reads the other's internals.

### 1. `repos.jsonl` — one row per repository *(mining owns)*

`corpus.jsonl` is this table cut to the top N. `full_name` is the primary key
and the foreign key `files.jsonl` joins on.

```
full_name, repo_url, commit_sha, default_branch, snapshot_date,
stars, forks, license, first_commit_date, last_commit_date,
files_per_project, committers_per_project, funnel_stage_admitted,
files, commit_rows, sloc_total, sloc_original, comment_lines, ast_nodes,
comment_ratio, ast_per_sloc, parse_failures, parse_failure_rate,
test_files, excluded_files,
floor_chain[], floor_first, floor_first_key, floor_last, floor_last_key,
n_floor_changes, eligibility_testable,
first_commit_observed, last_commit_observed
```

### 2. `repo_commits.jsonl` — one row per `(repo, commit)` *(mining owns)*

```
full_name, commit_sha, commit_order, is_head, is_merge,
author_date, author_timestamp, committer_date, committer_timestamp,
author_name, author_email, committer_name, committer_email,
subject, message, coauthors[],
python_floor, python_floor_key,
files_added, files_modified, files_deleted, files_renamed,
lines_added, lines_deleted,
py_files_added, py_files_modified, py_files_deleted, py_files_renamed,
py_lines_added, py_lines_deleted,
py_files_total, py_lines_net_total,
measured, py_files_touched, sloc_touched, comment_lines_touched,
ast_nodes_touched, parse_failures, test_files_touched
```

### Eligibility is a join, not a table *(mining does not produce it)*

```
eligible  <=>  files.python_floor_key >= required_version_for(pep)
```

Mining emits both sides. Materialising the product would be ~435,000 rows
for 16k files x 27 PEPs, derivable with a `WHERE` clause, and it would bake
one idiom selection into a corpus whose value is being idiom-independent.

`eligibility_testable` is false where the project declares no floor at all —
those repositories contribute files but cannot enter the denominator, and
the count is published rather than silently defaulted.

<details><summary>The shape it would have had</summary>

```
repo_url, commit_sha, file_path, author_date,
idiom_id, pep, eligible: bool, reason,
interpreter_floor_at_commit, future_imports[], backport_deps[],
anticipation: bool          # commit predates the official release
```

`reason` is why a row is ineligible — `floor_too_low`, `predates_prerelease`, `vendored`,
`generated`, `parse_error` — so the funnel is reconstructable from the data.

There is no `duplicate` reason. Mining does not judge two files equivalent;
that needs AST comparison and belongs to matching. Layer 1 hands over
`content_sha256` per `(file, commit)` and lets matching decide.

### 3. `instances.jsonl` — one row per detected site *(detection owns)*

```
repo_url, commit_sha, file_path, line_start, line_end,
idiom_id, form: modern|legacy, detector_id, detector_version, confidence
```

### The rule that keeps the halves honest

**Detection never filters the corpus, and mining never detects idioms.** If a detector needs a
repository that mining excluded, that is a change to the criterion — versioned, dated, and
re-run — not a local override. Every joined result is keyed on
`(repo_url, commit_sha, file_path)`, so the two sides can be produced and re-produced
independently.

**Rates are computed at join time**, never inside a detector:

```
adoption(idiom) = |instances where form == modern|
                / |instances over eligible rows|      # never over all rows
```

---

## A power problem to check before mining, not after

**Ten of the 32 idioms require Python 3.12 or newer** — four at 3.12, four at 3.13, two at
3.14. The corpus gate is ≥500 stars, which selects older, widely-depended-on projects, and
those keep conservative `requires-python` floors precisely because they have many users.

So the eligible-repo count for the newest idioms may be very small, and an idiom with twelve
eligible repositories cannot support a claim about Python.

**Pre-flight, costing one metadata pass over the 200-repo corpus:** report the interpreter-floor
distribution and, from it, the eligible-repo count per idiom. Publish that table *before*
committing to the idiom set. Wave 1 is designed to expose this early — PEP 484 (3.5) and
PEP 695 (3.12) sit at opposite ends, so the first run measures the spread rather than
assuming it.

If the count is too low for the recent idioms, the options are, in order of preference:

1. **Report it as a finding.** "Widely-used projects cannot adopt 3.12 typing features because
   they still support 3.9" is a real, interesting result about the ecosystem.
2. **Stratify** — a second, lower-starred cohort for recent idioms, reported separately and
   never pooled with the first.
3. **Lower the star gate** — which reopens the B1 decision and needs the criterion version
   bumped.

Option 1 costs nothing and is probably the best paper.
