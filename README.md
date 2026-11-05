# SIM

**An evolving benchmark for Python idiom adoption.** Mines real repositories for
PEP-defined idioms and locates each one (repository, commit, file, line span)
against the Python version that project supported at the time.

Evolving in two senses: idioms are rule files, so a new PEP is a YAML file and
not a code change; and every measurement is taken at a *moment*: a file as it
was at a commit, judged against the Python version that project supported then.

## Pipeline

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320, "nodeSpacing": 34, "rankSpacing": 44, "padding": 10, "curve": "basis"}}}%%
flowchart TB

    Q["GitHub code search<br/>sampled across star bands"]
    G{{"quality gates"}}
    C["clone each repository"]
    W["walk its whole history"]
    F{{"which Python version<br/>did it support then?"}}

    T1[("repos<br/>a row per repository")]
    T2[("repo_commits<br/>a row per commit")]
    T3[("files<br/>a row per file, per commit")]

    R["ast-grep rules<br/>one file per idiom"]
    M["find idioms,<br/>attribute each to a PEP"]
    OUT(["THE DATASET: instances.jsonl<br/>a reference, never a copy"])
    subgraph EV["EVALUATION: designed, not built"]
        E["pair legacy &harr; modern,<br/>then score a model"]
    end

    Q --> G --> C --> W
    W --> T1
    W --> T2
    W --> T3
    F --> T2
    F --> T3
    C --> F
    T3 --> M
    R --> M
    M --> OUT --> E

    classDef sel   fill:#1f6feb,stroke:#1158c7,color:#ffffff
    classDef meas  fill:#8250df,stroke:#6639ba,color:#ffffff
    classDef floor fill:#9a6700,stroke:#7d4e00,stroke-width:2px,color:#ffffff
    classDef store fill:#3d444d,stroke:#8b949e,color:#ffffff
    classDef det   fill:#1a7f37,stroke:#116329,color:#ffffff
    classDef deliv fill:#116329,stroke:#2da44e,stroke-width:3px,color:#ffffff
    classDef todo  fill:#5a6169,stroke:#8b949e,stroke-width:2px,stroke-dasharray:5 4,color:#ffffff

    class Q,G,C sel
    class W meas
    class F floor
    class T1,T2,T3 store
    class R,M det
    class OUT deliv
    class E todo
    classDef phase fill:none,stroke:#8b949e,stroke-dasharray:5 4
    class EV phase
```

Nothing is read at HEAD. Every `.py` file is measured at each commit that
touched it, against the Python version in force *then*. That is what separates
**adoption** from **usage**.

## Set up

```bash
uv sync                          # creates .venv from uv.lock
cp .env.example .env             # then paste a token into GITHUB_TOKEN
uv run sim paths                 # check: prints where data goes
uv run pytest                    # the full suite, no network
```

Also needs **git 2.36+** (`--diff-merges=first-parent` drives both history walks).

> [!NOTE]
> Create the GitHub token with **no scopes ticked**. It buys rate limit
> (60/hr → 5,000/hr), not access: everything read is public and nothing is ever
> written. Don't tick `public_repo`, which grants *write* access to your repos.
> [Classic](https://github.com/settings/tokens) ·
> [fine-grained](https://github.com/settings/personal-access-tokens/new)
> (*Public repositories, read-only*).

## Usage

```bash
uv run sim mine                            # frame GitHub + gate        -> raw/
uv run sim measure --repos 5               # clone + measure per commit -> interim/
uv run sim rank --target 50                # rank + cut                 -> processed/
uv run sim dataset --peps 604 --csv        # detect + attribute         -> processed/

uv run sim all --peps 484 526 589 604 702  # the whole chain
uv run sim paths                           # where everything reads and writes
```

> [!WARNING]
> A full run clones several GB into `data/external/repos/` and takes hours.
> Start with `--repos 5`. `SIM_CACHE` and `SIM_DATA` in `.env`
> move the tree to another disk.

## Output

Four tables. `full_name` joins them; `(full_name, commit_sha)` addresses a moment.

| file | one row per | |
| --- | --- | --- |
| `interim/repos.jsonl` | repository | what doesn't change |
| `interim/repo_commits.jsonl` | (repo, commit) | the repo over time |
| `interim/files.jsonl` | (file, commit) | the file over time |
| `processed/instances.jsonl` | **code block** | where an idiom occurs |

A row is a reference, never a copy. The clones are on disk and the rest is one
join away:

```json
{"instance_id": "havakv__pycox__b30832d9bd__pycox_models_base__deprecated-decorator__L98C8",
 "full_name": "havakv/pycox", "commit_sha": "b30832d9…", "file_path": "pycox/models/base.py",
 "line_start": 98, "line_end": 98, "col_start": 8, "col_end": 68,
 "pep": 702, "idiom_id": "deprecated-decorator", "side": "legacy",
 "rule_id": "pep702-legacy", "schema_version": 1}
```

`--csv` adds a clickable GitHub permalink per row. `instance_id` is
deterministic, so two runs compare row by row.

**Where the dataset stops.** It records what is *there*: an occurrence, its PEP,
its moment, the interpreter floor that applied. It does not pair a modern block
with the legacy one it replaced. A pair is a *task*, and tasks are built in
[`sim_miner/evaluation/`](sim_miner/evaluation/) from these rows.

## IdiomBench on Hugging Face

The benchmark is published as a Hugging Face dataset with four configurations:

| configuration | splits | one row is |
| --- | --- | --- |
| `idioms` | train | an idiom, its PEP and the release that introduced it |
| `curated` | train, validation | an example with its code: train from the PEPs, read and labelled by hand; validation from the tests of pyupgrade, Ruff, CPython and the typing conformance suite, plus synthetic examples |
| `wild` | train, validation, test | a rule match in a mined repository at its pinned commit, as a reference; split by repository |
| `repositories` | train | a mined repository and its split |

Each configuration is typed Parquet. The columns, their types and meanings are listed once,
in `FIELDS` in [`sim_miner/benchmark/publish.py`](sim_miner/benchmark/publish.py), which
writes both the schema and the field tables of the card,
[`sim_miner/benchmark/hf_card.md`](sim_miner/benchmark/hf_card.md). The dataset is created
private.

```bash
uv run --extra publish python -m sim_miner.benchmark.publish build   # data/processed/hf/
uv run --extra publish hf auth login
uv run --extra publish python -m sim_miner.benchmark.publish push OWNER/NAME
```

IdiomBench is built by Adarsh Rajesh, Aditya Oke and Anuj Gupta. The curated
examples in [`dataset/python`](dataset/python) are Aditya Oke's work.

## Limitations

Measured, not suspected.

- **Rule precision varies**, and this is the open problem. PEP 526's rule counts
  function parameters as variable annotations; PEP 484's returns whole function
  bodies; PEP 698's fires on any method override. Detector accuracy is unmeasured
  against human labels.
- **The pairing baseline is 86.8% wrong.** On eval-side pairing, 86.8% of rows
  called `paired` still have the legacy form present at the commit that
  supposedly replaced it. The key is `(file, idiom)` when it needs the enclosing
  symbol. Kept as the baseline to beat, not as ground truth.
- **6 of 20 sampled repositories declare no Python floor**, so they cannot enter
  an eligibility denominator. CI matrices recover about a third.
- **`py_files_total` over-counts** where a file changes only inside a merge.
  `py_files_drift` publishes the gap; the curve is exact where it is zero.

## Layout

```text
sim_miner/
  corpus/      which repositories, and what is in them
  benchmark/   detect an occurrence, attribute it to a PEP
  evaluation/  turn those facts into scored tasks
  rules/       ast-grep rules, one file per idiom
data/
  external/    committed inputs + the clone cache and the reproductions' datasets (gitignored)
  raw/         pulled unchanged, immutable
  interim/     transformed
  processed/   the dataset
  archive/     compressed copies of retired data (gitignored)
pep-timeline/  when each PEP and Python release happened: the release dates the criterion uses
reproductions/ audits of the papers we build on (TypyBench, reaper); refactorbench, its own repo
.worktrees/    one worktree per branch in progress (gitignored)
```

The project folder holds two repositories, this one and the paper, plus course material.
Everything the research needs lives inside one of them.

[`criterion-v1.yaml`](criterion-v1.yaml) is the pre-registered mining criterion:
every threshold and why, including retired stages and the reason they went.
[`docs/`](docs/) has the literature review, parameter catalogue and worked example.

Repository experiments across generated rule runs, Python rule snapshots, and
fixed source commits are in [`analysis_experiments/`](analysis_experiments/README.md).
The pipeline selects 50 candidates, collects current/historical trees, and
exports occurrence comparisons, CSV tables, and SVG plots. Run
`uv run python -m analysis_experiments.run --help` for the stage commands, or
`uv run python -m analysis_experiments.run demo` for an offline example.

## Licence

MIT, see [LICENSE](LICENSE). The dataset is **references** (repository,
commit, path, line span) and contains no source from any mined project, so
no mined licence propagates. Resolving a reference fetches code from the
project that published it, under that project's terms. Every repository's
SPDX licence is recorded in `interim/repos.jsonl`. The curated examples on the
Hub do carry code, from the PEPs (public domain or CC0-1.0), pyupgrade and Ruff
(MIT), CPython and the typing conformance suite (PSF License Version 2), and
this project (MIT); each row names its source's licence.

---

Two rules the code enforces mechanically: a filter may ask whether a repository
gives an idiom a *chance* to appear, never whether it does; and the detection
engine knows no PEP: a test reads its source and fails if a PEP number appears.
