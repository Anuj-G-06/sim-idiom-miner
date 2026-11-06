# To do

Ordered by priority, and within each priority in the order to work in. Each item links its issue,
which holds the evidence and a checklist. The second audit of run 1 (28 October) added #34 to #48.
Updated 6 November: the corpus run (#57) has finished blocks 1 to 3, with #40 and #64 fixed on
the way.

## The corpus run (#57)

Blocks 1 to 3 are done (`docs/11-corpus.md`): 2,000 repositories pinned, cloned, measured,
collected, scanned with the nine rule runs, and read by the baseline tools. Next:

1. Scan again, with the fix of #64, the repositories where Defender blocked a file version, and
   scan the two long repositories that joined the tables after the scan.
2. Blocks 4 and 5: the profile, the flow and the stock, IdiomBench version 2 (with version 1
   tagged `v1` on the Hub first), and the figures fixed in `docs/12-corpus-analysis.md`.
3. Retrain design A of docs/09 on the corpus, once bitwire-it/ipblocklist's line counts are in.

The rules match names without resolving imports (#67). Aditya is adding that to the miner, and
the counts of name-based idioms may change with it. Symlinks (#41) and line endings (#43) are
known limits of this run.

## High: could change run 1's conclusions

1. Audit the agent rules that fire in every repository or disagree between runs, and fix their
   version metadata (#21, the concrete part of #7).
2. Record the PEP-level definitions as an exploratory amendment to `docs/08-run-1.md` and run the
   sensitivity checks (#22).
3. Intervals for every PEP figure, bootstrapping over projects (#23).
4. Tell legacy code from code with no place for the PEP: old-form rules for the remaining PEPs and
   adoption depth (#24).
5. Separate human-written from AI-written code (#25). The parameters are fixed in
   `docs/09-ai-authorship.md`, the pilot is labelled, and design A of tier 3 passed its test.
   Next: retrain it on the corpus (above).
6. Measure detector accuracy for every idiom (#7), including how often a name-based match
   resolves to the import its idiom means (#67).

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
3. Write tables with `\n` line endings everywhere (#43).
4. CI that runs the tests (#44).
5. End-to-end tests for profile, tables and the notebooks (#30).
6. Check the CLI and Python engines agree on every rule (#48).
7. `py_files_total` and the other running totals in commit rows (#42).
8. State the measurement scope: `.pyi` stubs and notebooks (#38).
9. Compare rule runs on presence, not raw hit totals (#39).
10. Reproduction steps, in the README and the run definition, and a data archive for run 1 (#31).
11. Pseudonymise author names and emails before any release (#46).
12. Keep executed notebooks from growing the repository (#47).
13. `[build-system]` in `pyproject.toml` (#32).
14. The test for a module that was never committed (#45).
15. Dataset schema (#8) and splits by repository (#11).

## Done

- Non-ASCII paths, which git's quoting hid from `measure` and the collectors (#40, 6 November).
- Files Windows Defender blocks: read back, marked unread and left out, never counted as empty
  (#64, 6 November).
- Run 1 (#33, merged 2026-10-27 after #19 and #20): all 188 pinned repositories measured at their
  pins, scanned with the 671 rules of the eight agent runs, and profiled per time and over each
  whole history, with every check passing. The analysis is in `notebooks/run1_profile.ipynb` and
  `notebooks/run1_peps.ipynb`.
