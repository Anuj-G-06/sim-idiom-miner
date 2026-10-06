# SIM — an evolving benchmark for Python idiom adoption

Mines real repositories for PEP-defined idioms, dated to the commit that
introduced them, and pairs each modern form with the legacy one it replaced.

The benchmark is *evolving* in two senses. Idioms are defined by rule files,
so a new PEP is a YAML file and not a code change. And every measurement is
taken at a **moment** — a file as it was at a commit, judged against the
Python version that project supported *then* — so the dataset can answer
when adoption happened, not just whether it did.

## Setup

Python and dependencies are managed with [uv](https://docs.astral.sh/uv/);
the lockfile is committed, so everyone resolves the same versions.

```bash
uv sync                 # creates .venv, installs from uv.lock
uv run sim paths        # confirm it works: prints where data goes
uv run pytest           # 251 tests, no network needed
```

`uv sync` installs the pinned Python too — you do not need 3.12 already on
your machine.

### You also need

|  | why | check |
| --- | --- | --- |
| **a GitHub token** | the frame and gate stages hit the API. Unauthenticated is 60 requests/hour against 5,000, so a run without one crawls and then 403s partway through | `cp .env.example .env` |
| **`git`** 2.36+ | `--diff-merges=first-parent` drives both history walks and landed in 2.36 | `git --version` |

```bash
cp .env.example .env     # then paste a token into GITHUB_TOKEN
```

**Create the token with no scopes ticked.** It buys rate limit, not access:
everything read here is public and nothing is ever written. All three
endpoints used return an empty `X-Accepted-Oauth-Scopes` header, so no scope
is required, and cloning needs no credentials at all. Do not tick
`public_repo` — that grants *write* access to your public repositories.

- classic: [github.com/settings/tokens](https://github.com/settings/tokens) → *Generate new token (classic)* → tick nothing
- fine-grained: [settings/personal-access-tokens/new](https://github.com/settings/personal-access-tokens/new) → *Public repositories (read-only)*, every permission at *No access*

Resolution order is **environment → `.env` → `gh auth token`**, so CI can
inject a secret, a laptop can use a file, and an already-signed-in `gh` needs
no setup at all.

### What a full run costs

|  |  |
| --- | --- |
| `data/external/repos/` | ~7 GB for 79 repositories — about 90 MB each |
| the rest of `data/` | ~800 MB for a 5-idiom, 69-repo run |
| time | cloning dominates: hours for 142 repositories, minutes for ten |

Clones live in `data/external/repos/`, gitignored, so everything a run touches
is in one tree. Set `SIM_CACHE` in `.env` to put them elsewhere — a bigger
disk, or outside a folder your backup tool syncs. `SIM_DATA` moves the lot.

Keeping 79 nested git repositories inside the checkout is safe because each
clone is marked `core.bare` (so `git status` inside one refuses instead of
reporting every file as deleted) and the ignore rule ends in a slash (so git
does not descend). Measured: `git status` is 0.030s with the cache outside
and 0.035s with it in.

Start small:

```bash
uv run sim mine                           # frame + gate, API only, no clones
uv run sim measure --repos 5              # clone and measure five
uv run sim benchmark --peps 604 --csv     # detect + match, with permalinks
```

Then the whole chain:

```bash
uv run sim all --peps 484 526 589 604 702
```

### Working on it

```bash
uv run pytest                      # the suite
uv run sim paths                   # where everything reads and writes
SIM_DATA=/tmp/x uv run sim all     # run against a throwaway tree
```

On Windows, `uv sync` will fail with *Access is denied* on `.venv\Scripts`
if an editor is holding the environment. Close it, or use
`uv pip install -e .` which installs into the existing venv instead of
recreating it.

## The three stages

```text
params ──► CORPUS ──► BENCHMARK ──► dataset
           which repos,   where each idiom
           and what is    occurs, and what
           in them        it replaced
```

| stage | command | produces |
| --- | --- | --- |
| frame + gate | `sim mine` | `data/raw/candidates.jsonl` |
| acquire + measure | `sim measure` | `data/interim/{repos,repo_commits,files}.jsonl` |
| rank + cut | `sim rank` | `data/processed/corpus.jsonl` |
| detect + match | `sim benchmark` | `data/processed/benchmark.jsonl` |
|  | `sim paths` | shows where everything reads and writes |

`sim all` runs the chain and stops at the first failure.

## The output

Three tables, joined on `full_name`, and a moment addressed by
`(full_name, commit_sha)`:

```text
repos.jsonl          one row per repository        what does not change
repo_commits.jsonl   one row per (repo, commit)    the repo's state over time
files.jsonl          one row per (file, commit)    the file's state over time
benchmark.jsonl      one row per CODE BLOCK        where an idiom occurs
```

A benchmark row is a **reference**, never a copy:

```json
{"instance_id": "havakv__pycox__b30832d9bd__pycox_models_base__deprecated-decorator__L98C8",
 "full_name": "havakv/pycox", "commit_sha": "b30832d9…", "file_path": "pycox/models/base.py",
 "line_start": 98, "line_end": 98, "col_start": 8, "col_end": 68,
 "pep": 702, "idiom_id": "deprecated-decorator", "side": "legacy", "rule_id": "pep702-legacy",
 "cut": "unpaired", "pair_source": null, "non_idiomatic": null}
```

The clones are on disk and everything else is one join away, so the source
text is not stored. Quoting it cost 850 MB on a 1.4M-row run. `sim benchmark
--csv` adds a clickable GitHub permalink per row, derived rather than stored.

`instance_id` is deterministic, not a UUID: the same occurrence gets the same
id on every run, so two runs can be compared row by row.

## Layout

```text
sim_miner/
  corpus/      stage 1 — which repositories, and what is in them
    frame.py           GitHub search, then the hard gates
    gates.py           pass/fail only, with a reason for every rejection
    measure.py         clone, then read every file at every commit
    content.py         batched blob reads
    code_metrics.py    line and AST metrics for one file
    {repo,commit,file}_table.py   the three output rows
    floor.py           the interpreter floor, as a step function
    ci_config.py       floors declared in CI matrices
    rank.py            the measured ranking terms
    cut.py             rank, then cut to N
    pep_{registry,source,filter}.py
    version.py         order-preserving version keys
  benchmark/   stages 2-3 — detection and matching, one pass
    detect.py          text in, line spans out. Pure.
    annotate.py        adds the counterpart. Pure.
    build.py           the only part that knows stage 1 exists
  rules/static/        41 ast-grep rules across 26 PEPs
  cli.py  paths.py

data/
  external/    committed: the PEP registry at a pinned upstream SHA
  raw/         pulled unchanged — immutable
  interim/     transformed
  processed/   the dataset
```

`criterion-v1.yaml` is the pre-registered mining criterion: every threshold,
and why. It records retired stages too, with the reason, so the method's
history stays readable.

## Design rules this follows

**Filters may use the denominator, never the numerator.** A gate may ask
whether a repository gives an idiom a *chance* to appear; never whether it
does. A test enforces it mechanically against the rule set.

**Report what is thrown away.** Every gate records a count and a reason;
`data/raw/funnel.json` reconstructs the whole funnel.

**Dates annotate, they do not filter.** Detection scans the full history.
A use that predates its PEP's release is a finding — Dyer et al. found every
language feature used before its official release — not something to discard.

**The engine knows no PEP.** A test reads `detect.py` and `annotate.py` and
fails if a PEP number appears in either. Adding an idiom is a rule file.

## Known limitations

These are measured, not suspected.

- **Pairing is unreliable.** 86.8% of `paired` rows still have the legacy form
  present at the commit that supposedly replaced it. Pairing keys on
  `(file, idiom)` when it needs the enclosing symbol. Treat the paired cut as
  an upper bound.
- **Rules vary in precision.** PEP 526's rule counts function parameters as
  variable annotations; PEP 484's returns whole function bodies. Spans range
  from a type fragment to a 160-line definition.
- **6 of 20 sampled repositories declare no Python floor anywhere**, so they
  cannot enter an eligibility denominator. CI matrices recover about a third
  of those.
- **`py_files_total` over-counts** where a file is added or deleted only
  inside a merge. `py_files_drift` publishes the gap per repository; the curve
  is exact where it is zero.

Tests are written first, and that is not decoration: every limitation
above was found by a test failing on real data rather than by inspection.
The ones still open are recorded in `criterion-v1.yaml` under
`known_costs`, so they do not have to be rediscovered.
