# The output table — every column, and where it came from

Consolidated from [`04-mining-interface.md`](04-mining-interface.md),
[`../criterion-v1.yaml`](../criterion-v1.yaml) and `sim_miner/mining/schema.py`.
Layer 1 produces the first two tables; detection produces the third.

You named six columns: repo URL, file path, presence of PEPs, commit, human/AI,
datetime. Those are all here — **marked ★** — along with eleven more we specified
earlier. The extra ones are mostly what turns a listing into something you can
compute a rate from.

---

## Table 1 — `corpus.jsonl`, one row per repository

This is the **top-50 list** your peers get. One row per target repo.

| column | what it is |
|---|---|
| ★ `repo_url` | `https://github.com/owner/name` |
| `commit_sha` | pinned HEAD at the snapshot. Without it the corpus is not reproducible — SIM's own reference run moved SHA in three weeks |
| `default_branch` | |
| `snapshot_date` | when the frame was queried. TypyBench omitted this and its pool can never be rebuilt |
| `stars`, `forks` | at snapshot |
| `first_commit_date`, `last_commit_date` | cohort and longevity |
| `files_per_project`, `commits_per_project`, `committers_per_project` | Dyer reports adoption along all three; also the ranking terms |
| `license` | SPDX |
| `python_floor`, `floor_source`, `floor_confidence` | the declared floor, which file it came from, and how much to trust it |
| `funnel_stage_admitted` | which stage let it in |
| `rank_total` + four sub-scores | volume, density, documentation, health — measured from the file table, not from the API |

## Table 2 — `eligible.jsonl`, one row per (repo × idiom × file × commit)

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
| **`reason`** | why not: `floor_too_low`, `predates_prerelease`, `vendored`, `generated`, `parse_error`. No `duplicate` — equivalence is AST-level, so matching owns it; mining supplies `content_sha256` |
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

## Table 3 — `instances.jsonl` *(detection owns)*

`repo_url, commit_sha, file_path, line_start, line_end, idiom_id,
form: modern|legacy, detector_id, detector_version, confidence`

Joined to tables 1 and 2 on `(repo_url, commit_sha, file_path)`. Rates are
computed **at join time, over eligible rows only** — never inside a detector.
