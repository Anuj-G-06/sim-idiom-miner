# What to read now, and in what order

Compiled 2026-09-26 from [`01-literature.md`](01-literature.md). That document surveys ~45
papers; this one says which of them you should actually sit down with **before stage 2 is
written**, and what to take from each.

The ordering principle: a paper earns a slot here only if reading it **changes a decision we
are about to make**. Everything else is reference material — look it up when you hit the
problem, not before.

The five decisions in front of us:

| # | decision | decided in |
|---|---|---|
| D1 | What is the denominator — do we count uses, or sites where the idiom *could* have been used? | stage 2 |
| D2 | Which repositories enter the pool, and what does that gate throw away? | stage 3 |
| D3 | How do we date a line of code, and how wrong is that date? | stage 2/3 |
| D4 | What counts as one mined instance, and when is a commit too tangled to use? | stage 3 |
| D5 | How do we treat AI-written code without pretending we can detect it? | stage 2 |

The **measured on** column matters more than it looks. We mine Python only, so a number
measured on Java is a hypothesis for us, not a finding — see
[§Does anything transport from Java?](#does-anything-transport-from-java) at the bottom.

---

## Tier 0 — this week, before writing stage 2

Six items, roughly a day and a half. Only **one** of them is Java-bound.

| # | read | measured on | why now | extract |
|---|---|---|---|---|
| 0 | **our own** [`typybench-icml2025/AUDIT.md`](../reproductions/typybench-icml2025/AUDIT.md) | **Python** | 10 minutes, and it is the closest published work to our task | what an unreproducible criterion looks like from the outside |
| 1 | **Dyer et al., *Actual and potential usage of Java language features*** (ICSE 2014) | **Java** | **D1.** The direct precedent for our design — count sites where a feature *could* have been used, track conversion after release. Read it for the **design only**; skip the results tables | their definition of a "potential use" site, and how they handle a file that predates the feature |
| 2 | **Kalliamvakou et al., *Promises and perils of mining GitHub*** (MSR 2014 / EMSE 2016) | GitHub-level, **language-agnostic** | **D2.** The base rates that justify having any gate at all. Cheapest high-value read in the field | the perils list; which of the 13 apply to Python idiom mining specifically |
| 3 | **Munaiah et al., *reaper*** (PeerJ preprint 2617v1 — **not** the paywalled EMSE version) | 7 languages, **Python included** ✓ | **D2.** The only paper that measures what a repository gate costs you. §4 and Tables 2–4 only, ~30 min | Table 4: ≥10 stars = 96% precision, **27% recall**. That row decides how we justify our threshold |
| 4 | **Flint, Chauhan & Dyer, *Escaping the Time Pit*** (MSR 2021) | VCS-level, **language-agnostic** | **D3.** Our central claim is temporal, and commit timestamps are dirtier than anyone expects | author vs committer date; the skew markers (`git-svn-id`, `Change-Id`, `rebase_source`) |
| 5 | **Allamanis, *Adverse Effects of Code Duplication*** (Onward! 2019) + skim **DéjàVu** (OOPSLA 2017) | DéjàVu covers **Python** (+ Java, C++, JS) ✓ | **D2/D4.** 70% of files on GitHub are clones. Deduplicate wrong and every adoption count we publish is inflated | the Jaccard thresholds (0.8 identifiers / 0.7 tokens), *when* in the pipeline to dedup, and the per-language table |

So: five of six are either Python-inclusive or language-independent. The Java one is on the
list for its study design, which is the thing we are copying.

---

## Tier 1 — while stage 3 is drafted

| read | measured on | for |
|---|---|---|
| **Zhang et al., *Making Python code idiomatic* (RIdiom)**, ESEC/FSE 2022 | **Python** | **D1/D4.** Our own problem, 9 idioms as AST patterns. We hold the replication package — read the paper against the code |
| **Herzig & Zeller, *The Impact of Tangled Code Changes***, MSR 2013 | **Java** | **D4.** ≥16.5% of files wrongly associated with a change. Take the threat, treat the magnitude as untested for Python |
| **Asaduzzaman et al., *LHDiff*** (ICSM 2013) + **Grund et al., *CodeShovel*** (ICSE 2021) | CodeShovel is **Java**; LHDiff's corpus we have not checked | **D3.** LHDiff's per-edit-type table: `git blame` is **2.1%** correct on reformatting splits, **0%** on renamings |
| **Peng et al., *Configuration Issues in the PyPI Ecosystem***, ICSE 2024 | **Python / PyPI** | **D1.** Our "could this project have used the idiom?" gate depends on interpreter version — and 68% of issues are invisible to version-level checks. `requires-python` is not ground truth |
| **Robbes et al., *Heuristics for Mining Coding Agent Activity*** + **Li et al., *AIDev***, MSR 2026 | commit metadata, **language-agnostic** | **D5.** The only defensible substrate for the AI dimension. ~40% of agent-using projects leave no commit-level trace |
| **Xu et al., *Perplexity in Detecting LLM-Generated Code*** (TOSEM) — numbers only | reports **Python** separately ✓ | **D5.** ~64% AUC on Python; 69.8% below 20 LOC. This is why we do not label per instance |
| **Horikawa et al., *Agent or Human? Detecting Commits by AI Coding Agents in the Absence of Authorship Signatures***, preprint, arXiv 2610.36229v1 (October 2026). Read pp. 1 to 9 and 15 to 18 on 5 November 2026; RQ2 and RQ3 results not read | 7.8M default-branch commits, **multi-language** | **D5.** Signature-free detection reaches AUC 0.859 but precision at most 0.332 at the real agent share (5.9%), falls to 0.524 on an unseen agent, and drifts by month. Why tier 3 is not built ([`09-ai-authorship.md`](09-ai-authorship.md)) |

---

## Tier 2 — reference, not reading

Open these when the specific problem arrives:

- **SEART GHS** (MSR 2021) and **PHANTOM** (EMSE 2020) — choosing the sampling frame.
- **World of Code** (MSR 2019) — excluding forks properly (shared-commit closure, not the flag).
- **SWE-bench** (ICLR 2024) with **SWE-bench+** (arXiv 2024) as its corrective — instance
  validity gates. Read them as a pair or not at all. Both are **Python**.
- **Nie et al.** (ACL 2022), **Falessi et al.** (EMSE 2020), **Jimenez et al.** (ESEC/FSE 2019)
  — designing the evaluation split.
- **Tufano et al.** (TOSEM 2019) — the most explicit published before/after pair filter chain.
- **PyRef** (SCAM 2021), **Dilhara et al.** (ICSE 2022) — the two Python-native substrates.

## Not worth your time right now

Stated so nobody re-derives this:

- **RefactoringMiner / RefDiff** — 99.6% precision, **Java**. The tools do not run on Python
  and the precision claim does not transfer. Read only if we decide to port rather than use
  PyRef.
- **Boa** (ICSE 2013) — SourceForge only (620k+ projects, 23k+ Java SVN repos); GitHub appears
  only as motivation, and `boa.cs.iastate.edu` refuses connections.
- **GHTorrent** (MSR 2013) — the dataset behind much of this literature, but the service is
  gone. Read only to understand what older papers' samples inherited.
- **The Stack / StarCoder** — skim the filtering appendix for hygiene rules; the rest is model
  training.
- **Nagappan et al., *Diversity in SE research*** (ESEC/FSE 2013) — the idea (report coverage
  against a stated universe) is worth one paragraph and we have already taken it; the Ohloh
  universe and the R implementation are both gone.

---

## Does anything transport from Java?

A paper gives you two separable things, and they transport very differently.

**A design transports. A number does not.** The evidence for the second half is inside our own
reading list. DéjàVu measured one construct — file duplication — across four languages in one
corpus with one method, and got **6% distinct files in JavaScript against 60% in Java** ✓. Same
question, same tool, same year, a tenfold spread. Any duplication threshold we inherited from a
Java result would be a guess dressed as a citation. The same pattern shows up in tooling:
RefactoringMiner reports 99.6% precision on Java; PyRef, doing the analogous job on Python,
measures **89.6% precision / 76.1% recall**.

So the honest answer to "can we leverage a correlation with the Java results" is: **not as
evidence.** There are three things we can legitimately do with them.

1. **Turn a Java finding into a pre-registered hypothesis.** If Dyer's Java work finds that
   adoption of a released feature lags by years and concentrates in new files rather than
   retrofitted ones, we write that down in stage 3 as a directional prediction *before* mining.
   That is leverage against fishing — it constrains us — not support for a conclusion.
2. **Buy comparability deliberately.** If we mirror Dyer's construct (potential-use sites,
   post-release conversion) rather than inventing our own, then our Python numbers land next to
   theirs and any divergence is itself a result. That is an argument for reading the Java design
   *closely*, and the main reason item 1 survives on this list.
3. **Inherit the threat catalogue.** Tangled commits, timestamp skew, fork contamination and
   near-duplicates are properties of Git and of GitHub, not of Java. The threats transport
   whole; only their magnitudes need re-measuring.

**And three things are Python-specific that no paper above handles**, which is roughly where
our contribution sits:

- **`from __future__ import`.** A file can legally use a feature *before* the release that makes
  it default (`annotations`, `generator_stop`, and historically `print_function`, `division`).
  Java's source level has no equivalent, so Dyer never had to model a file that opts into the
  future. Our availability gate must read the `__future__` imports, not just the version.
- **Backports on PyPI.** `typing_extensions`, the `dataclasses` backport, `importlib_metadata`
  — a project on an old interpreter may still have had the idiom available through a dependency.
  "Could have used it" is a dependency question in Python, not only a version question.
- **No declared language level.** Java projects state their source level in the build file.
  Python's nearest equivalent, `requires-python`, is exactly what Peng et al. showed to be
  unreliable — which is why that paper is in Tier 1 rather than Tier 2.

**Practical consequence for stage 3:** every threshold in that document carries the language it
was measured on, in its own column. Where the only measurement is Java, the row says so and the
threshold is ours to justify, not theirs to lend.
