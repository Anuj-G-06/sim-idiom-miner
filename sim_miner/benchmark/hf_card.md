---
pretty_name: IdiomBench
license: other
language:
- en
tags:
- code
- python
- idioms
- pep
- software-engineering
configs:
- config_name: curated
  data_files:
  - split: train
    path: curated/train.parquet
  - split: validation
    path: curated/validation.parquet
- config_name: wild
  data_files:
  - split: train
    path: wild/train.parquet
  - split: validation
    path: wild/validation.parquet
  - split: test
    path: wild/test.parquet
- config_name: idioms
  data_files:
  - split: train
    path: idioms/catalogue.parquet
- config_name: authorship
  data_files:
  - split: train
    path: authorship/train.parquet
  - split: validation
    path: authorship/validation.parquet
  - split: test
    path: authorship/test.parquet
- config_name: baselines
  data_files:
  - split: train
    path: baselines/train.parquet
  - split: validation
    path: baselines/validation.parquet
  - split: test
    path: baselines/test.parquet
- config_name: repositories
  data_files:
  - split: train
    path: repositories/repositories.parquet
---

# IdiomBench

IdiomBench is a benchmark of Python idioms: the ways of writing code that Python Enhancement
Proposals (PEPs) introduce. Each idiom is tied to the Python release that introduced it, so code
can be judged against what its Python version allowed when it was written.

| configuration | split | rows | one row is |
|---|---|---|---|
| `idioms` | train | {idioms} | an idiom: its PEP, the release that introduced it, and its modern and legacy forms |
| `curated` | train | {curated_train} | a code block from an idiom's PEP, read by hand and labelled modern or legacy |
| `curated` | validation | {curated_validation} | a case from the tests of pyupgrade, Ruff, CPython or the typing conformance suite, or a synthetic example written for this project |
| `wild` | train | {wild_train} | a match of an idiom's rule in a mined repository at its pinned commit: repository, commit, file and lines, never the code |
| `wild` | validation | {wild_validation} | as above, from other repositories |
| `wild` | test | {wild_test} | as above, from other repositories |
| `authorship` | train, validation, test | {authorship_train}, {authorship_validation}, {authorship_test} | for a `wild` row with consensus, the commit that last changed its lines and that commit's authorship label |
| `baselines` | train, validation, test | {baselines_train}, {baselines_validation}, {baselines_test} | a `.py` file at the pin, with what Ruff, pyupgrade and vermin report in it |
| `repositories` | train | {repositories} | a mined repository, with the split its matches are in |

The `wild` splits come from {repos_train}, {repos_validation} and {repos_test} repositories, and
{wild_consensus_train}, {wild_consensus_validation} and {wild_consensus_test} of their rows have
consensus. `authorship` and `baselines` are split the same way, by repository. The curated
validation split holds {sources}.

All six configurations share one vocabulary. `repo` is `owner/name`; `idiom_id`, `pep` and
`introduced_in` mean what they mean in `idioms`; `form` is `modern` (the form the PEP
introduced), `legacy` (the form it replaced), `unchanged` (a test case a tool must leave alone)
or `other`.

## Loading

```python
from datasets import load_dataset

curated = load_dataset("REPO_ID", "curated")
wild_test = load_dataset("REPO_ID", "wild", split="test")
agreed = wild_test.filter(lambda row: row["consensus"])
```

## Reading the code of a wild row

A wild row points at code and does not contain it. The match is lines `line_start` to
`line_end`, counted from 1 and inclusive, of the file at
`https://raw.githubusercontent.com/<repo>/<commit_sha>/<file_path>`, and
`https://github.com/<repo>/blob/<commit_sha>/<file_path>#L<line_start>-L<line_end>` shows it on
GitHub.

## Fields

### `idioms`

{fields_idioms}

### `curated`

{fields_curated}

### `wild`

{fields_wild}

### `authorship`

{fields_authorship}

### `baselines`

{fields_baselines}

### `repositories`

{fields_repositories}

## How it was made

**Curated.** Aditya Oke collected these examples in `dataset/python` of sim-idiom-miner. The
train split holds code blocks from each idiom's PEP, each read by hand and labelled modern if it
shows the form the PEP introduces and legacy if it shows the older form that form replaces;
blocks that show neither were left out. The validation split takes test cases verbatim from
pyupgrade, Ruff, CPython at each release tag and the typing conformance suite, plus synthetic
examples written for the project. A pyupgrade legacy case names the example it is rewritten to
in `rewrites_to`. The sources file an example under every Python version where it is valid;
here each example appears once, with those versions in `python_versions`.

**Wild.** The corpus of sim-idiom-miner (`docs/11-corpus.md`) is 2,000 Python repositories
drawn with equal chance from every permissively licensed one on GitHub that is not a fork or
mirror, has 500 or more stars and was pushed to since 2020: 13,971 of the 22,392 enumerated on
6 November 2026. Each is pinned to the commit its default branch pointed at that day. Every
`.py` file at the pin was scanned with ast-grep, using the idiom rules written in nine agent
runs: two Kimi and one GLM model in several set-ups, and Claude Sonnet 5 on the legacy-aware
set-up. A row is one span, idiom and form. The form is read from the rule's versions against the release that
introduced the idiom. `rule_runs` lists the runs whose rules matched the span and
`runs_covering` how many runs have a rule for that idiom and form, so agreement reads as k of n;
`consensus` marks the rows where most covering runs matched, which is how the paper counts a
match. `allowed_at_pin` says whether the project's declared minimum Python at the pin allows the
idiom, where that minimum is known.

**Authorship.** For each `wild` row with consensus and a modern or legacy form, `git blame` at
the pin names the commits that last changed its lines, and the most recent of them is kept: an
instance belongs to whoever last edited it. The label is that commit's, by tiers 1 and 2 of
`docs/09-ai-authorship.md`:

- `declared_ai` carries an AI tool's mark;
- `bot` is a dependency or automation bot;
- `human_era` is authored before 29 June 2021, before AI tools wrote commits;
- `unknown` is everything else.

Most AI-written code carries no mark, so `declared_ai` is a lower bound and `unknown` is not
human. Names and e-mail addresses are not published.

**Baselines.** The paper compares the agent-written rules with three tools that people wrote.
Each `.py` file at the pin went through:

- Ruff 0.17.2 at target py315, whose codes map to idioms by Aditya Oke's table;
- pyupgrade 3.21.2 with `--py314-plus`, its newest target. It names no idiom, so it flags the
  file;
- vermin 1.6.0, whose findings map to idioms by a table that names each idiom's own construct.

vermin runs only up to Python 3.13, so it cannot read 3.14 or 3.15 syntax. Both maps were
measured on the curated examples first (`dataset/python/baseline_tools/validation.json` in
sim-idiom-miner).

**Splits.** The wild split is by repository. Within each star band, repositories are ordered by
a seeded hash (seed 53) and divided 70, 15 and 15 per cent, so no repository appears in two
splits and every band appears in every split. The `repositories` configuration records each
repository's split.

## Limitations

- Wild rows are rule matches that nobody has checked by hand. Rules differ in precision, and
  agreement across runs is a guide, not a label. Some single runs' rules are loose: in version
  1, 543,997 rows matched Python 3.14 template strings in repositories whose declared minimum
  Python was below 3.14, and 2 of them had consensus. Filter on `consensus` unless you are
  studying the rules themselves.
- Wild covers one commit per repository, the pin.
- The corpus is popular, permissively licensed projects. Repositories under other licences, or
  with a licence GitHub could not identify, were counted and left out, so it says nothing about
  them.
- `authorship` labels the last change, not the first writing, and an AI tool that left no mark
  is `unknown`.
- `baselines` covers only the idioms in each tool's map, and no tool output has been checked by
  hand on mined code.
- A project's declared minimum Python can be missing or out of date.
- Windows Defender, on the machine that built the dataset, blocked some `.py` files as malware,
  such as exploits and hacking tools in security projects, so no tool could read them:
  {wild_unread_files} files at the pins have no `wild` rows, and {baselines_unread_files} have no
  `baselines` rows.
- Curated examples come from PEPs and tests, which are cleaner than code in the wild.

## Licences

The curated examples keep the licences of their sources, named in each row's `license` field:
PEPs are in the public domain or under CC0-1.0; pyupgrade and Ruff are under the MIT licence;
CPython's tests and the typing conformance suite are under the PSF License Version 2; the
synthetic examples are under sim-idiom-miner's MIT licence. The `wild`, `authorship` and
`baselines` configurations copy no code, only references to public, permissively licensed
repositories, so no repository's licence travels with them.

## Authors

Adarsh Rajesh, Aditya Oke and Anuj Gupta, Carnegie Mellon University. The curated examples are
Aditya Oke's work.

Built with `python -m sim_miner.benchmark.publish build` in sim-idiom-miner (issue #53).
