# mining-criterion

The criterion that decides **what we mine, from where, and what counts as an instance** —
for a benchmark of ~20 PEP-linked Python idioms that keeps growing, so the criterion has to
be re-runnable rather than a one-off script.

Paper audits and running reproductions of other people's methods live next door in
[`../reproductions/`](../reproductions/).

**The criterion itself: [`criterion-v1.yaml`](criterion-v1.yaml)** — the executable spec. A run reads that file and nothing else.
Walked through stage by stage with real repositories in [`docs/05-worked-example.md`](docs/05-worked-example.md).

**One-page index of the whole criterion, by bucket: [`docs/BUCKETS.md`](docs/BUCKETS.md).**

## Stages

| stage | question | output | status |
|---|---|---|---|
| 1 | How does published work mine GitHub, and what do their methods cost us? | [`docs/01-literature.md`](docs/01-literature.md) | done 2026-09-26 — ~45 papers, thresholds table, gaps; reaper / Nagappan / Boa verified against full text, artifact liveness checked |
| 1a | How do we cite them? | [`docs/references.md`](docs/references.md) + [`docs/references.bib`](docs/references.bib) | done 2026-09-26 — 55 entries, all resolved against Crossref/arXiv |
| 1b | Which of those should be read first? | [`docs/00-reading-list.md`](docs/00-reading-list.md) | done 2026-09-26 — 6 tier-0 papers, tied to the 5 open decisions |
| 2 | What does *our* context demand that theirs did not? | [`docs/02-parameters.md`](docs/02-parameters.md) ← generated from [`params.yaml`](params.yaml) | catalogue drafted 2026-09-26 — **158 parameters, 117 unset** |
| 3 | Which filters produce the data we need, and which limitations do we accept first? | [`docs/03-mining-criterion-v1.md`](docs/03-mining-criterion-v1.md) | **draft 2026-09-26** — 8 semantic buckets, v1 values grounded in literature. **Not yet pre-registered: 4 decisions open, no mining until dated** |
| 3a | What is each idiom, officially? | [`docs/idiom-analysis.md`](docs/idiom-analysis.md) + [`docs/idiom-schedule.md`](docs/idiom-schedule.md) | done 2026-09-26 — 32 PEPs read from peps.python.org, 4 corrections to the supplied table, 0 mismatches vs our index |
| 3b | The idiom table, polished | [`docs/idiom-table.md`](docs/idiom-table.md) | done 2026-09-26 — 32 idioms in 7 semantic buckets, corrected versions, windows, detection surfaces |
| 3c | What does a mining run iterate over, and what does detection get? | [`docs/04-mining-interface.md`](docs/04-mining-interface.md) | done 2026-09-26 — **per repository, idiom-agnostic**; 3-artifact handoff |
| 4 | Mine the repositories | code + mined instances | not started |

Stage 2 enumerates every knob **before** stage 3 picks values, so an undecided parameter is
visible on the page instead of buried in code. The requirements no existing paper covers:

- ~20 idiom patterns, each tied to a PEP — **one first, tested end to end, then widened**;
- AI-generated versus human-written code;
- dependency and interpreter constraints (what a project *could* have used);
- temporal correctness from commits and pull requests;
- alignment between an idiom's release date and the date the code was written.

## Standing rules

These come from how the rest of this project is run, and they are not negotiable here
either:

1. **Pre-register.** Stage 3 is written and dated before any repository is mined, so the
   filters cannot be tuned to make a result appear.
2. **Every instance is traceable.** Repository URL, commit SHA, file path, line span and
   author date, or it does not enter the benchmark.
3. **Nothing is selected on the outcome.** Filters may use the denominator (does this
   repository give the idiom a chance to appear?), never the numerator (does it use it?).
4. **Cite the source, verbatim.** Any threshold borrowed from a paper is quoted with its
   venue and a link; anything we invent is labelled as ours.
5. **Report what the filters throw away**, with counts, at every stage of the funnel.
