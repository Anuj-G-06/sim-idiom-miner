# Repo selection methodology

SIM audits one repository at a time. Any claim about *Python* rather than about
*this repo* needs a corpus, and a corpus needs a defensible selection rule —
otherwise the finding is "the idioms are adopted in the repos we happened to
pick".

TypyBench (Dong et al., ICML 2025) §5.1 does exactly this, and we adopt its
composite. **The formula below is the paper's, verified against the PDF**, not an
invention:

> "We select candidate repositories from GitHub's trending repositories and
> frequently downloaded PyPI Packages. In the initial filtering stage, we enforce
> the constraints of a maximum of 1.5M tokens, a minimum of 30 Python files, at
> least 50% typed functions, and valid mypy configurations ... We then define a
> quality score as below and rank the candidate repositories by their score"

Their term definitions, which differ from the obvious guesses:

| term | TypyBench's definition |
|---|---|
| `S_coverage` | the **percentage of typed functions** |
| `S_popularity` | computed from **GitHub stars and PyPI downloads** |
| `S_complexity` | the **depth and variety of type annotations** |

Their hard gates, applied before scoring: **≤ 1.5M tokens**, **≥ 30 Python
files**, **≥ 50% typed functions**, **a valid mypy configuration**. The top 50 by
score are taken.

Adapting it to SIM means re-interpreting each term for *idiom* adoption rather
than *type* coverage — the structure carries over, the measurements do not:

```
S(repo) = α · S_coverage + β · S_popularity + γ · S_complexity

α + β + γ = 1        each sub-score normalised to [0, 1]
```

The weights are a research decision, not a constant. Record the triple used for
every published corpus.

## The three terms

### S_coverage — does this repo produce signal?

TypyBench uses the percentage of typed functions. SIM's analogue is the fraction
of paired idioms for which the repo contains **at least one site of either
form**. A repo with no dict-comprehension opportunity anywhere
tells you nothing about dict-comprehension adoption; including it adds a row of
blanks and dilutes every aggregate.

```
S_coverage = |{ idioms with >= 1 detected site, either form }| / |paired idioms|
```

**This term carries the one trap that can invalidate the whole study.** See
[Selecting on the denominator, never the numerator](#selecting-on-the-denominator-never-the-numerator).

### S_popularity — does this repo matter?

Influence proxy, from GitHub metadata: stars, forks, and dependent count where
available. Popularity is what makes a finding consequential — "widely-used
libraries lag on typing PEPs" is a result; the same statement about abandoned
one-star repos is not.

Use **log stars**, not raw stars. The distribution is heavy-tailed across four
orders of magnitude, so raw values let a handful of mega-repos saturate the term
and reduce β to a tie-breaker.

```
S_popularity = percentile_rank( log10(1 + stars) )
```

### S_complexity — is there enough code to measure?

TypyBench measures the *depth and variety of type annotations* — complexity of
the thing being predicted, not of the repo. SIM's analogue would be the variety
of idiom buckets exercised; the size-based reading below is a cruder proxy kept
because SIM has no per-idiom depth notion yet. **Recorded as a deviation from
the paper's definition, not a restatement of it.**

Scale and structural depth: SLOC, file count, mean function length, maximum
nesting depth, dependency count. Two opposing pressures:

- too small and idiom counts are noise — one f-string in a 40-line script is
  not a 100% adoption rate in any meaningful sense
- too large and one repo dominates the corpus aggregate, and analysis cost grows
  (the RIdiom corpus has a single 41 MB pickle for `sympy` alone)

So complexity should be scored toward a **target band**, not maximised:

```
S_complexity = 1 - | percentile_rank(SLOC) - 0.5 | · 2
```

peaking at the median and falling off at both tails. If you genuinely want the
largest repos, say so and use a monotone term instead — but then report the
per-repo weight in every aggregate, because the corpus mean will be one or two
projects wearing a trenchcoat.

## Selecting on the denominator, never the numerator

SIM reports an **adoption rate**: modern sites over (modern + legacy) sites. The
selection score must depend only on the **denominator** — whether the repo has
opportunities at all — and never on the **numerator**.

Score a repo higher because it *already uses* the modern form and the corpus is
guaranteed to show high adoption. That is not a finding about Python; it is the
selection rule reflected back. It would produce exactly the result the project's
thesis predicts, for entirely the wrong reason, and it would be invisible in the
output.

Concretely:

| | legitimate | circular |
|---|---|---|
| count of sites where the idiom *could* apply (modern + legacy) | ✅ | |
| count of *modern* sites only | | ❌ |
| adoption percentage | | ❌ |
| `paired` status of the idiom in this repo | ✅ | |
| age-fair denominator size | ✅ | |

`S_coverage` as defined above uses "either form", which is the denominator. Keep
it that way, and assert it in code rather than trusting the comment.

## Confounds to record

**Popularity correlates with age, and age drives idiom adoption.** A 2012 project
has more legacy code than a 2023 one, and also more time to accumulate stars. So
β does not merely weight influence — it smuggles in an age bias that pushes
measured adoption *down*.

SIM's age-fairness already handles this *within* a repo, by excluding legacy lines
that predate their own idiom from the age-fair denominator. It does **not** handle
it *across* a corpus. Two mitigations, and they compose:

1. Record `first_commit_date` per repo and **stratify by cohort** rather than
   pooling. Report adoption per era, not one corpus-wide number.
2. Report both `adoption_pct` and `adoption_agefair_pct` at corpus level. The gap
   between them is itself the finding, exactly as it is per-repo.

**Python floor is a hard gate, not a score term.** A PEP newer than a repo's own
`requires-python` cannot be used unconditionally there, so its absence is correct
rather than a defect. Do not let a 3.8-floor repo depress the measured adoption of
a 3.12 idiom — exclude that pair, do not score it.

**Vendored and generated code inflates everything.** SIM discovers source trees
from the repo, but vendored dependencies (the RIdiom corpus is full of
`.../vendored/requests/...`) and generated protobuf stubs are somebody else's
idiom choices. Exclude them at discovery, and record how many files were excluded.

## Why not just take the top N by stars

That is the default in most empirical-SE papers and it has three failures this
scheme is built to avoid: it selects for age (so it understates adoption), it
selects for size (so a few repos dominate), and it says nothing about whether the
repo exercises the idioms under study (so the table fills with blanks). The
weighted score makes each of those an explicit, tunable choice.

## Staging: you cannot score coverage cheaply

`S_popularity` and `S_complexity` come from the GitHub API — cheap, no clone.
`S_coverage` needs a full SIM run, which needs a clone. Scoring 7,000 candidates
on coverage is not affordable, so the funnel is staged:

| stage | cost per repo | inputs | keeps |
|---|---|---|---|
| 1. metadata filter | 1 API call | language, stars, size, activity, licence, `requires-python` | hard gates only |
| 2. prefilter score | 0 | β, γ terms | top ~3-5× the target corpus |
| 3. shallow clone + SIM | minutes, ~10-200 MB | full run, `--skip-dynamic` | the α term |
| 4. final score | 0 | all three | the corpus |

Stage 3 is where the real budget goes, which is why stage 2 over-samples: the
final ranking may reorder substantially once coverage is known.

Every stage's decisions get recorded in a corpus manifest — repo, pinned SHA,
all three sub-scores, the weights, and the stage at which anything was dropped.
A corpus without pinned SHAs is not reproducible, since default branches move
(SIM's own reference run moved from `5460f46` to `dae7ef6` in three weeks).

## Hard gates, applied before any scoring

Cheap, and they remove candidates no weighting should rescue:

- Python is the primary language, and there is importable Python (not just
  notebooks or config)
- a `requires-python` or equivalent floor can be determined — without it,
  age-fair scoring is unavailable and the repo produces a weaker row
- not a fork, not archived, and some commit activity in the window of interest
- an OSI licence, so the corpus is redistributable
- parses under the analysis interpreter: a repo whose files raise `SyntaxError`
  cannot be AST-analysed, and a partial parse silently undercounts
- not a mirror or a monorepo of unrelated projects

## Open gap found on first run: non-library repos

The first live run of `corpus_select.py` against `language:python stars:>2000`
returned this top of ranking:

```
TheAlgorithms/Python            0.967
github/spec-kit                 0.850
public-apis/public-apis         0.767
Shubhamsaboo/awesome-llm-apps   0.500
swisskyrepo/PayloadsAllTheThings 0.500
```

Most of those are **not libraries**. `public-apis` and `awesome-llm-apps` are
curated markdown lists; `TheAlgorithms/Python` is a teaching collection of
standalone scripts; `PayloadsAllTheThings` is a security cheat-sheet repo. None
of them represents the engineering practice the study is about, and
`TheAlgorithms` in particular would actively distort results: thousands of small
self-contained functions with no shared conventions and no dependency graph.

So popularity-ranked search surfaces exactly the wrong population, which is the
concrete version of the argument in
[Why not just take the top N by stars](#why-not-just-take-the-top-n-by-stars).

**The missing gate is "is this an installable Python package".** Require a
packaging manifest — `pyproject.toml`, `setup.py` or `setup.cfg` — at the repo
root. That single check removes every repo named above, and it is the same
artifact the `requires-python` gate already needs, so it costs one extra API call
per candidate rather than a clone.

Not yet implemented: it needs a per-candidate contents call, so it belongs in
stage 1 alongside the floor detection. Until it exists, **treat the ranking as
unvalidated** and eyeball the output.

## Status

**Not implemented.** This document is the design; `corpus_select.py` implements
stages 1-2 (the metadata terms) and is the current extent. Stage 3 needs the
corpus runner, which is the first real piece of the PEP-history workstream.

The weights are unset on purpose. Choosing α, β, γ is a research decision that
should follow a stated goal — "characterise adoption in influential libraries"
and "characterise adoption across the ecosystem" imply very different triples —
and it belongs in the write-up, not in a default buried in a config file.
