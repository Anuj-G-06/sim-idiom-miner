# The output table — every column, and where it came from

Consolidated from [`04-mining-interface.md`](04-mining-interface.md),
[`../criterion-v1.yaml`](../criterion-v1.yaml) and `../sim_miner/schemas/benchmark.py`.
Layer 1 produces the repo, commit and file tables. Eligibility is a join on `python_floor_key`, not a table produced here; detection produces `instances.jsonl`.

You named six columns: repo URL, file path, presence of PEPs, commit, human/AI,
datetime. Those are all here — **marked ★** — along with eleven more we specified
earlier. The extra ones are mostly what turns a listing into something you can
compute a rate from.

---

## The three tables

Everything in this study is time-dependent, so every level is addressable at
a **moment**, not only at HEAD:

| table | one row per | key |
|---|---|---|
| `repos.jsonl` | repository | `full_name` |
| `repo_commits.jsonl` | **(repo, commit)** | `full_name` + `commit_sha` |
| `merged_commits.jsonl` | **(repo, commit a merge brought in)** | `full_name` + `commit_sha`; `via_merge` joins `repo_commits` |
| `files.jsonl` | **(file, commit)** | `full_name` + `commit_sha` + `file_path` |

`(full_name, commit_sha)` addresses one point in time at both levels, so a
file row, its commit row and its repo row line up.

**File content is read at the row's own commit, not at HEAD.** That is what
makes the grain real: with HEAD content only 3 of the file table's 22 columns
varied across a file's commits, so the table looked temporal while the
measurements described today's file. Reading per-commit blobs took it to
**17 of 22**.

---

## Table 1 — `repos.jsonl`, one row per repository

One row per **gated** repository, measured. `corpus.jsonl` is this table cut
to the top N; everything below describes both.

`full_name` is the primary key, and the foreign key `files.jsonl` joins on.

| column | what it is |
|---|---|
| `full_name` | `owner/name` — the **primary key** |
| ★ `repo_url` | `https://github.com/owner/name` |
| `commit_sha` | pinned HEAD at the snapshot. Without it the corpus is not reproducible — SIM's own reference run moved SHA in three weeks |
| `default_branch` | |
| `snapshot_date` | when the frame was queried. TypyBench omitted this and its pool can never be rebuilt |
| `stars`, `forks` | at snapshot |
| `first_commit_date`, `last_commit_date` | cohort and longevity |
| `files_per_project`, `commits_per_project`, `committers_per_project` | Dyer reports adoption along all three; also the ranking terms |
| `license` | SPDX |
| `files`, `commit_rows` | distinct files, and rows in the file table |
| `sloc_total`, `sloc_original` | all SLOC, and all minus vendored/generated. `sloc_original` is what `volume` ranks on |
| `comment_ratio`, `ast_per_sloc` | the other two ranking inputs |
| `parse_failures`, `parse_failure_rate` | the evidence for the parse guard — **not** a ranking term, see below |
| `test_files`, `excluded_files` | counted, never silently dropped |
| **`floor_chain`** | the interpreter floor as a **step function**: one entry per period, each with `from`, `to`, `version`, `key`, `source`, `confidence` |
| `floor_first` | the first floor the project declared, for a quick scan |
| `floor_last` | the floor at the pinned commit. Null when the source of the last floor was deleted or stopped declaring one; the chain still shows that floor and when it ended |
| `floor_first_key`, `floor_last_key` | the same, as **order-preserving integers** — sort on these |
| `n_floor_changes` | how many times the project moved its floor |
| **`eligibility_testable`** | false when the project declares no floor anywhere. 8 of 20 in the 5 Oct 2026 sample. Those repos contribute files but no denominator |
| `first_commit_observed`, `last_commit_observed` | the window this run actually walked. Not the API's dates |
| `funnel_stage_admitted` | which stage let it in |
| `merged_commits` | how many commits reached the main line through a merge, with a row each in `merged_commits.jsonl` |
| `ai_config_first_added_sha`, `_date`, `_path` | the first commit, by author date, that added an agent config file at the root (`CLAUDE.md`, `.cursor/` and the rest of criterion B6's list). Marks the repository, never a commit. Null when there is none, which means nothing: about 20% of projects keep these files out of git |
| `rank_total` + three sub-scores | volume, density, documentation — measured from the file table, not from the API. Present in `corpus.jsonl` |

### Why `health` is not a ranking term

It was, as `1 − parse_failure_rate`. The 5 October 2026 audit measured what it
actually did: 16,148 of 16,151 rows parsed, so **18 of 20 repos tied** at a
failure rate of exactly 0 and shared one percentile. For 90% of the pool the
term contributed a constant — diluting the three terms that discriminate by
25% while ranking nothing. It is now a threshold, which is the right shape for
the fact: repos above `max_parse_failure_rate` (0.10) are dropped and named.

### Why the floor ships twice

`"3.10" < "3.5"` is **true** when compared as strings, and `3.10 < 3.5` is true
as a float. Both wrong forms have shipped in this project once each. Every
version in both tables therefore carries a readable string *and* an
order-preserving integer key, where `pack(a) < pack(b) ⟺ a < b`. Read the
string, sort the key. See [`../miner/version.py`](../miner/version.py).

## Table 2 — `repo_commits.jsonl`, one row per (repo, commit)

The repository's state at a moment.

| column | what it is |
|---|---|
| `full_name`, `commit_sha` | the **moment key** — joins to both other tables |
| `author_date` | author date, UTC. Not committer date, which a rebase rewrites |
| `commit_order` | zero-based index into the walk, oldest first |
| `is_head` | whether this is the pinned snapshot |
| `python_floor`, `python_floor_key` | the floor **in effect at this commit** — readable, and the order-preserving integer |
| `py_files_touched` | how many `.py` files this commit touched, among those walked |
| `sloc_touched`, `comment_lines_touched`, `ast_nodes_touched` | summed over **the files this commit touched** — *not* the repository's size at that commit, which would need every file read at every commit. The names say which |
| `parse_failures`, `test_files_touched` | the same, per commit |

---

## Table 2b: `merged_commits.jsonl`, one row per commit a merge brought in

The tables above walk the main line, and each merge carries the whole diff of
its branch, so every line that landed is counted once. But the branch's own
commits, each with its own author, date and trailers, were not recorded, only
the merge, whose message git writes. This table records them raw for criterion
B6 ([`09-ai-authorship.md`](09-ai-authorship.md)). They are not measured for
idioms: a branch can add code and remove it before it merges.

| column | what it is |
|---|---|
| `full_name`, `commit_sha` | the commit |
| `via_merge`, `via_merge_subject` | the main-line merge that brought it in, and that merge's subject, which names the branch |
| `author_date`, `author_timestamp`, `committer_date`, `committer_timestamp` | its own dates, not the merge's |
| `author_name`, `author_email`, `committer_name`, `committer_email` | raw. Labelling reads the author only |
| `subject`, `message`, `coauthors` | the message, and its `Co-authored-by` trailers |
| `py_paths`, `changes_py` | the `.py` paths it changed. Renames are not detected, so a moved file lists both paths |

---

## Table 3 — `eligible.jsonl`, one row per (repo × idiom × file × commit)

The table you described. **Eligibility is the denominator** — without it you have
counts, not adoption rates.

| column | what it is |
|---|---|
| ★ `repo_url` | |
| ★ `file_path` | relative to the repo root, no leading slash: `src/pkg/mod.py` |
| ★ `commit_sha` | |
| ★ `author_date` | author date, UTC — **not** committer date, which a rebase rewrites |
| ★ `idiom_id`, `pep` | which idiom this row is about |
| **`eligible`** | bool — could this idiom have been used here, at this commit? |
| **`reason`** | why not: `floor_too_low`, `predates_prerelease`, `vendored`, `generated`, `parse_error`, `floor_undeclared`. No `duplicate` — equivalence is AST-level, so matching owns it; mining supplies `content_sha256` |
| **`interpreter_floor_at_commit`** | the floor **at this commit**, not at HEAD. It is a step function: `requests` went 3.3 → 3.10 across the window |
| **`future_imports[]`** | `from __future__ import annotations` makes `X \| Y` legal years before 3.10 |
| **`backport_deps[]`** | `typing_extensions` and friends — named by 10 of the 32 PEPs |
| **`anticipation`** | bool — the commit predates the official release. Dyer: *"All language features were used prior to their official release"* |
| **`early_use_mechanism`** | which of `prerelease_interpreter` / `future_import` / `pypi_backport` made that possible |
| **`stars_at_commit`** | stars *then*, not now. Selecting on today's stars and describing 2016 uses information from the future |
| ★ `ai_coauthored` | see the caveat below |
| `line_span` | where in the file, once detection fills it in |

### The lag columns

Three timestamps per `(repo, idiom)` give two lags, and they are what separate
**"could not"** from **"did not"**:

| column | |
|---|---|
| `t_release` | the idiom shipped in CPython |
| `t_eligible` | this repo's floor first reached it |
| `t_firstuse` | the idiom first appears here |
| `gate_lag` | `t_eligible − t_release` — a support-policy decision |
| `adoption_lag` | `t_firstuse − t_eligible` — an idiom decision |

For `psf/requests`, PEP 604's gate lag is **4.3 years** and PEP 484's is **6.7**
(Python 2.7 support blocked annotation syntax entirely). A single blended rate
scores all of that as refusal.

---

## One correction to "human/ai 0–1"

We concluded a 0/1 flag is the wrong shape, and the reasoning still holds:

- Per-instance AI detection is **not defensible** at this granularity — Xu et al.
  measure ~64% AUC on Python and 69.8% below 20 LOC; Suh et al. find most
  detectors below 0.60 accuracy. A 0–1 score implies a confidence we cannot earn.
- Robbes et al.: **~40% of agent-using projects leave no commit-level signal** and
  ~20% gitignore the config files. So absence of a signal is not evidence of a
  human.

So the column is **tri-state**, matching `ai_coauthored: bool | None` in Aditya's
schema:

| value | meaning |
|---|---|
| `true` | a positive signal was found — `Co-authored-by` trailer, agent email domain, `CLAUDE.md`, `.cursor/`, branch prefix |
| `null` | **unlabelled** — no signal. The default. Never read as "human" |
| `false` | only where authorship is positively established by other means |

Carry `ai_signal` alongside it naming which signal fired, so the claim is
auditable. Any measured AI share is a **lower bound on signal prevalence**, and
signal prevalence is not AI prevalence — a rising curve may be rising disclosure.

## Table 4 — `instances.jsonl` *(detection owns)*

`repo_url, commit_sha, file_path, line_start, line_end, idiom_id,
form: modern|legacy, detector_id, detector_version, confidence`

Joined to tables 1 and 2 on `(repo_url, commit_sha, file_path)`. Rates are
computed **at join time, over eligible rows only** — never inside a detector.
