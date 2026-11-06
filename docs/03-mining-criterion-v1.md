# Mining criterion v1 — the filter that builds SIM's corpus

**Status: DRAFT, not yet pre-registered.** Standing rule 1 says stage 3 is dated and
committed *before* any repository is mined. This document is the candidate. Nothing here
binds until it is signed off and dated, and no mining starts before that.

**What it is for.** SIM audits one repository at a time. v1 decides *which* repositories,
*which files inside them*, and *which lines* SIM is allowed to score — so that a claim about
Python is a claim about Python and not about the repos we happened to pick.

Parameter ids below are from [`../params.yaml`](../params.yaml) (catalogue v0.2.0, 172
parameters). Full citations: [`references.md`](references.md).

---

## Part 1 — Semantic buckets

Eight questions. Each bucket is a thing that can independently invalidate the study, ordered
so that a failure in an earlier bucket makes later ones moot.

| # | bucket | the question it answers | what goes wrong if we get it wrong |
|---|---|---|---|
| **B1** | **Is this a real Python project?** | does this repo represent software engineering, or is it a tutorial, a dotfile dump, a mirror? | the corpus measures the wrong population; every rate is about the wrong thing |
| **B2** | **Is the data clean?** | are we counting the same code many times? is it vendored, generated, or somebody else's? | **counts inflate silently.** 70% of files on GitHub are clones |
| **B3** | **Can we trust the clock?** | do we know when this line was actually written? | every temporal claim — the whole project — collapses |
| **B4** | **Could the idiom have been used?** | did it exist yet, and could *this* project have reached it? | absence of an idiom gets scored as rejection when it was impossibility |
| **B5** | **What is one data point?** | what exactly are we counting, and how wrong is the detector? | an unmeasured detector is an unknown error bar on every number |
| **B6** | **Who wrote it?** | human, AI-assisted, or bot? | the AI question is unanswerable, and bots pollute human baselines |
| **B7** | **How do we report a rate?** | per project, per file, or per committer? | one number hides the story; a single huge repo reads as mass adoption |
| **B8** | **Will this still work next year?** | can the run be repeated, and can the benchmark grow? | it becomes a one-off script, not an evolving benchmark |

B2, B3 and B4 are the ones that fail *quietly*. B1 failures are usually visible in the
corpus listing; a deduplication failure is not visible anywhere.

---

## Part 2 — The v1 parameters we are using

Every row is a value we intend to set, with what it rests on. `ours` means we invented it and
it needs its own defence. **Language of measurement is stated** because almost every accuracy
number in this literature is Java.

### B1 — Is this a real Python project?

| param | v1 value | grounded in |
|---|---|---|
| `frame.source` | SEART GHS, topped up from the GitHub API | Dabić, Aghajani & Bavota, MSR 2021 — the only live, indexed sampling frame with 25 attributes. GHTorrent's service is gone; Boa is SourceForge-only |
| `frame.snapshot_date` | recorded at run time, in the manifest | TypyBench's fatal gap: no snapshot date, and its candidate pool can never be reconstructed |
| `frame.query_string` | recorded verbatim | ours |
| `frame.language` / `language_detector` | Python primary, GitHub Linguist | ours |
| `repo.stars_min` | **≥10** | SEART's own rule. Justified — not inherited — by reaper's Table 4: ≥10 stars = **96% precision, 27% recall** against 200 hand-labelled repos (7 languages, 2015) |
| `repo.stars_max` | none in v1; per-repo weight reported instead | ours — see B7 |
| `repo.fork_exclude` | true, by GitHub's flag | DéjàVu (OOPSLA 2017) excludes forks. **v1 limitation:** the flag misses re-uploaded forks; World of Code's shared-commit closure is deferred to v2 |
| `repo.archived_exclude` | **false — archived repos are kept** | ours. A *temporal* study wants dead projects; excluding them biases the corpus toward survivors |
| `repo.committers_min` | **≥2 ever** (not "in the last 12 months") | Nagappan FSE 2013 uses ≥1 commit and ≥2 committers *in the last 12 months*. **Deviation, stated:** his definition selects a *current* universe; ours is historical, so the recency clause is dropped and only the ≥2 committers survives |
| `repo.py_files_min` | optional: ≥30 in run 1, measured **repo-wide**; **off** from run 2 (amended 2026-11-04) | TypyBench's gate. Their own screener walked only one directory level (`max_depth=1`), so their numbers are partial — we measure the whole tree. Turned off on 4 November 2026 by the user's decision: the number of `.py` files serves no question the study asks. `null` in `config.yaml` turns it off, a number turns it back on |
| `repo.non_software_exclude` | true | reaper's architecture/community dimensions; awesome-lists, course material and dotfiles are not engineering |
| `repo.parses_clean` | file-level: skip and **record** | ours. Python 2 files raise `SyntaxError` under a 3.x parser; silently skipping them would bias the early cohort, which is exactly our signal |
| `repo.star_validation_study` | **true — we re-measure it ourselves** | gap: reaper's Table 4 is 2015, 7 languages mixed, 200 repos. **No Python-specific or post-2015 replication exists** (searched). Nearly free, since B5 needs a hand-labelled sample anyway |
| `repo.star_semantics_caveat` | printed wherever a star threshold appears | Borges & Valente, JSS 2018 — starring is bookmarking and social signalling, not a quality judgement |

### B2 — Is the data clean? *(the bucket that fails silently)*

| param | v1 value | grounded in |
|---|---|---|
| `dedup.enabled` | true, and **before any count or split** | Nie et al. ACL 2022 — deduplicate before splitting. DéjàVu: **70% of files on GitHub are clones** |
| `dedup.exact_method` | sha256 over normalised content | ours |
| `dedup.near_method` | MinHash-LSH | The Stack (TMLR 2023) |
| `dedup.minhash_permutations` | 256 | The Stack |
| `dedup.jaccard_identifiers` | 0.8 | Allamanis, Onward! 2019 |
| `dedup.jaccard_tokens` | 0.7 | Allamanis, Onward! 2019 |
| `dedup.min_tokens` | ≥50 | DéjàVu (OOPSLA 2017) |
| `inst.min_file_tokens` | >20 identifier + literal tokens | Allamanis, Onward! 2019 |
| `dedup.scope` | within-repo **and** across-corpus | ours — cross-repo is where vendored copies hide |
| `dedup.report_rate` | true, in the funnel | ours. Most idiom studies do not report deduplicating at all |
| `repo.duplicate_repo_max_shared` | drop a repo with ≥80% of files found elsewhere | DéjàVu measured 9–31% of projects at this level |
| `elig.vendored_paths_exclude` | `vendor/`, `third_party/`, `_vendor/`, `site-packages/`, `node_modules/` | sim/docs/repo-selection.md — the RIdiom corpus is full of `.../vendored/requests/...` |
| `elig.generated_code_exclude` | `*_pb2.py`, `migrations/`, generated parsers, `ui_*.py` | ours |

**Why this bucket is weighted so heavily.** DéjàVu measured the same construct across four
languages and got **6% distinct files in JavaScript against 60% in Java** — a tenfold spread.
We have no Python-specific figure from them, so our own duplication rate is something we
**measure and publish**, not assume. Until it is measured, every count in this project is
provisional.

### B3 — Can we trust the clock?

| param | v1 value | grounded in |
|---|---|---|
| `time.date_field` | **author date** | Flint, Chauhan & Dyer, MSR 2021 |
| `time.timezone_policy` | UTC | ours |
| `time.min_timestamp` / `max_timestamp` | drop epoch-0 and future-dated | Flint MSR 2021 |
| `time.skew_markers` | flag `git-svn-id`, `Change-Id`, `rebase_source` | Flint MSR 2021 |
| `time.out_of_order_policy` | **flag and keep** | **Deviation, stated.** Flint notes dropping everything ≤2013-12-31 removes 98.28% of out-of-order commits — and would also delete most of our early-PEP evidence. We keep them, flag them, and report results with and without |
| `time.merge_policy` | exclude merges; first-parent traversal | MA-SZZ (TSE 2017) and PyRef (SCAM 2021) both exclude merges |
| `time.clone_depth` | full history | ours — shallow clones cannot answer historical questions |
| `chg.line_tracking_method` | `git blame -M -C` in v1, **error published** | LHDiff (ICSM 2013): plain blame is **2.1% correct on reformatting splits, 0% on renamings**. CodeShovel (ICSE 2021) reaches 90% recall / 99% precision but is Java. v1 ships the cheap method *with its error bar*; v2 revisits |

### B4 — Could the idiom have been used? *(our contribution)*

| param | v1 value | grounded in |
|---|---|---|
| `elig.available_from_date` | per idiom, from our own verified table | `pep-timeline/` — all 26 Python versions dated, cross-checked |
| `elig.prerelease_availability_date` | per idiom, **alpha/beta/rc date** | **Dyer ICSE 2014 RQ1.** Required, not optional — see Part 3 |
| `elig.site_predates_idiom_policy` | exclude, cut at the **pre-release** date | sim age-fair scoring, corrected for the anticipation tension |
| `elig.future_import_scan` | true, per file | ours — Python-specific, unhandled by any paper reviewed |
| `elig.floor_line` | the default branch's first-parent history up to the pin, the same commits every other measure reads | ours, amended 2026-10-28 (#34) |
| `elig.floor_read` | from each first-parent commit's own files; a source absent from that commit, or declaring nothing, contributes nothing | ours, amended 2026-10-28 (#34): a deleted CI file kept one repository at 3.8 for six years |
| `elig.floor_time` | a change takes effect at the first-parent commit whose files first show it; figures place it by that commit's committer date | Flint et al. MSR 2021: author dates suit when code was written, but order needs handling; amended 2026-10-28 (#34) |
| `elig.floor_sources` | declared: `pyproject` `requires-python`, Poetry's `python` dependency, `setup.cfg` and `setup.py` `python_requires`; advisory: CI workflows, `tox.ini`, `.travis.yml`, `noxfile.py`, `.python-version`, trove classifiers | ours; Poetry added 2026-10-28 (#34) |
| `elig.floor_precedence` | any declared source beats every advisory one; among declared, `pyproject` over `setup.cfg` over `setup.py`; among advisory, the lowest wins | ours, stated 2026-10-28 (#34): a floor set too high manufactures non-adoption, too low only loses data |
| `elig.floor_parse` | PEP 440 specifiers in full and Poetry's `^` and `~`; the floor is the lowest minor version the specifier admits (`==3.14.*` gives 3.14, `~=3.8` gives 3.8, `>=3` gives 3.0), resolved with `packaging` as pip resolves `requires-python`, so `>3.9` gives 3.9; a value set in code counts only when it is a literal constant, otherwise the source is undeclared | PEP 440; Poetry; amended 2026-10-28 and 2026-11-04 (#34) |
| `elig.floor_trust` | declared floor **plus** source-level validation, **plus** a stored-floor check: a seeded sample of first-parent commits per repository, re-read from their own files, must match | Peng et al. ICSE 2024 — 54% of releases have potential config issues, **68% invisible to version-level checks**. `requires-python` is not ground truth. Stored-floor check added 2026-10-28 (#34) |
| `elig.floor_at_commit_time` | true: a file version is judged against the floor of the first-parent commit it belongs to | ours. Amended 2026-10-28 (#34): it read "the floor when the line was written", and run 1 took that as the floor at the commit's author date, on a history that included side branches |
| `elig.floor_missing_policy` | in analysis only: a month with no floor takes the floor before it, months before a project's first declaration take its first declared floor, and a project that never declares stays unknown; the measured tables keep the gap | ours, decided 2026-11-04 after run 1 (#34); `notebooks/run1_floor_imputation.ipynb` shows filling leaves the findings unchanged |
| `elig.backport_packages` | per idiom (`typing_extensions`, `dataclasses`, …) | ours — Python-specific: "could have used it" is a *dependency* question |
| `elig.feature_kind` | per idiom: syntax / stdlib / typing / runtime | ours — syntax is an interpreter gate, libraries are a dependency gate |
| `elig.test_code_policy` | separate stratum, reported both ways | ours |

Amendment of 2026-10-28 (#34), decided after run 1: the unit is the project's accepted line,
the default branch's first-parent history up to the pin. Code counts from the commit where it
lands on that line, and everything about it, its contents, its floor and its rule matches, is
read from that commit's own files. Run 1 read file contents this way, but placed floors by
author date on a history that included side branches and never expired a deleted source, so 23%
of first-parent commits carried a floor their own files did not declare.

Amendment of 2026-11-04 (#34): specifiers are resolved with `packaging`, so `>3.9` gives 3.9; a
`python_requires` wrapped in brackets across lines is read; and `floor_last` is the floor at the pin.
Re-measured, only giampaolo/pyftpdlib's floors changed.

#### What the floor cannot see

The floor is read from what a project's own files declare, so some cases cannot be resolved by any
reading of them. Numbers are for the 188 run-1 repositories after the 4 November re-measure;
project-months are active months from January 2020 (`notebooks/run1_floor_imputation.ipynb`).

Limits of the method:

- **A project that never states a floor.** 8 of 188 repositories declare none at any point. With
  the silent months of the others, 1,110 of 8,703 active project-months since 2020 (13%) have no
  floor. `elig.floor_missing_policy` fills them in analysis only; the 357 months of projects that
  never declare stay unknown.
- **A filled floor is an assumption.** Hiding known floors at the same distances as the real gaps,
  the floor before a gap comes out too high 1 to 2% of the time and too low 42 to 45%; the first
  declared floor, used before a project's first declaration, comes out too high 25% of the time.
  Filling or not leaves the median share of allowed PEPs unused unchanged at the three moments
  tested.
- **Hints are not promises.** Without a strict declaration the floor comes from CI matrices or
  package labels, which state what is tested or advertised, and a job that tests a single version
  gives a floor far too high. In January 2020, 28% of active projects had a strict declaration; in
  October 2026, 82%. Figures for the early years lean on hints.
- **Stale declarations.** A declaration a project forgot to update cannot be seen from its files.
  Peng et al. (ICSE 2024) found potential configuration issues in 54% of releases.
- **Floors that drop.** Of 457 floor changes, 73 are drops, in 57 projects. Some are real:
  pytorch/torchtitan raised `requires-python` to 3.12 and lowered it to 3.10 the next day. Others
  are the reading switching from a hint to a declaration. The floor is not forced to only rise,
  which would keep a hint that was too high.
- **The main line only.** Maintenance branches with their own floors are not read, and a default
  branch that is not the project's main line would misplace changes (#50).
- **Whole versions and month ends.** A floor is a minor version, 3.9 rather than 3.9.1, and the
  figures read each month at its end.

Not handled yet, and reducible later:

- **Floors stated in files not read.** A Dockerfile, `Pipfile`, `runtime.txt` or conda file names a
  Python version for 7 of the 44 projects that rely on hints at the pin, and 6 of the 14 with no
  floor there.
- **One floor per repository.** 17 projects hold a package in a sub-folder whose floor differs
  from the root's, and every file is judged against the root's.
- **Backports and `from __future__`.** They make some features usable below the floor. Each file
  records them, but hit status does not use them.
- **Version checks in code.** Code behind `if sys.version_info >= (3, 10):` counts as ahead of its
  floor; hits are counted without locations, so the check cannot be seen.
- **Accuracy against a person.** Not measured yet (#27). The stored-floor check measures
  consistency, not accuracy.

### B5 — What is one data point?

| param | v1 value | grounded in |
|---|---|---|
| **v1 idiom** | **`string-formatting` (PEP 498, f-strings)** — one idiom, end to end | your instruction: start with 1, test it, then expand. It is SIM's first taxonomy entry, paired, with both sides detectable |
| `inst.granularity` | line span within a function | ours |
| `inst.detector_id` / `_version` | SIM's `ast` + `ruff` detectors (`UP031`, `UP032`, `UP030`), versioned | SIM taxonomy, cross-checked against ruff's rule catalogue |
| `inst.detector_precision` / `_recall` | **measured before the idiom is admitted** | PyRef (SCAM 2021) reports 89.6% / 76.1% for Python — the realistic bar. An unmeasured detector is an unknown error bar |
| `inst.labelled_sample_size` | ≥200, two independent labellers, disagreements resolved | reaper used exactly this protocol |
| `inst.max_nesting_depth` | fail the file loudly | ours — recursive AST walks blow the stack on real code |

### B6 — Who wrote it?

| param | v1 value | grounded in |
|---|---|---|
| `ai.per_instance_labelling` | **false** | Xu et al. (TOSEM): ~64% AUC on Python, 69.8% below 20 LOC. Suh et al. (ICSE 2025): most detectors below 0.60 accuracy. Not defensible at idiom granularity |
| `ai.positive_signals` | `Co-authored-by` trailers, agent email domains, `CLAUDE.md`, `.cursor/`, branch prefixes | Robbes et al., MSR 2026 |
| `ai.unlabelled_default` | **unlabelled, never "human"** | positive-unlabelled framing |
| `ai.signal_is_lower_bound` | true, stated next to every chart | Robbes: ~40% of agent-using projects leave **no** commit-level signal; ~20% gitignore the config files |
| `ai.breakpoint_date` | **2022-11-30** (ChatGPT public release) | your hypothesis, recorded as a pre-registered prediction |
| `ai.breakpoint_method` | **both reported** — fit the change point *and* test the pre-registered date | ours |
| `ai.bot_exclusion` | true | BoDeGHa (JSS 2021, F1 0.98, needs ≥10 comments); BIMAN (MSR 2020, AUC 0.90) |

**Amendment, 5 November 2026 (#25).** B6 is now set out in full in
[`09-ai-authorship.md`](09-ai-authorship.md), with the values in the `ai:` block of
`criterion-v1.yaml`. Five changes to the table above:

- **What gets labelled:** every commit that changes a `.py` file, on the main line and on the
  branches its merges bring in, each by its own author date and marks.
- **A new date for who counts as human:** `ai.human_era_end` is 2021-06-29, the Copilot
  preview, and 2022-11-30 is its sensitivity test. `ai.breakpoint_date` is unchanged. It is the
  hypothesis date, not a labelling rule.
- **The signals:** `ai.positive_signals` becomes an exact catalogue from Robbes et al. Table 1,
  matched only in trailers, author fields, fixed tool lines and merge branch names. Config files
  mark the repository, not commits. No pull-request data is collected.
- **Bots:** coding agent accounts are AI, not bots, so `ai.bot_exclusion` removes only automation
  accounts and rule-based fixers.
- **No tier 3 detector:** `ai.per_instance_labelling` stays false. Commits after 2021-06-29 with
  no mark are `unknown`, and AI-era figures, where needed, are a range from declared AI to
  declared AI plus unknown.

### B7 — How do we report a rate?

| param | v1 value | grounded in |
|---|---|---|
| `metric.adoption_dimensions` | **projects, files, committers** | Dyer ICSE 2014 reports adoption along exactly these three |
| `metric.files_per_project` | recorded per repo | Dyer (files as a dimension); Nagappan FSE 2013 (a universe dimension) |
| `metric.commits_per_project` | recorded per repo | Nagappan FSE 2013 — commits/12mo is one of his seven dimensions |
| `metric.committers_per_project` | recorded per repo | Dyer ICSE 2014; Nagappan (contributors/12mo) |
| `metric.report_per_dimension` | true — every rate states its dimension | Dyer ICSE 2014 |
| `sample.coverage_report` | report our coverage of the stated universe | Nagappan FSE 2013 — two years of ICSE+FSE covered 9.15% of his universe |

### B8 — Will this still work next year?

| param | v1 value | grounded in |
|---|---|---|
| `ops.pin_sha` | **required** on every instance | TypyBench ships no SHAs, which rules out any temporal analysis on its artifact |
| `ops.instance_record_fields` | repo URL, commit SHA, path, line span, author date, idiom id, detector version | standing rule 2 |
| `ops.funnel_report` | counts removed at every stage | standing rule 5 |
| `ops.criterion_version` | **v1.0.0**, cited next to every published number | ours — this is the "evolving" mechanism |
| `eth.redistribution_basis` | **links and SHAs only** — we ship pointers, not code | Gold & Krinke, EMSE 2022. Sidesteps most licence exposure in v1 |
| `eth.personal_data_policy` | commit metadata treated as personal data | Gold & Krinke, EMSE 2022 |

---

## Part 3 — The five things you raised

### 1. Deduplication is the quality determinant — agreed, and it is bucket B2

You are right, and the literature is blunt about it: **70% of files on GitHub are clones**
(DéjàVu, OOPSLA 2017). It is also the one failure mode with no visible symptom — a duplicated
corpus produces a perfectly plausible-looking table. v1 therefore dedups *before any count or
split*, at three levels (exact file, near-duplicate fragment, whole-repo), and **publishes the
rate**. If our Python duplication rate comes out near DéjàVu's JavaScript figure rather than
its Java figure, every count needs rescaling — better to know that in stage 3 than after.

### 2. Stars — a paper did measure this, but not for Python and not recently

**Yes, one paper did the analysis:** reaper (Munaiah et al.) measured stars as a classifier
against 200 hand-labelled repositories. Their Table 4:

| stars | FPR | FNR | precision | recall | F |
|---|---|---|---|---|---|
| ≥1,123 | 0% | 100% | NA | 0% | NA |
| ≥500 | 0% | 100% | NA | 0% | NA |
| ≥50 | 0% | 89% | 100% | 11% | 20% |
| **≥10** | 1% | 73% | **96%** | **27%** | 42% |

Also relevant: Borges & Valente (JSS 2018) studied what starring *means* — bookmarking and
social signalling, not quality assessment.

**But the gap you suspected is real.** reaper's numbers are **2015 data, seven languages
pooled, 200 repositories**. There is no Python-specific and no post-2015 replication — I
searched and found none. Given that DéjàVu showed a tenfold cross-language spread on a
*different* construct, assuming reaper's 96/27 transfers to Python in 2026 is exactly the
mistake we keep flagging in other people's work.

So v1 sets `repo.star_validation_study = true`: we re-measure precision and recall of the
star gate on our own Python pool. The cost is near zero because B5 already requires a
hand-labelled sample — we label repository quality on the same sample. If the numbers differ
materially from reaper's, that is a small publishable result in its own right.

### 3. Commits per project vs files per project — adopted, with a third axis

Good instinct, and it has a direct precedent: **Dyer reports adoption along three dimensions —
projects, files and committers** — rather than as a single rate. Your pair separates "big and
busy" from "big and dead", which look identical on stars. I have added committers as the third
axis because Dyer's committer curve is what reveals the adoption *shape*: a few users before
release, a rise to a peak, then a decline.

These are recorded per repository for every repo in the corpus (`metric.*`), and every
published rate must state which dimension it is over.

### 4. AI vs human — recorded, with your hypothesis pre-registered rather than assumed

Recorded as `ai.breakpoint_date = 2022-11-30`. Three cautions, all of which go in the paper:

- **It is a prediction, not a premise.** v1 fits the change point from the data *and*
  separately tests your pre-registered date. If the fitted break lands somewhere else — say at
  Copilot's GA rather than ChatGPT's launch — that is the finding, and we report it.
- **Any measured AI share is a lower bound on *signal* prevalence, and signal prevalence is
  not AI prevalence.** Robbes et al. found ~40% of agent-using projects leave no commit-level
  trace and ~20% gitignore the config files. A rising curve may be rising *disclosure*.
- **The date split is confounded with everything else that changed in late 2022.** It is an
  exposure proxy, and it must be labelled as one.

### 5. Anticipation of a release — your recollection is correct, and it forces a design change

The paper is **Dyer et al., ICSE 2014** — already Tier 0 on the reading list. Verbatim:

> "**All language features were used prior to their official release, indicating anticipation
> of such features.**"

and, on mechanism:

> "The results in the table clearly show that every language feature was used prior to its
> official release date and **adoption is most likely driven by compiler support**."

Their Figure 3 gives earliest-use dates per feature (Diamond and MultiCatch on 2010-08-01,
Try-with-Resources on 2010-11-04, and so on), and their committer curve shows the shape: a few
users before release, a rise to a peak, then a decline. One scoping detail worth copying
honestly — for this research question *only*, they filtered out projects with few developers.

**This breaks one of our own rules, and I have changed it.** Our age-fairness rule excluded any
site predating the idiom. Applied against the *final release date*, that rule would delete
every anticipation event — the exact phenomenon we would be looking for. So:

- `elig.prerelease_availability_date` is now a required per-idiom field (alpha/beta/rc), and
- `elig.site_predates_idiom_policy` cuts at **that** date, not the final release.

Python's anticipation mechanisms are also richer than Java's, which makes this more than a
replication: Java had pre-release compilers, while Python has pre-release CPython **plus**
`from __future__ import` **plus** PyPI backports. `elig.anticipation_mechanism` records which
one enabled each early use — something Dyer had no equivalent of.

**Open item:** our `pep-timeline` data has final release dates for all 26 versions but **not**
alpha/beta/rc dates. Those need sourcing from the per-release schedule PEPs before this can be
measured.

---

## Part 4 — The funnel

Cheap gates first, because the clone is the expensive step. All five ranking terms
come from metadata and commit history, so the ranking itself needs no clone — that
is a change from the earlier design, which scored a coverage term requiring a full
SIM run per candidate ([`../../docs/repo-selection.md`](../../docs/repo-selection.md)).
Counts are recorded at every arrow.

| stage | cost/repo | inputs | keeps |
|---|---|---|---|
| 1. frame | 1 query | language, stars, fork, archived, size | the candidate pool, with its snapshot date |
| 2. metadata gates | 1 API call | committers, files, licence, non-software | hard gates only |
| 3. clone + structure | minutes | vendored/generated exclusion, parse check, `metric.*` | repos that can be analysed at all |
| 4. dedup | analysis | exact → near-dup → repo-level | **the count that matters** |
| 5. eligibility | analysis | floor, `__future__`, backports, pre-release dates | per idiom × repo eligibility |
| 6. SIM run | minutes | detectors over eligible files only | the instances |

Stage 2 over-samples by 3–5× because stage 4 and 5 reorder everything.

---

## Part 5 — What v1 deliberately does not do

Named so they are visible limitations rather than oversights:

1. **One idiom** (`string-formatting`), not twenty. Widened only after its detector accuracy
   is measured.
2. **Fork detection by GitHub's flag**, not World of Code's shared-commit closure.
3. **`git blame -M -C`** for line dating, with the LHDiff error rate published as a limitation.
4. **No per-instance AI labelling**, ever, unless someone beats the measured numbers.
5. **No PR/issue linkage** — commits only.
6. **No repository scoring** (`repo.score_weights` stays unset). v1 is pure gates; if v2 adds
   a score, the weights and normalisation get published with it.

## Part 6 — Decisions taken 2026-09-26

| # | decision | chosen | consequence recorded |
|---|---|---|---|
| 1 | Quality signal | **Reproduce reaper, register its limitations, feed them in** | [`reproductions/reaper-emse2017/AUDIT.md`](../reproductions/reaper-emse2017/AUDIT.md). Blocking finding: reaper's CI detector predates GitHub Actions, so one of its eight dimensions is structurally wrong on 2026 data. `repo.reaper_score_min` stays unset until the re-run |
| 2 | Stars | **Gate at ≥500 for a clean sample** (lowered from ≥1000 on 2026-09-27) | Deliberate precision-over-recall choice. reaper measured ≥50 stars at 100% precision / 11% recall, so expect to discard the overwhelming majority of real projects. The corpus is explicitly *not* a sample of Python practice, and every finding must be stated as being about popular, well-starred Python projects |
| 3 | Corpus size | **Top 200, ranked on multiple metrics** | Gate at ≥500 stars, rank on several metrics (not stars alone), take the top 200. Every repo stays hand-auditable, matching reaper's own 200-repo validation protocol |
| 4 | Time window | **Per-idiom: release date ± 1 year** | [`idiom-schedule.md`](idiom-schedule.md), generated from verified release dates |
| 5 | Idiom set | **The typing PEPs, 5 at a time** | Waves of five, widening until covered or limitations force a stop |

### Consequences of decision 2 that must appear in the paper

A ≥500-star gate is the strongest selection choice in this criterion. Three things follow,
and they are not optional caveats — they change what can be claimed:

1. **Recall is very low by design.** reaper's measured ≥50-star row already showed 11% recall;
   ≥500 is still well beyond it. Most engineered Python projects will not be in the corpus.
2. **The corpus is age-biased.** Stars accumulate over time, so a ≥500 gate selects older
   projects — and age drives idiom adoption downward. This pushes measured adoption of *recent*
   PEPs **down**. Stratify by cohort and report per era; never pool.
3. **It is a popularity sample, not a practice sample.** Claims read "among widely-used Python
   projects", never "in Python".

Our own star validation (`repo.star_validation_study`) still runs, on the 200-repo labelled
set, so we can state what the gate cost us rather than guess.

## Part 7 — Step 1 of execution: understand the idioms officially

Done 2026-09-26, before any detector was written:
[`idiom-analysis.md`](idiom-analysis.md), generated by reading
`peps.python.org/pep-NNNN/` directly for all 32 PEPs.

Findings that change the plan:

- **Our PEP index agrees with the official pages on all 32** — zero version mismatches. The
  supplied table had four (`3.1` where the PEP says `3.10`: PEPs 604, 612, 613, 647), all the
  same paste truncation.
- **PEP 604 is reachable before Python 3.10.** `X | Y` in annotation position works under
  `from __future__ import annotations` (3.7+). Our first paired idiom therefore has a real
  anticipation window, and `elig.future_import_scan` is load-bearing from day one rather than
  a v2 refinement.
- **`typing_extensions` is mentioned by ten of these PEPs**, so backport eligibility is the
  common case for this idiom set, not an edge case.
- **PEP 563 is `Superseded`** (by PEP 649). It is the `from __future__ import annotations`
  PEP itself — an idiom that became standard practice and was then un-recommended. Worth
  including precisely because adoption-then-retreat is a shape none of the other idioms have.
- **Most typing PEPs have no legacy counterpart**, so no adoption *rate* exists for them —
  only usage over potential-use sites. Of wave 1, SIM can compute a genuine rate for PEP 604
  today; PEPs 673 and 695 need new detectors.

