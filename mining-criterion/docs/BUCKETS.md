# The mining criterion, by bucket

One page. Every bucket, what it decides, where it stands, and what to open.
Last updated 2026-09-26 · criterion **v1 draft** · parameter catalogue **v0.2.0** (172 params)

**Start here:** [`03-mining-criterion-v1.md`](03-mining-criterion-v1.md) is the criterion
itself. [`../params.yaml`](../params.yaml) is the machine-readable source of truth.

| # | bucket | decides | v1 status | open it |
|---|---|---|---|---|
| **B1** | Is this a real Python project? | which repos enter | **decided** — ≥500 stars, top 200 by multi-metric rank | [v1 §B1](03-mining-criterion-v1.md) · [reaper audit](../../reproductions/reaper-emse2017/AUDIT.md) |
| **B2** | Is the data clean? | dedup, vendored, generated | **decided** — thresholds set, rate to be published | [v1 §B2](03-mining-criterion-v1.md) |
| **B3** | Can we trust the clock? | which commits, which dates | **decided** — author date, per-idiom windows | [schedule](idiom-schedule.md) |
| **B4** | Could the idiom have been used? | the denominator | **partly blocked** — needs pre-release dates | [idiom analysis](idiom-analysis.md) |
| **B5** | What is one data point? | instances and detectors | **wave 1 chosen**, 3 of 5 detectors missing | [idiom analysis](idiom-analysis.md) |
| **B6** | Who wrote it? | human / AI / bot | **decided** — PU labelling, 2022-11-30 breakpoint | [v1 §B6](03-mining-criterion-v1.md) |
| **B7** | How do we report a rate? | the denominator of the chart | **decided** — projects, files, committers | [v1 §B7](03-mining-criterion-v1.md) |
| **B8** | Will this still work next year? | reproducibility, evolution | **decided** — SHA-pinned, versioned | [v1 §B8](03-mining-criterion-v1.md) |

B2, B3 and B4 fail *silently* — a bad value there still produces a plausible-looking table.

---

## B1 — Is this a real Python project?

| setting | v1 | grounded in |
|---|---|---|
| frame | SEART GHS + GitHub API, snapshot date recorded | [Dabić MSR 2021](references.md) · GHTorrent's service is [gone](01-literature.md) |
| stars | **≥500** — precision over recall, deliberately | [reaper Table 4](../../reproductions/reaper-emse2017/AUDIT.md): ≥50 stars = 100% precision / **11% recall** |
| corpus | **top 200**, ranked on several metrics, not stars alone | matches reaper's own 200-repo validation protocol |
| quality signal | reaper's **eight dimensions** as a checklist; its detectors rewritten | [limitation register L1–L7](../../reproductions/reaper-emse2017/AUDIT.md) |
| activity | ≥2 committers ever *(deviation: Nagappan's 12-month clause dropped)* | [Nagappan FSE 2013](references.md) |
| archived | **kept** — a temporal study wants dead projects | ours |
| star meaning | caveat printed wherever the threshold appears | [Borges & Valente JSS 2018](references.md) |

> **Blocking:** reaper's CI detector lists Travis, Hound, Appveyor, Shippable, MagnumCI,
> Solano, CircleCI, Wercker — **no GitHub Actions**, and four are defunct. One of eight
> dimensions is structurally wrong on 2026 data. `repo.reaper_score_min` stays unset until the
> re-run. → [AUDIT L1](../../reproductions/reaper-emse2017/AUDIT.md)

> **Cost of the star gate, to state in the paper:** very low recall by design; age-biased
> (stars accumulate, and age pushes recent-PEP adoption *down*); a popularity sample, not a
> practice sample. Claims read *"among widely-used Python projects"*.

## B2 — Is the data clean?

| setting | v1 | grounded in |
|---|---|---|
| when | **before any count or split** | [Nie ACL 2022](references.md) |
| exact | sha256 over normalised content | ours |
| near-duplicate | MinHash-LSH, 256 permutations | [The Stack](references.md) |
| Jaccard | 0.8 identifiers / 0.7 tokens | [Allamanis Onward! 2019](references.md) |
| minimum size | ≥50 tokens; files >20 identifier+literal tokens | [DéjàVu](references.md) · [Allamanis](references.md) |
| repo-level | drop if ≥80% of files found elsewhere | [DéjàVu](references.md): 9–31% of projects hit this |
| excluded paths | `vendor/`, `third_party/`, `_vendor/`, `site-packages/`, `*_pb2.py`, `migrations/` | [sim repo-selection](../../sim/docs/repo-selection.md) |
| reporting | duplication rate published in the funnel | ours |

> **70% of files on GitHub are clones**, and the spread is language-dependent — JavaScript 6%
> distinct vs Java 60%. We have **no Python figure**, so ours gets measured, not assumed.
> Until then every count is provisional. → [01-literature §6](01-literature.md)

## B3 — Can we trust the clock?

| setting | v1 | grounded in |
|---|---|---|
| date field | **author date**, UTC | [Flint MSR 2021](references.md) |
| window | **per idiom: release ± 1 year** | [idiom-schedule.md](idiom-schedule.md) — generated from verified release dates |
| bad timestamps | drop epoch-0 and future; **flag and keep** out-of-order | deviation from Flint, stated — his ≤2013 cutoff removes 98.28% of out-of-order commits *and* our early-PEP evidence |
| merges | excluded; first-parent traversal | [MA-SZZ](references.md) · [PyRef](references.md) |
| line dating | `git blame -M -C`, **error published** | [LHDiff](references.md): 2.1% correct on reformatting splits, **0% on renamings** |

## B4 — Could the idiom have been used? *(our contribution)*

| setting | v1 | grounded in |
|---|---|---|
| release dates | all 26 Python versions, verified | [`pep-timeline/`](../../pep-timeline/) · [schedule](idiom-schedule.md) |
| **pre-release dates** | **required — and we do not have them yet** | [Dyer ICSE 2014](references.md): *"All language features were used prior to their official release"* |
| `__future__` scan | per file, load-bearing from day one | **PEP 604 `X \| Y` works pre-3.10** under `from __future__ import annotations` → [idiom analysis](idiom-analysis.md) |
| backports | per idiom | `typing_extensions` is named by **10 of the 32 PEPs** → [idiom analysis](idiom-analysis.md) |
| interpreter floor | declared **plus** source-level validation | [Peng ICSE 2024](references.md): 68% of issues invisible to version-level checks |
| eligibility cut | at the **pre-release** date, not the release date | otherwise we delete every anticipation event we are looking for |

> **Blocked:** our release table has final dates only. Alpha/beta/rc dates must be sourced from
> the per-release schedule PEPs before anticipation can be measured.

## B5 — What is one data point?

Wave 1, from [idiom-schedule.md](idiom-schedule.md) and [idiom-analysis.md](idiom-analysis.md):

| PEP | idiom | released | window | SIM detector | rate computable |
|---|---|---|---|---|---|
| [484](https://peps.python.org/pep-0484/) | Type Hints | 2015-09-13 | 2014-09-13 → 2016-09-13 | `annotation-resolvability` | yes |
| [526](https://peps.python.org/pep-0526/) | Variable Annotations | 2016-12-23 | 2015-12-23 → 2017-12-23 | `variable-annotations` | no |
| [604](https://peps.python.org/pep-0604/) | `X \| Y` unions | 2021-10-04 | 2020-10-04 → 2022-10-04 | `union-syntax` | **yes** |
| [673](https://peps.python.org/pep-0673/) | Self Type | 2022-10-24 | 2021-10-24 → 2023-10-24 | **none yet** | — |
| [695](https://peps.python.org/pep-0695/) | Type Parameter Syntax | 2023-10-02 | 2022-10-02 → 2024-10-02 | **none yet** | — |

| setting | v1 | grounded in |
|---|---|---|
| detector accuracy | **measured before an idiom is admitted** | [PyRef](references.md) reports 89.6% / 76.1% for Python — the realistic bar |
| labelling | ≥200 items, two independent labellers, agreement required | reaper's protocol |
| granularity | line span within a function | ours |

> **Most typing PEPs have no legacy counterpart**, so no adoption *rate* exists — only usage
> over potential-use sites ([Dyer](references.md)). Of wave 1, only **PEP 604** yields a
> genuine rate today. This decides what the headline chart can say.

> **Proposed additions**, absent from the supplied table: **PEP 585** (`List[int]` →
> `list[int]`, the most-used typing modernisation, already detected by SIM), **586**, **649**,
> **3107** (function annotations, 2008 — a long-run baseline), and **563** (`Superseded`, the
> `__future__` PEP itself — adoption-then-retreat, a shape nothing else in the set has).

## B6 — Who wrote it?

| setting | v1 | grounded in |
|---|---|---|
| per-instance AI labelling | **never** | [Xu TOSEM](references.md) ~64% AUC on Python, 69.8% below 20 LOC; [Suh ICSE 2025](references.md) most detectors below 0.60 |
| signals | `Co-authored-by`, agent domains, `CLAUDE.md`, `.cursor/`, branch prefixes | [Robbes MSR 2026](references.md) |
| default | **unlabelled**, never "human" | positive-unlabelled framing |
| breakpoint | **2022-11-30** (ChatGPT) — *fitted and tested*, not assumed | pre-registered prediction |
| caveat | any share is a **lower bound on signal**, and signal ≠ AI | [Robbes](references.md): ~40% leave no commit-level trace, ~20% gitignore the config |
| bots | excluded | [BoDeGHa](references.md) F1 0.98 · [BIMAN](references.md) AUC 0.90 |

## B7 — How do we report a rate?

| setting | v1 | grounded in |
|---|---|---|
| dimensions | **projects, files, committers** — every rate states which | [Dyer ICSE 2014](references.md) reports exactly these three |
| per-repo metrics | files/project, commits/project, committers/project | [Dyer](references.md) · [Nagappan](references.md) |
| stratification | by cohort, never pooled | age confounds both stars and adoption |
| coverage | reported against a stated universe | [Nagappan](references.md): two years of ICSE+FSE covered 9.15% of his |

## B8 — Will this still work next year?

| setting | v1 | grounded in |
|---|---|---|
| pinning | SHA on every instance — **non-negotiable** | [TypyBench ships none](../../reproductions/typybench-icml2025/AUDIT.md), which kills temporal analysis on its artifact |
| record | url, sha, path, line span, author date, idiom, detector version | standing rule 2 |
| funnel | counts removed at every stage | standing rule 5 |
| versioning | `ops.criterion_version`, cited beside every number | ours — this is the "evolving" mechanism |
| redistribution | **links and SHAs only**, not code | [Gold & Krinke EMSE 2022](references.md) |

---

## Everything else

| | |
|---|---|
| Stage index and standing rules | [`../README.md`](../README.md) |
| Parameter catalogue (172, human-readable) | [`02-parameters.md`](02-parameters.md) |
| Parameter source of truth | [`../params.yaml`](../params.yaml) → `scripts/render_params.py` |
| Literature analysis (~45 papers) | [`01-literature.md`](01-literature.md) |
| What to read first | [`00-reading-list.md`](00-reading-list.md) |
| Citations (60 entries) | [`references.md`](references.md) · [`references.bib`](references.bib) |
| Idiom schedule (windows) | [`idiom-schedule.md`](idiom-schedule.md) · [`../idiom-schedule.json`](../idiom-schedule.json) |
| **Mining unit + team handoff** | [`04-mining-interface.md`](04-mining-interface.md) |
| **The idiom table (7 semantic buckets)** | [`idiom-table.md`](idiom-table.md) |
| Idiom analysis (official PEPs) | [`idiom-analysis.md`](idiom-analysis.md) · [`../idiom-analysis.json`](../idiom-analysis.json) |
| reaper reproduction | [`reaper-emse2017/AUDIT.md`](../../reproductions/reaper-emse2017/AUDIT.md) |
| TypyBench audit | [`typybench-icml2025/AUDIT.md`](../../reproductions/typybench-icml2025/AUDIT.md) |
| SIM's repo-selection design | [`sim/docs/repo-selection.md`](../../sim/docs/repo-selection.md) |

## What blocks mining today

1. **Pre-release dates** for each idiom's Python version — B4, blocks anticipation entirely.
2. **Detectors for PEP 673 and 695** — B5, two of wave 1's five.
3. **Detector accuracy unmeasured** for all five — B5, needs the 200-item labelling pass.
4. **reaper not yet re-run** — B1, blocks any reaper-derived gate.
5. **This criterion is not dated** — standing rule 1. No mining until it is.
