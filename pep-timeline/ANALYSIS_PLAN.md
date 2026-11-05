# Pre-registered analysis plan

Written 2026-09-18, **before** any test below was run. Descriptive layers (counts,
medians, the time index) were already computed; no hypothesis test, model fit or
commit-message analysis had been run. Results are reported whatever their direction,
and a hypothesis that fails its criterion is reported as not supported — in the same
place and at the same prominence as one that passes.

Significance level: two-sided α = 0.05 throughout. With ~10 tests, a Holm correction
is applied to the family H1–H9 and both raw and adjusted p-values are shown. Effect
sizes with 95% intervals are the primary output; p-values are secondary.

## A. Semantics of commit events (NLTK) — decided before looking at message text

The question is whether commit *messages* can tell a real decision from bookkeeping,
so that event definitions come from what the commits say, not from my assumptions.

1. **Split.** Development set = commits authored before 2015-01-01; held-out set =
   2015-01-01 onward. Every lexicon choice is made on the development set only.
2. **Pipeline (NLTK).** Strip `PEP NNN:` prefixes, PR references `(#1234)` and URLs;
   `word_tokenize`; lowercase; stopwords removed for frequency work (kept for
   phrase work); WordNet lemmatisation with POS tags from the perceptron tagger;
   frequency distributions of lead verbs; bigram collocations ranked by likelihood
   ratio; keyword-in-context for candidate decision terms.
3. **Intent lexicon.** Built from development-set frequencies and collocations only.
4. **Validation against ground truth.** Ground truth = the header diff (did this
   commit change a `Status:` line, and to what). Report precision, recall and F1 of
   message-based detection of status-changing commits on the held-out set.
5. **How semantics get framed.** If held-out F1 ≥ 0.8, message intent is used to
   label events (decision vs bookkeeping). If F1 < 0.8, messages are treated as
   unreliable and events are defined by the diff alone; message intent is then used
   only descriptively. Either way the result is reported.
6. **Bookkeeping sweeps.** A commit that records decisions for ≥ 5 PEPs is a sweep.
   Timing statistics are reported with and without sweep-recorded decisions.

## B. Hypotheses

| id | hypothesis | test | supported if |
|---|---|---|---|
| H1 | Annual PEP creation has a monotonic trend, 2001–2025 | Mann–Kendall (Kendall τ vs year), Theil–Sen slope; Poisson/NB GLM rate ratio per decade | p < 0.05 after Holm |
| H2 | Among decided Standards Track PEPs, P(accepted) changes with creation year | logistic regression, per-decade odds ratio; primary excludes cohorts > 25% undecided | OR 95% CI excludes 1 |
| H3 | Time from creation to decision differs across creation eras (2000–06, 2007–12, 2013–18, 2019–26) | Kaplan–Meier + multi-group log-rank; open PEPs censored; sensitivity without sweep decisions | log-rank p < 0.05 |
| H4 | Outcomes differ between decisions recorded before Guido's 2018-07-12 "Transfer of power" and after the first Steering Council vote closed (2019-02-04) | Fisher exact on acceptance; log-rank on decision time for PEPs created in each era | p < 0.05; reported as association only (confounded with time) |
| H5 | Acceptances cluster before feature freeze (annual-cycle era, 3.9+) | days from acceptance to the next feature freeze vs uniform on the cycle; one-sample KS | p < 0.05 |
| H6 | Commit messages reliably flag status changes | held-out F1 of the lexicon classifier (plan A) | F1 ≥ 0.8 |
| H7 | More pre-decision revision (commits) is associated with acceptance, controlling for era | logistic regression accepted ~ log1p(commits before decision) + era | OR 95% CI excludes 1 (reverse causation noted either way) |
| H8 | Adoption became faster for later idioms: time from Python release to first use in a repo decreases with release year | per-idiom Kaplan–Meier median time to first use (repos not yet using censored); Spearman ρ vs release date | p < 0.05 (exploratory: ~17 idioms) |
| H9 | Syntax idioms are first used after the repo's `requires-python` floor admits them | share of first uses at or after gate-open, Wilson 95% CI; annotation-only idioms analysed separately because of `from __future__ import annotations` (PEP 563; PEP 585 states this explicitly for 3.7+) | lower CI bound > 0.5 |

## C. Change points and seasonality (descriptive, no hypothesis)

* Monthly PEP creations and monthly commits to python/peps: exact optimal
  partitioning with a Poisson segment cost, BIC penalty, minimum segment 12 months.
  Change points are reported with a penalty-sensitivity table (0.5×, 1×, 2× BIC).
  They are **not** matched to events after the fact to tell a story; the nearest
  documented event and its distance are listed, nothing more.
* Month-of-year distribution of PEP creation: χ² against a days-in-month-weighted
  uniform.

## D. Forecasts (bonus)

* 2026 full-year and 2027 PEP counts: Poisson/NB models on 2001–2025 with the
  2026 partial year handled by an empirical year-to-date fraction; 80% and 95%
  intervals; rolling-origin backtest (2012–2025) against a naive last-value and a
  5-year-mean baseline, reported as MAE. A model that does not beat the baselines
  is reported as such, and the baseline is shown instead.
* Open PEPs: cumulative incidence of acceptance / rejection with competing risks
  (Aalen–Johansen), fitted on decided and censored ST PEPs.
* Idiom adoption: analog projection for recent idioms from older idioms'
  trajectories, shown as a spread across analogs, never a single line.
