# The corpus analysis: definitions and figures, fixed before the results

Written on 6 November 2026, while the corpus of `docs/11-corpus.md` was being measured and before any
corpus figure was drawn. It fixes what every figure computes, so the figures follow from these
definitions and not the other way round. Run 1's PEP-level definitions were chosen after its data
was seen (#22). Here the same definitions are fixed first, which is what makes them a test on the
corpus rather than a description of it.

Each figure answers a hypothesis of the paper draft (`idiombench-paper/sections/06_research_questions.tex`).
A hypothesis that fails is reported, not dropped.

## Data and scope

**The corpus.** The 2,000 repositories of `docs/11-corpus.md`, each measured at its pin. Every
repository had the same chance of being drawn, so no figure is weighted.

**The window.** Months from January 2020 to the pins. History before 2020 is read only to know
the state at the window's start.

- `measure` reads every commit, as in run 1.
- The rule scan (`sim_miner.benchmark.hits --since 2020-01-01`) reads only the file versions the
  window needs: every version committed from 2020 on, and each path's last version before 2020,
  which is the state the window opens with.
- A version stands until the path's next one, so earlier versions cannot change any figure.
- Tables that span a whole history, such as "ever had an idiom", count only from 2020, and are
  not used here.

**PEPs.** The 53 idioms of the catalogue (`dataset/python/idioms`), from Python 3.5 to 3.15. A
PEP is *available* from its release date (`dataset/python/python_releases.json`).

**Floors.** A repository's floor at a moment is the Python version it declares then, read from
each first-parent commit's own files (criterion B4).

- A PEP is *allowed* at a moment when the floor is at or above its version.
- A month with no declared floor is filled by `elig.floor_missing_policy`, the rule run 1 tested
  in `notebooks/run1_floor_imputation.ipynb`.
- Every result is also reported on declared floors alone (H2.2), and counts as robust only if it
  holds there too.

**Detectors.** The nine agent rule runs in `dataset/python/rules/`. One of them,
`anthropic.claude-sonnet-5-legacy`, is the strongest run on the curated tests. The scan read it
from Aditya Oke's `final-runs` branch at e58406c; #66 later added the same files to main.

**Used.** A PEP is *used* when a majority of the runs that have a rule for its form match it, which
is the IdiomBench build's consensus rule. Single runs appear only in the per-run detail. No rule
run has a measured precision on mined code (#7), so the majority guards against one run's
over-matching rule, not against a blind spot all runs share.

**Baselines.** Ruff, pyupgrade and vermin, through `sim_miner/benchmark/baselines.py`.

- The tools are pinned to Ruff 0.17.2, pyupgrade 3.21.2 and vermin 1.6.0.
- Their maps to idioms were measured on the curated examples first, in
  `dataset/python/baseline_tools/validation.json`.
- On mined code there are no labels, so tools and rules are compared by agreement, never scored
  for accuracy.

**Files no tool could read** (added 6 November 2026, after the scan and before any figure; #64).
Windows Defender, on the machine that ran the corpus, blocks some files of security projects as
malware, such as exploits and hacking tools, and then no tool can read them. A path with such a
version is left out whole:

- in the timeline it holds no matches;
- in the flow every version of it has an unknown count;
- at the pins it has no rows in IdiomBench's `wild` and `baselines`.

How many there are is in `docs/11-corpus.md`.

## Who wrote it

Commits carry the labels of `docs/09-ai-authorship.md`:

- `declared_ai`, `bot`, `human_era` and `unknown`;
- `mixed` for a merge whose merged commits disagree;
- for unknown commits, the tier 3 score of design A, retrained on the corpus.

Unknown is never counted as human. The tier 3 fill is reported as the exploratory band that
docs/09 defines.

Instances are credited to authors in two ways, each used where it fits:

- **Flow:** what a commit writes. A commit is credited with the instances of each (PEP, form) that
  it adds to a file, the rise in that file's count from its previous version. This is the reading
  for H2.6, which is about what commits write.
  - A version's count is the median over the runs that have a rule for that idiom and form.
  - A version the scan has no row for has an unknown count, and no rise is credited across it.
  - A file renamed in starts from what the old path held, so a move is credited only with what it
    changes. History is read with git's rename detection.
  - A merge on the main line is credited to the merged commits that changed the file, or marked
    `mixed` when their labels disagree.
- **Stock:** who holds the code now. An instance present at the pin belongs to the last commit
  that changed its lines (`git blame` on the matched span). This is the user's rule of
  5 November: "if that area is edited in next commit by a different person then it would be
  attributed to them".

## Figures

Overview first, detail after. The chart forms follow run 1's notebooks and the drafts in
`idiombench-paper/figures/`.

1. **The legacy gap over time (H2.4).**
   - For the average active project: the PEPs released so far, split into allowed and used,
     allowed and unused, and not allowed.
   - The same gap as a share per project: median line with a band from the 25th to the 75th
     percentile.
   - This is actual against potential use, as in Dyer et al. (ICSE 2014). Lines on a common scale
     carry the comparison, after Cleveland and McGill (1984).
2. **PEP by PEP, across the window (H3.1, H3.2).**
   - A dumbbell per PEP: the share of the allowed active projects using it in January 2020, and in
     the latest month.
   - For PEPs released from 2020 on, the months from release until half of the allowed active
     projects use it. Earlier PEPs had their release before the window, so their lag is not
     measured.
   - Coloured by syntax against library PEPs. This is the lag of Kula et al. (EMSE 2018), drawn per
     PEP.
3. **Time from allowed to first use (H2.4, H3.1).**
   - Kaplan-Meier curves by PEP release group, with censoring at the end of a project's activity.
   - Only (project, PEP) pairs whose clock starts in the window: the floor first allows the PEP in
     an active month from January 2020 on.
   - Survival analysis as used for open source projects by Samoladas et al. (IST 2010).
   - Pairs from one project are not independent, so the bands are drawn narrower than they should
     be, and are labelled so.
4. **Legacy and modern by Python version, by author (H2.6).**
   - For instances written in the window (flow), for PEPs the floor allowed at the commit: the
     modern share per Python version of the PEP.
   - One colour per author label.
5. **The same project and month (H2.6).**
   - For each project and month that has both declared-AI commits and other commits, each
     group's modern share among the allowed (PEP, form) instances it wrote.
   - Paired differences, with a 95% interval from resampling projects.
6. **Who holds the code now (stock).** The modern share of instances present at the pin, by the
   label of the commit that last changed them.
7. **Rule runs against each other at the pins (H1.4).**
   - Per idiom, the share of matched files where a majority of runs agree.
   - Split by whether the idiom needs type information (H1.3).
8. **Rules against the tools at the pins (H2b.1).** Per idiom with both kinds of detector, files
   flagged by the rule majority only, by the tool only, and by both:
   - legacy: Ruff and pyupgrade;
   - modern: vermin.
9. **Stars (H2.3, docs/11).**
   - The headline numbers of figures 1, 2 and 4 by star band, and for the 1,000-star subset.
   - Agreement between the subset and the whole is the evidence that the threshold does not drive
     the findings.

## What the figures cannot show

- **Whether a rule is right.** Precision on mined code is unmeasured (#7).
- **Whether a name is the idiom's.** Rules match names as written, without resolving imports
  (#67): `@override` from the `overrides` package counts as PEP 698, and
  `from typing import override as ov` is missed. Syntax idioms are not affected.
- **Opportunity.** A PEP left unused may have no place in a project's code at all.
- **The floor a project really runs on.** Declared floors can lag, and few projects are allowed
  the 3.14 and 3.15 PEPs yet.
- **Undeclared AI.** Unknown commits are unknown. The tier 3 fill is an estimate with a band.
- **Moves git does not see.** A file moved and heavily changed in one commit falls below git's
  rename similarity and reads as deleted and added, so that commit is credited in the flow with
  everything the file holds.
