# To do

Ordered by priority, and within each priority in the order to work in. Each item links its issue,
which holds the evidence and a checklist. Updated 2026-10-27, after run 1.

## Waiting on a person

- Merge #19, then #20, then #33 (run 1). All three merge cleanly; `main` has not moved since they
  branched. The merges were left for review.

## High: could change run 1's conclusions

1. Audit the agent rules that fire in every repository or disagree between runs, and fix their
   version metadata (#21, the concrete part of #7).
2. Record the PEP-level definitions as an exploratory amendment to `docs/08-run-1.md` and run the
   sensitivity checks (#22).
3. Intervals for every PEP figure, bootstrapping over projects (#23).
4. Tell legacy code from code with no place for the PEP: old-form rules for the remaining PEPs and
   adoption depth (#24).
5. Separate human-written from AI-written code: write up the literature review as
   `docs/09-ai-authorship.md`, amend criterion B6, then the three tiers (#25).
6. Grow the corpus where it is thin: pilot the floor-stratified search, then add about 80 active
   repositories declaring Python 3.12 or later (#26).
7. Measure detector accuracy for every idiom (#7).

## Medium: weakens a claim or a figure

8. Check declared floors against a hand-read sample (#27).
9. Paper figures from run 1's tables; two draft captions disagree with the data (#28).
10. A citable snapshot id (#12).
11. Finish the corpus: re-run `sim benchmark` once #29 is fixed, and confirm the funnel (#13).
12. Corpus gaps: non-software repositories and the unvalidated star gate (#14).
13. Precision of the earlier rule set (#6), duplicated detection rules (#9), evaluation (#10) and
    the pairing baseline (#5).

## Low: engineering and process

14. `sim dataset` loads zero rules and would overwrite `processed/instances.jsonl` (#29).
15. End-to-end tests for profile, tables and the notebooks (#30).
16. Reproduction steps and a data archive for run 1 (#31).
17. `[build-system]` in `pyproject.toml` (#32).
18. Dataset schema (#8) and splits by repository (#11).

## Done

- Run 1 (#33): all 188 pinned repositories measured at their pins, scanned with the 671 rules of
  the eight agent runs, and profiled per time and over each whole history, with every check
  passing. The analysis is in `notebooks/run1_profile.ipynb` and `notebooks/run1_peps.ipynb`.
