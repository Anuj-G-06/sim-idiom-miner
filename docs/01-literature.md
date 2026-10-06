# Stage 1 — how published work mines GitHub

What the literature actually does, so our criterion borrows deliberately instead of
reinventing. Compiled 2026-09-26 from four parallel searches, all four returned.

**Verification marks.** `✓` = I resolved the DOI at Crossref, or pulled the OpenAlex record,
myself on 2026-09-26. `°` = verified by a research thread against the Semantic Scholar Graph
API on 2026-09-26, not re-checked by hand. `⚠` = peer-reviewed but outside this project's
venue bar (SCAM, JSS, TMLR, Onward!, S&P, CCS), or arXiv-only. Counts differ by source
(Semantic Scholar counts more than OpenAlex, which lags); each count names its source, and
all of them move over time.

**Full citations** for every paper below — authors, date, venue, DOI — are in
[`references.md`](references.md), with BibTeX in [`references.bib`](references.bib). Both were
generated from Crossref and arXiv metadata, not typed by hand.

**Not citable as method:** GH Archive has no peer-reviewed paper — the literature cites it
as a bare URL. Use it as infrastructure, never as a citable method.

**Which reaper text.** Every reaper figure below is read off the open-access PeerJ preprint
(`peerj.preprints.2617v1`, rec. 6 Dec 2016) — pool counts, the eight dimensions, the reference
scores, Tables 2–4. The published EMSE version is paywalled, and neither Crossref nor OpenAlex
serves its abstract, so where secondary sources quote slightly different figures (e.g. a
1,857,423 repo count) **we have not verified them** and do not repeat them. Cite the preprint
tables, which we read.

---

## 1. Choosing a corpus

### Why any gate at all — the base rates

Kalliamvakou et al. sampled 434 of GHTorrent's ~3M repositories (95% CI ±5%) and measured
what GitHub actually contains. These are the numbers that justify filtering:

| measured | value |
|---|---|
| median commits per repository | **6** |
| repositories with fewer than 50 commits | **90%** |
| repositories with a single committer | **67%** |
| repositories that are personal, not collaborative | **71.6%** |
| inactive for 6 months or more | **46%** |
| median active life | **9.9 days** |
| pull requests merged but not recorded as merged | **~40%** |

A corpus assembled without gates is mostly one-person, six-commit, nine-day repositories.

### The papers

| Paper | Venue | Cites | Pool → method | Limitation worth knowing |
|---|---|---|---|---|
| Kalliamvakou et al., *Promises and perils of mining GitHub* ✓° | MSR 2014 (EMSE 2016 companion) | 1,016 (S2) / 788 (OA) | measurement study, not a corpus | Jan-2014 snapshot, measured through GHTorrent, so GHTorrent's gaps propagate |
| Bird et al., *Promises and perils of mining git* ° | MSR 2009 | 340 (S2) | semantics of git itself | History is mutable: commits are reordered, rebased, dropped; author ≠ committer |
| Munaiah et al., *Curating GitHub for engineered software projects* (reaper) ✓° | EMSE 2017 | 427 (S2) / 365 (OA) | GHTorrent dump (2015-04-01) of **16,331,225** repos → 7 languages, non-deleted, non-fork → **2,247,526** → **1,994,977** measured. Scored on **eight dimensions**: architecture, community, continuous integration, documentation, history, issues, licence, unit testing. Validated on **200** hand-labelled repos ✓ | Needed a >200-node cluster for over a month. PHANTOM later measured reaper's organization-trained RF **below a naïve classifier**. Reweighting by variable importance **increased** the engineered count by **22%** (organization) and 2% (utility); the authors say "the thresholds and weights used in the score-based classifier are subjective" and kept theirs as "an acceptable default" ✓ |
| Pickerill et al., *PHANTOM* ✓° | EMSE 2020 | 37 (S2) | 1,786,601 repos, **5 git-log time series** → k-means | Unsupervised, but validated against reaper's labels, so it inherits them |
| Gousios, *The GHTorrent dataset and tool suite* ✓° | MSR 2013 | 604 (S2) | mirrors the event firehose; **no curation by design** | **The service is gone**: `ghtorrent.org` now redirects to an unrelated parked domain (checked 2026-09-26, and that site itself 404s). The `github.com/ghtorrent` org still responds; see §8 |
| Dyer et al., *Boa* ° | ICSE 2013 | 420 (S2) | DSL + MapReduce over **SourceForge only** — 620k+ projects, and Subversion metadata for just the **23k+ Java SVN** projects ✓. GitHub appears only as motivation | Fixed snapshot; users cannot change the inclusion rule. No threats-to-validity section. `boa.cs.iastate.edu` resolves but refuses connections on 80 and 443 (checked from one machine only) |
| Ma et al., *World of Code* ✓° | MSR 2019 / EMSE 2021 | 111 / 75 (S2) | ~73M non-fork repos; **deforked by transitive closure of shared commits**, not GitHub's fork flag | Analytics layer drops giant test commits and empty blobs, which distorts some queries |
| Dabić, Aghajani & Bavota, *Sampling Projects in GitHub* (SEART/GHS) ✓° | MSR 2021 | 226 (S2) / 148 (OA) | **≥10 stars**, 10 languages → 735,669 repos, 25 attributes | **They disown their own threshold**, saying stars are not a good quality proxy and pointing at reaper. Fewer than 5% of Java repos clear 10 stars. Artifact alive and maintained (pushed 2026-03-16) |
| Allamanis, *The adverse effects of code duplication* ✓°⚠ | Onward! 2019 | 358 (S2) / 277 (OA) | near-duplicate detection across 10 corpora | Duplicate-file rates **4.7%–68.7%**; metrics inflated **up to 100%**. File-level only; sub-file clones excluded, and he says the effect would be worse if counted |
| Lopes et al., *DéjàVu: a map of code duplicates on GitHub* ✓° | OOPSLA 2017 | 211 (S2) | 4.5M non-fork projects, 428M files | **Python files: 71% are duplicates** (JS 94%, C++ 73%, Java 40%); 9–31% of projects have ≥80% of their files found elsewhere |
| Nagappan, Zimmermann & Bird, *Diversity in SE research* ✓° | ESEC/FSE 2013 | 197 (S2) / 174 (OA) | sample coverage over 20,028 active Ohloh projects ("≥1 commit and ≥2 committers in the last 12 months"), similarity required across **all 7** dimensions: main language, total LOC, contributors/12mo, churn/12mo, commits/12mo, project age, project activity. Greedy selection: 50 projects (2.5%) → **15.3%** coverage, 392 → 50%, **5,030 → 100%** ✓ | The 207 projects studied across two full years of ICSE+FSE covered **9.15%** of the universe. Their own prescription — report coverage gaps in a "Threats to Validity" section — is the discipline our stage 3 adopts. The replication URL printed in the paper (`sailhome.cs.queensu.ca/replication/representativeness/`) no longer responds |
| Baltes & Ralph, *Sampling in software engineering research* ✓° | EMSE 2022 | 457 (S2) | reviewed 120 articles, 210 sampling stages | A "generalizability crisis": 86 of 120 justified their sample post hoc, by calling it "real-world", "large" or "representative" |
| Gold & Krinke, *Ethics in the mining of software repositories* ✓° | EMSE 2021 | 33 (S2) | 112 MSR Data Showcase papers | The distinction we must respect: **an OSS licence publishes the code, not the repository metadata**. Legal compliance is not ethical sufficiency |
| Vendome et al., *License usage and changes* ° | EMSE 2017 | 56 (S2) | 16,221 Java projects, 1.7M commits | Licences are added, removed and swapped mid-history, so a licence filter applied at HEAD misstates the corpus |

**TypyBench (ICML 2025)** is audited separately in
[`../../reproductions/typybench-icml2025/AUDIT.md`](../../reproductions/typybench-icml2025/AUDIT.md).

### Who actually filtered on stars

Stars are the most-used gate in this literature, so it is worth naming exactly who used them
and how:

| paper / tool | how stars were used | threshold |
|---|---|---|
| **Ray et al.**, FSE 2014 ✓ | ranked by stars, took the **top 50 repositories per language** across 19 languages → 729 projects | implicit; reaper computed it as **≥1,123 stars** over a 1.99M sample |
| **SEART / GHS** (Dabić et al.), MSR 2021 ✓ | the sampling platform's own inclusion rule | **≥10 stars** — while the paper says stars are a poor quality proxy |
| **reaper** (Munaiah et al.) ✓ | did *not* filter on stars — **measured** them as a baseline against 200 hand-labelled repos | tested ≥1,123 / ≥500 / ≥50 / ≥10 |
| **TypyBench**, ICML 2025 | stars feed `S_popularity` in the ranking score, after the hard gates | weight never stated |

Two cautions about the first row. Ray et al. is the origin of "rank by stars and take the
top N", and it is also the paper whose statistics were later **overturned**: Berger et al.
(TOPLAS 2019) reproduced it and cut the languages showing a defect association **from 11 to
4**, with "exceedingly small" practical effect size, concluding the results "undermine the
conclusions of the original study" ✓. Cite Ray for the *sampling scheme* if you must, never
for its findings, and never without Berger.

### The tension we must resolve explicitly

The most-used sampling tool (SEART, ≥10 stars) says in its own paper that stars are a poor
quality proxy and points at reaper; reaper's successor paper shows reaper's own classifier
underperforming a naïve baseline on one configuration. So neither can simply be cited as
authority.

The numbers settle what a star filter actually does.

reaper measured the star threshold directly against 200 manually labelled repositories
(their Table 4; FPR/FNR are the paper's own columns, `NA` where no positive was produced) ✓:

| stars | FPR | FNR | precision | recall | F |
|---|---|---|---|---|---|
| ≥1,123 | 0% | 100% | NA | 0% | NA |
| ≥500 | 0% | 100% | NA | 0% | NA |
| ≥50 | 0% | 89% | 100% | 11% | 20% |
| **≥10** | 1% | 73% | **96%** | **27%** | 42% |

None of reaper's own classifiers beat that precision: the best is the organization-trained
random forest at 91% precision / 41% recall. What they buy over a star gate is **recall**.

The 1,123 figure is not arbitrary: it is what Ray et al.'s "top 50 repositories per language"
scheme works out to over reaper's 1.99M-repo sample — and at that threshold the classifier
misses **every** engineered project in the ground truth.

A star gate is a **precision instrument with terrible recall**: at ≥10 stars almost
everything kept is a real project, and roughly three-quarters of real projects are thrown
away. That is acceptable when we want a clean sample and can afford to lose volume — which
is our situation — but it must be stated that way, not as a quality measure. reaper's own
alternative carries reference scores of **65** (organization definition) and **30**
(utility definition) on a 100-point weighted scale ✓.

A defensible criterion therefore states its own threshold, justifies *having* one from the
base rates above, reports what the threshold discards, and deduplicates regardless.

---

## 2. What counts as one mined instance

| Paper | Venue | Cites (S2 °) | Take |
|---|---|---|---|
| Herzig & Zeller, *The Impact of Tangled Code Changes* | MSR 2013 | 315 | Up to 15% of bug fixes are tangled; **≥16.5% of files wrongly associated** with a change. The main threat to pair mining |
| Tufano et al., *Learning Bug-Fixing Patches in the Wild* | TOSEM 2019 | 467 | The most explicit published filter chain for before/after pairs |
| Zhang et al., *Making Python code idiomatic* (RIdiom) | ESEC/FSE 2022 | 37 | Our own problem: 9 idioms as AST patterns, behaviour-preserving rewrites, validated by 90 pull requests to 84 projects |
| Tsantalis et al., *RefactoringMiner* / *2.0* | ICSE 2018 / TSE | 335 / 183 | The accuracy bar (99.6% precision) — and **Java only** |
| Silva & Valente, *RefDiff* / *2.0* | MSR 2017 / TSE 2021 | 149 / 85 | Java, C, JavaScript. **No Python** |
| Atwi et al., *PyRef* ⚠ | SCAM 2021 | 29 | The only published Python-native refactoring detector: precision 89.6%, recall 76.1%, method-level only |
| Dilhara et al., *Repetitive Code Changes in Python ML Systems* | ICSE 2022 | 41 | Python change graphs at scale; the strongest Python substrate available |
| Jimenez et al., *SWE-bench* | ICLR 2024 | 3,871 | Execution-gated instance construction from pull requests |
| Aleithan et al., *SWE-Bench+* ⚠ | arXiv 2024 | 117 | ~33% of passing patches had the answer in the issue; ~31% passed on weak tests |
| Just et al., *Defects4J*; Widyasari et al., *BugsInPy* | ISSTA 2014 / FSE 2020 | 1,814 / 203 | Minimisation: strip unrelated edits before accepting an instance |
| Śliwerski et al., *SZZ*; Rosa et al., *Developer-Informed Oracle* | MSR 2005 / ICSE 2021 | 1,112 / 61 | Fix-to-cause linking, and its ceiling: best F1 0.64 |
| Islam et al., *PyMigBench* | MSR 2023 ✓ | 14 | Python library migrations from paired dependency-file edits |

**The Python gap.** Measured accuracy exists almost entirely for Java. For Python: PyRef
(method-level, ~90/76), a transpiling RefactoringMiner adaptation measured by others at
~72/50, and R-CPATMiner. **The filtering discipline ports; the tools mostly do not.**

---

## 3. Getting time right

| Paper | Venue | Cites (S2 °) | Take |
|---|---|---|---|
| Dyer et al., *Actual and potential usage of Java language features* ✓ | ICSE 2014 | 120 | The precedent for our design: count sites where a feature **could** have been used, and track conversion after each release |
| Asaduzzaman et al., *LHDiff* ✓ | ICSM 2013 | 51 | `git blame -M -n` correct on 92.5% / 72.4% / 53.7% of lines; by edit type, **2.1% on reformatting splits, 0% on renamings** |
| Grund et al., *CodeShovel* ✓ | ICSE 2021 | 47 | Method histories at 90% recall / 99% precision, against 41–63% for `git log -L` |
| German et al., *cregit* | EMSE 2019 | 18 | Token-level blame that survives reformatting |
| Flint, Chauhan & Dyer, *Escaping the Time Pit* ✓ | MSR 2021 | 15 | Use **author date**; drop epoch-0 and out-of-order commits; treat `git-svn-id`, `Change-Id`, `rebase_source` as skew markers |
| Campos Neto et al., *Impact of refactoring on SZZ* | SANER 2018 | 115 | 6.5% of SZZ-flagged lines are refactorings; 19.9% of fix-removed lines are refactoring-related |
| Peng et al., *Configuration Issues in the Python PyPI Ecosystem* ✓ | ICSE 2024 | 15 | Declared versions are not ground truth: 54% of releases have potential issues, **68% invisible to version-level checks** |
| Nie et al., *Evaluation Methodologies on Code Summarization* | ACL 2022 | 23 | Time-segmented splitting; mixed-project evaluation is always inflated |
| Falessi et al., *Preserving order of data* | EMSE 2020 | 51 | Walk-forward beats k-fold and bootstrap on AUC and bias |
| Jimenez et al., *Real-world labelling* | ESEC/FSE 2019 | 89 | Later-knowable labels collapse MCC from 0.77 to 0.08 |
| Jain et al., *LiveCodeBench* | ICLR 2025 | 2,177 | Date-tag every item; score only on items released after a model's cutoff |
| Riddell et al., *Quantifying Contamination* | ACL 2024 | 89 | De-contamination drops of 34–83% relative |
| Al-Kaswan et al., *Traces of Memorisation* | ICSE 2024 | 61 | 47% extraction rate from an open 16B code model on vulnerable samples |
| McIntosh & Kamei, *Fix-Inducing Changes a Moving Target?* | TSE 2018 | 225 | Models decay within a year; re-window periodically |

---

## 4. AI-written versus human-written code

| Paper / dataset | Venue | Cites | Take |
|---|---|---|---|
| Robbes et al., *Heuristics for Mining Coding Agent Activity* ✓ | MSR 2026 | 16 (S2 °) | The catalogue of real signals: `Co-authored-by: Copilot`, agent email domains, `CLAUDE.md`, `.cursor/`, branch prefixes. **~40% of agent-using projects leave no commit-level signal; ~20% gitignore the config files** |
| Li, Zhang & Hassan, *AIDev* ✓ | MSR 2026 | 30 (S2 °) | ~932k agent-authored pull requests over ~116k repositories — a ready positive set |
| Xu et al., *Perplexity in Detecting LLM-Generated Code* ✓ | TOSEM | 6 (OA) | AUC 87.8% above 50 LOC → **69.8% below 20 LOC**, and **~64% on Python** |
| Shi et al., *Between Lines of Code* (DetectCodeGPT) ✓ | ICSE 2025 | 58 (S2 °) / 15 (OA) | Best zero-shot on code: AUROC 0.83, needs white-box logits |
| Suh et al., *How Far Are We?* ✓ | ICSE 2025 | 38 (S2 °) | Off-the-shelf detectors mostly below 0.60 accuracy |
| Golzadeh et al., *BoDeGHa* ⚠; Dey et al., *BIMAN* | JSS 2021 / MSR 2020 | 103 / 98 (S2 °) | Bot filtering: F1 0.98 (needs ≥10 comments); commit-based AUC 0.90 |
| Borg et al., *Echoes of AI* ⚠ | EMSE 2026 (**disputed** — the preprint says registered report, in-principle acceptance at **ICSME 2025**) | 12 (S2 °) | 151 participants: large speed gain, **no significant maintainability difference** |
| Kocetkov et al., *The Stack*; Li et al., *StarCoder* ⚠ | TMLR 2023 | 506 / 1,327 (S2 °) | Hygiene rules: MinHash-LSH near-dedup, alphabetic-character filters, licence allowlist |

**Verdict.** Per-instance labelling is not defensible at 1–5 lines of Python. Use
positive-unlabelled: a metadata-built AI-positive subset, everything else explicitly
*unlabelled* rather than "human", with a date split as the exposure proxy. Industry claims
about AI doubling code churn are not peer-reviewed and must not be cited.

---

## 5. Thresholds other people used

The input to stage 3.

| Source | Filter | Threshold |
|---|---|---|
| SEART (MSR 2021) | stars | **≥10** (excludes ~95% of Java repos); 735,669 repos, snapshot 2021-01-28 |
| reaper (EMSE 2017) | dimensions | **8**: architecture, community, CI, documentation, history, issues, licence, unit testing. Score-based cut at **65/100** (organization) or **30/100** (utility) |
| reaper (EMSE 2017) | classifier accuracy | organization-trained: score-based 83%/68%, RF **91%/41%**. utility-trained: score-based 53%/99%, RF **82%/83%** (precision/recall, preprint Tables 2–3) |
| reaper (EMSE 2017) | stars, measured | ≥10 → precision **96%**, recall **27%**; ≥50 → 100%/11%; ≥1,123 → misses everything (preprint Table 4). A star gate buys precision and throws away three-quarters of real projects |
| PHANTOM (EMSE 2020) | git-log time series | 5 measures, cluster threshold 0.75–0.95; precision ≤0.87, recall 0.94; 1.79M repos in 21.5 days on one PC |
| World of Code (MSR 2019) | forks | transitive closure of shared commits, not GitHub's fork flag |
| Allamanis (Onward! 2019) | near-duplicates | Jaccard **0.8** on identifiers, **0.7** on all tokens; files >20 identifier+literal tokens |
| DéjàVu (OOPSLA 2017) | near-duplicates | SourcererCC at **80% token similarity**; files ≥50 tokens; non-fork only. Corpus **includes Python** (with Java, C++, JS): 4.5M projects, 428M files, 70% clones overall ✓ |
| The Stack ⚠ | near-duplicates | MinHash 256 permutations, Jaccard ≥0.85 (removed ~40% of files) |
| StarCoder ⚠ | junk files | drop files <25% alphabetic characters; lines <1,000 chars; 5-gram MinHash at Jaccard 0.7 |
| TypyBench (ICML 2025) | corpus gates | ≤1.5M tokens; ≥30 Python files; ≥50% typed functions; valid mypy config; top 50 by score |
| Tufano (TOSEM 2019) | candidate pairs | message matches (fix\|solve) and (bug\|issue\|problem\|error); ≤5 files changed; drop pairs identical after abstraction; drop >100 AST actions |
| SWE-bench (ICLR 2024) | instance validity | merged PR **and** resolves an issue **and** touches tests **and** installs **and** ≥1 fail-to-pass test |
| Defects4J / BugsInPy | instance validity | fix minimised; ≥1 triggering test; deterministic |
| PyRef ⚠ (SCAM 2021) | commits | merge commits excluded; changed `.py` files only |
| MA-SZZ (TSE 2017) | commits | exclude merges, branch changes, property changes |
| R-SZZ (ICSE 2021) | candidates | drop candidates dated after the issue opened; keep the latest |
| Flint (MSR 2021) | timestamps | author date; drop timestamp <1; dropping ≤2013-12-31 removes 98.28% of out-of-order commits |
| Nagappan (FSE 2013) | universe | ≥1 commit **and** ≥2 committers in the last 12 months (Sands' definition; 20,028 active Ohloh projects); coverage reported against that universe, similarity required on all 7 dimensions |
| Vendome (EMSE 2017) | licences | evaluate over full history, not at HEAD |
| Nie (ACL 2022) | splitting | segment by time at a stated τ; deduplicate before splitting |

---

## 6. What nobody covers — where our contribution sits

1. **No per-file feature-availability gating.** Dyer et al. count potential usage, but no
   peer-reviewed work conditions a judgement on whether the idiom existed when the line was
   written. That is what SIM's age-fair scoring does. "We found none" is a claim to defend,
   not proof.
2. **Python measurement is thin**: one method-level refactoring detector, one change-graph
   miner, one idiom tool, against a Java literature with oracles and 99% precision claims.
3. **Idiom-granularity AI attribution is unsolved**, and will stay so without generator
   cooperation.
4. **Selection on the outcome is common and rarely named.** TypyBench's ≥50%-typed gate is
   defensible for type inference; the same move would invalidate an adoption study.
5. **Duplication is severe and language-dependent**, and most idiom studies do not report
   deduplicating at all. DéjàVu measured 4.5M non-fork projects / 428M files across Java,
   C++, Python and JavaScript: **70% of files on GitHub are clones**, but the spread by
   language is enormous — JavaScript **6%** distinct, Java **60%** distinct ✓. We have *not*
   verified a Python-specific rate; get it from their per-language table before quoting one.

## 7. Candidate rules for stage 3

Draft. Stage 3 pre-registers the final list, with thresholds, before anything is mined.

1. Gate on cheap metadata first, rank second; publish the weights and the candidate list.
2. Justify having a threshold from the measured base rates, and state ours rather than
   inheriting "≥10 stars" or reaper uncritically — both are contested on the record.
3. Exclude forks by shared-commit closure, not GitHub's flag; exclude mirrors and
   non-software repositories.
4. Deduplicate at file and fragment level before any split or count, and report the rate.
5. Pin every repository to a commit SHA; record URL, SHA, path, line span and author date.
6. Use author dates; drop epoch-0, future and out-of-order commits; flag skew markers.
7. Do not date a line with plain `git blame` alone: use a reformat-robust method, or report
   the measured error rate as a limitation.
8. Exclude merge commits; exclude or untangle multi-purpose commits.
9. Validate the interpreter floor at source level, not from `requires-python` alone.
10. Count potential sites, not just actual uses, and exclude sites predating the idiom.
11. Build the AI-positive set from metadata; label everything else unlabelled, not human.
12. Treat repository metadata as personal data even when the code is openly licensed, and
    check licences over history rather than at HEAD.
13. Split evaluation by date; report contamination rather than asserting its absence.
14. Report the funnel: how many candidates each filter removed.

---

## 8. Which artifacts still exist

Stage 1 is also a reproducibility check: a method we cannot re-run is a method we can only
quote. Checked by hand on 2026-09-26 from one machine (`github.com` returned 200 in the same
sweep, so a failure below is not a dead local network — but it is one vantage point, and a
university firewall can look like a dead host).

| artifact | URL | result |
|---|---|---|
| reaper code | `github.com/RepoReapers/reaper` | **200** — live |
| SEART GHS | `seart-ghs.si.usi.ch` | **200** — live |
| GHTorrent | `ghtorrent.org` | domain **lost**: redirects to an unrelated commercial site, which then 404s. The `github.com/ghtorrent` org still returns 200 |
| Nagappan replication (R) | `sailhome.cs.queensu.ca/replication/representativeness/` | connection timed out |
| Boa | `boa.cs.iastate.edu` | resolves, refuses connections on 80 and 443 |

Consequence for stage 4: of the corpus-construction methods above, only **reaper** and
**SEART** can be re-executed rather than re-implemented. Anything we take from Boa,
GHTorrent or the Ohloh work is a design idea we rebuild ourselves, and must be cited that
way.
