# reaper — audit and limitation register

**Why this exists.** reaper is the most-cited "is this an engineered software project?"
classifier, and our mining criterion was about to lean on it. Its data is an **April 2015
GHTorrent dump**. This directory records what still holds, what has decayed, and what each
finding forces in [`params.yaml`](../../params.yaml).

- Paper: Munaiah, Kroh, Cabrey & Nagappan, *Curating GitHub for engineered software
  projects*. **We read the open-access PeerJ preprint** `10.7287/peerj.preprints.2617v1`
  (rec. 6 Dec 2016). Published version: EMSE 22, 3219–3253, `10.1007/s10664-017-9512-6`
  (paywalled; we have not read it, and do not repeat figures quoted from it elsewhere).
- Code: <https://github.com/RepoReapers/reaper> — **live**, checked 2026-09-26 (HTTP 200).
- Quotes below are from the preprint text, verified by hand, not paraphrased.

## What reaper actually is

A repository is scored on **eight dimensions** — quoting the paper: *"a repository is
represented using a set of eight dimensions"* — **architecture, community, continuous
integration, documentation, history, issues, license, unit testing**.

Funnel: GHTorrent dump of **16,331,225** repos → 7 languages (Java, Python, PHP, Ruby, C++,
C, C#), non-deleted, non-fork → **2,247,526** → **1,994,977** measured.

Validation: **200** repositories, hand-labelled, *"independently evaluated by two authors and
only those repositories that both authors agreed on were included"*.

Score-based cut: reference score **65** (organization definition) or **30** (utility
definition) on a 100-point scale.

| classifier | training set | precision | recall |
|---|---|---|---|
| score-based | organization | 83% | 68% |
| random forest | organization | **91%** | 41% |
| score-based | utility | 53% | 99% |
| random forest | utility | 82% | 83% |

Stargazer baseline, measured against the same ground truth (their Table 4):

| stars | FPR | FNR | precision | recall | F |
|---|---|---|---|---|---|
| ≥1,123 | 0% | 100% | NA | 0% | NA |
| ≥500 | 0% | 100% | NA | 0% | NA |
| ≥50 | 0% | 89% | 100% | 11% | 20% |
| ≥10 | 1% | 73% | 96% | 27% | 42% |

The ≥1,123 figure is reaper replicating **Ray et al. (FSE 2014)**, who ranked by stars and
took the top 50 repositories per language.

---

## Limitation register

Each row is a defect **in applying reaper to 2026 data**, with the evidence, and the
parameter it changes. `L1` is the one that breaks the tool outright.

### L1 — The CI detector predates GitHub Actions ⛔ blocking

**Evidence, verbatim from the paper:** *"The continuous integration services currently
supported are: Travis CI, Hound, Appveyor, Shippable, MagnumCI, Solano, CircleCI, and
Wercker."*

GitHub Actions launched after this paper and is now the dominant CI on GitHub. It is **not in
the list**. MagnumCI, Shippable, Solano and Wercker are defunct.

**Effect:** on a modern corpus, reaper scores most well-engineered repositories as having *no
continuous integration*. One of eight dimensions is not merely miscalibrated, it is
structurally wrong — and it biases against exactly the repositories we want to keep.

**Forces:** `repo.requires_ci` must use our own detector (`.github/workflows/`, plus the
services above for historical repos). reaper's CI dimension is not usable as shipped.

### L2 — Every threshold is calibrated on a 2015 population

The reference scores (65 / 30), the star thresholds, and the reported engineered-project
proportions all come from the April 2015 GHTorrent snapshot. GitHub's population, its star
distribution and its repository mix have all moved since — and none of it moved uniformly.

**Forces:** `repo.reaper_score_min` stays **unset**. `repo.star_validation_study = true` —
we re-measure on our own Python pool.

### L3 — The stargazer baseline is seven languages pooled, n=200, 2015

The 96%/27% row is the best measurement anyone has published of what a star gate buys. It is
also cross-language, small, and eleven years old. We have no Python-specific figure, and
DéjàVu showed a tenfold cross-language spread on a *different* construct (6% distinct files
in JavaScript vs 60% in Java), so cross-language transfer is not safe by default.

**Forces:** cite reaper's table for the *shape* of the trade-off (precision high, recall
poor), never as our Python numbers.

### L4 — The authors call their own thresholds and weights subjective

**Verbatim:** *"the thresholds and weights used in the score-based classifier are subjective
as well"*, and they *"chose to retain our weighting scheme as an acceptable default"*.
Reweighting by variable importance **increased** the engineered count by **22%**
(organization) and 2% (utility).

**Forces:** if we ever weight dimensions, the weights, formulas and normalisation are
published with the corpus — `repo.score_weights`.

### L5 — reaper's own classifier underperforms a naive baseline on one configuration

PHANTOM (Pickerill et al., EMSE 2020) measured reaper's organization-trained random forest
below a naive classifier. Internally, none of reaper's four classifiers beats the star gate on
**precision** — the best is 91% vs the star gate's 96%. What reaper buys over stars is
**recall** (41% vs 27%), not precision.

**Forces:** the justification for using reaper-style scoring is recall, and it must be stated
that way. If we only need a clean sample, a star gate is the cheaper instrument.

### L6 — GHTorrent, its data source, no longer exists

`ghtorrent.org` redirects to an unrelated commercial site, which then 404s (checked
2026-09-26). The `github.com/ghtorrent` org still responds.

**Forces:** `frame.source` cannot be GHTorrent. SEART GHS and the GitHub APIs are the live
options.

### L7 — Language coverage includes Python, which is in our favour

Unlike most of this literature, reaper's pool was **not Java-only**: *"we restrict ourselves
to repositories in which the primary language is one of Java, Python, PHP, Ruby, C++, C, or
C#."* Python is in the sample. The validation set's per-language breakdown is not given, so we
cannot say how many of the 200 were Python.

**Forces:** nothing restrictive — but it is why reaper is worth reproducing at all rather than
discarding as another Java paper.

---

## What we take, and what we drop

| reaper element | verdict |
|---|---|
| The **eight dimensions** as a checklist | **keep** — it is a well-argued decomposition of "engineered", and nothing better has replaced it |
| Hand-labelled validation, two independent labellers, agreement required | **keep** — this is the protocol we copy for detector accuracy and star validation |
| Gate cheaply, score only survivors | **keep** |
| The **detectors** for each dimension | **rewrite** — L1 makes the CI one plainly wrong; the others need re-checking against 2026 practice |
| The **weights and reference scores** (65 / 30) | **drop** — L2, L4 |
| The **star thresholds** as our numbers | **drop** — L3. Re-measure |
| GHTorrent as a source | **drop** — L6 |

## Reproduction status

| step | state |
|---|---|
| Paper read in full, figures verified against the text | **done** 2026-09-26 |
| Limitation register written and linked to parameters | **done** 2026-09-26 |
| `RepoReapers/reaper` cloned and inventoried | not started |
| Dimension detectors re-checked against 2026 repo layouts | not started |
| reaper re-run on a small modern Python sample | not started |

The last two are what turn this from a paper audit into a reproduction. They are also what
produce the numbers we would need to justify any reaper-derived gate, so they block
`repo.reaper_score_min` being set at all.
