# To do

Ordered by priority, and within each priority in the order to work in. Each item links its issue,
which holds the evidence and a checklist. Updated 2026-10-28 after the second audit of run 1:
37 open issues.

## Before the next run

These change what a run measures, so fixing them first keeps the next run clean: #34 (floors by
first-parent order), #21 (rules that match far more than their idiom), #36 (parse failures), the
PEPs the parser cannot see (#37), symlinks (#41), path quoting (#40), line endings for checksums
(#43) and `sim dataset` loading no rules (#29).

## High: could change run 1's conclusions

1. Place floors by first-parent commit order, read from each commit's tree (#34). Every
   allowed-based figure depends on it.
2. Audit the agent rules that fire in every repository or disagree between runs, and fix their
   version metadata (#21, the concrete part of #7).
3. Record the PEP-level definitions as an exploratory amendment to `docs/08-run-1.md` and run the
   sensitivity checks (#22).
4. Intervals for every PEP figure, bootstrapping over projects (#23).
5. Tell legacy code from code with no place for the PEP: old-form rules for the remaining PEPs and
   adoption depth (#24).
6. Separate human-written from AI-written code: write up the literature review as
   `docs/09-ai-authorship.md`, amend criterion B6, then the three tiers (#25).
7. Grow the corpus where it is thin: pilot the floor-stratified search, then add about 80 active
   repositories declaring Python 3.12 or later (#26).
8. Measure detector accuracy for every idiom (#7).

## Medium: weakens a claim or a figure

1. Report hit status by form, so an old form allowed by its floor is not read as modern (#35).
2. Classify the 3.6% of file versions that do not parse: Python 2 against newer syntax (#36).
3. Record which PEPs the parser can see, and mark the rest (#37).
4. Check declared floors against a hand-read sample (#27).
5. Paper figures from run 1's tables; two draft captions disagree with the data (#28).
6. A citable snapshot id (#12).
7. Finish the corpus: re-run `sim benchmark` once #29 is fixed, and confirm the funnel (#13).
8. Corpus gaps: non-software repositories and the unvalidated star gate (#14).
9. Precision of the earlier rule set (#6), duplicated detection rules (#9), evaluation (#10) and
   the pairing baseline (#5).

## Low: engineering and process

1. `sim dataset` loads zero rules and would overwrite `processed/instances.jsonl` (#29).
2. Symlinked `.py` files are measured as code (#41).
3. Non-ASCII paths would be dropped by git's path quoting (#40).
4. Write tables with `\n` line endings everywhere (#43).
5. CI that runs the tests (#44).
6. End-to-end tests for profile, tables and the notebooks (#30).
7. Check the CLI and Python engines agree on every rule (#48).
8. `py_files_total` and the other running totals in commit rows (#42).
9. State the measurement scope: `.pyi` stubs and notebooks (#38).
10. Compare rule runs on presence, not raw hit totals (#39).
11. Reproduction steps, in the README and the run definition, and a data archive for run 1 (#31).
12. Pseudonymise author names and emails before any release (#46).
13. Keep executed notebooks from growing the repository (#47).
14. `[build-system]` in `pyproject.toml` (#32).
15. The test for a module that was never committed (#45).
16. Dataset schema (#8) and splits by repository (#11).

## Done

- Run 1 (#33, merged 2026-10-27 after #19 and #20): all 188 pinned repositories measured at their
  pins, scanned with the 671 rules of the eight agent runs, and profiled per time and over each
  whole history, with every check passing. The analysis is in `notebooks/run1_profile.ipynb` and
  `notebooks/run1_peps.ipynb`.
