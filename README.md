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

    subgraph B1["1 · MINING"]
        Q["every qualifying Python<br/>repository on GitHub"]
        D["a seeded random draw,<br/>the same chance for each"]
        C["clone each at a pinned commit,<br/>whole history"]
    end
    subgraph B2["2 · PARAMETERS"]
        W["walk every commit"]
        F{{"which Python version<br/>did it support then?"}}
        A{{"who wrote the commit?<br/>marks, the date, a model"}}
        T[("repos · commits · files<br/>a row per moment")]
    end
    subgraph B3["3 · DETECTION"]
        R["rules written by AI agents,<br/>one file per idiom"]
        X["tools people wrote:<br/>Ruff, pyupgrade, vermin"]
        M["find each idiom,<br/>attribute it to a PEP"]
    end
    subgraph B4["4 · ANALYSIS"]
        J["join each instance<br/>to who wrote it"]
        N["figures, fixed<br/>before the results"]
    end
    OUT(["5 · IDIOMBENCH on Hugging Face<br/>references, never copies"])
    subgraph EV["EVALUATION: designed, not built"]
        E["pair legacy &harr; modern,<br/>then score a model"]
    end

    Q --> D --> C --> W
    W --> F
    W --> A
    F --> T
    A --> T
    T --> M
    R --> M
    X --> M
    M --> J --> N
    M --> OUT
    J --> OUT
    OUT --> E

    classDef sel   fill:#1f6feb,stroke:#1158c7,color:#ffffff
    classDef meas  fill:#8250df,stroke:#6639ba,color:#ffffff
    classDef floor fill:#9a6700,stroke:#7d4e00,stroke-width:2px,color:#ffffff
    classDef store fill:#3d444d,stroke:#8b949e,color:#ffffff
    classDef det   fill:#1a7f37,stroke:#116329,color:#ffffff
    classDef deliv fill:#116329,stroke:#2da44e,stroke-width:3px,color:#ffffff
    classDef todo  fill:#5a6169,stroke:#8b949e,stroke-width:2px,stroke-dasharray:5 4,color:#ffffff

    class Q,D,C sel
    class W,J,N meas
    class F,A floor
    class T store
    class R,X,M det
    class OUT deliv
    class E todo
    classDef phase fill:none,stroke:#8b949e,stroke-dasharray:5 4
    class B1,B2,B3,B4,EV phase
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

### The corpus run

The corpus is designed in [`docs/11-corpus.md`](docs/11-corpus.md):

- 2,000 permissively licensed Python repositories with 500 or more stars;
- drawn with equal chance from every qualifying one on 6 November 2026;
- each cloned with its full history at a pinned commit.

Its analysis was fixed in [`docs/12-corpus-analysis.md`](docs/12-corpus-analysis.md) before any figure
was drawn. Each step below writes to `data/` and resumes when run again.

```bash
# block 1: the repositories, on disk at their pins (161 GB)
python -m sim_miner.scripts.corpus_run enumerate           # every qualifying repository, read whole
python -m sim_miner.scripts.corpus_run draw                # the licence rule, then the seeded draw
python -m sim_miner.scripts.corpus_run pin                 # each drawn repository's commit, one day
python -m sim_miner.scripts.corpus_run acquire --workers 4 # clone at the pin, every file version
python -m sim_miner.scripts.corpus_run verify --workers 8  # each clone whole and at its pin

# block 2: the parameters, read from the clones with no network
python -m sim_miner.scripts.measure_parallel data/external/corpus-manifest.jsonl \
    data/external/corpus-manifest.jsonl data/interim/corpus-measure --workers 6
python -m sim_miner.scripts.merge_measure_shards data/interim/corpus-measure/r
python -m sim_miner.scripts.collect_authorship --manifest data/external/corpus-manifest.jsonl \
    --out data/interim/corpus-authorship
python -m sim_miner.scripts.collect_churn --manifest data/external/corpus-manifest.jsonl \
    --out data/interim/corpus-authorship
# Two repositories have commits too large for git's 30 minutes: huge data files, or
# thousands of files at once. Running measure_parallel and collect_churn again with
# --workers 1 --timeout 43200 finishes what is left; then merge again.
python -m sim_miner.scripts.authorship_experiments discover --sample corpus=data/interim/corpus-authorship \
    --out data/processed/authorship-corpus     # then build, run --quick and fill, as docs/09 orders them

# block 3: detection, by the agent-written rules and by the tools people wrote
python -m sim_miner.benchmark.hits --since 2020-01-01 --workers 12
python -m sim_miner.benchmark.baselines corpus --workers 8          # Ruff, pyupgrade, vermin

# block 4: who wrote each instance, and the tables the notebook reads
python -m sim_miner.profile.run && python -m sim_miner.profile.tables
python -m sim_miner.profile.authors flow

# block 5: IdiomBench, in two stages around the step that reads its wild matches
uv run --extra publish python -m sim_miner.benchmark.publish build
python -m sim_miner.profile.authors stock                  # who last changed each match at the pin
uv run --extra publish python -m sim_miner.benchmark.publish finish
```

Every step reads the nine rule runs in `dataset/python/rules/` by default. Claude Sonnet 5's run
was read from the `final-runs` branch at `e58406c` for the scan; #66 added the same files to main.

> [!NOTE]
> On Windows, Defender takes some files of security projects for malware and blocks every read
> of them, which the tools then cannot scan (#64). Every tool keeps its temporary copies in
> `data/interim/tmp` (or `SIM_TMP`), so one folder exclusion lets them read those files.
> Without it, a blocked file is marked unread and left out.

The figures will be in `notebooks/corpus_findings.ipynb`, drawn from blocks 4 and 5.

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

The benchmark is a Hugging Face dataset. Version 2, the corpus version, has six configurations:

| configuration | splits | one row is |
| --- | --- | --- |
| `idioms` | train | an idiom, its PEP and the release that introduced it |
| `curated` | train, validation | an example with its code: train from the PEPs, read and labelled by hand; validation from the tests of pyupgrade, Ruff, CPython and the typing conformance suite, plus synthetic examples |
| `wild` | train, validation, test | a rule match in a corpus repository at its pinned commit, as a reference; split by repository |
| `authorship` | train, validation, test | for a `wild` match with consensus, the commit that last changed its lines and that commit's authorship label, never a name or e-mail |
| `baselines` | train, validation, test | a `.py` file at the pin, with what Ruff, pyupgrade and vermin report in it |
| `repositories` | train | a corpus repository and its split |

Version 2 is built from the corpus of `docs/11-corpus.md` and nine rule runs. Version 1, on the Hub
now, was built from run 1's 188 repositories and eight runs, and has no `authorship` or `baselines`.
Before version 2 is pushed, version 1 is tagged `v1` on the Hub, so it stays loadable.

Each configuration is typed Parquet. The columns, their types and meanings are listed once,
in `FIELDS` in [`sim_miner/benchmark/publish.py`](sim_miner/benchmark/publish.py), which
writes both the schema and the field tables of the card,
[`sim_miner/benchmark/hf_card.md`](sim_miner/benchmark/hf_card.md). The dataset is created
private.

```bash
uv run --extra publish python -m sim_miner.benchmark.publish build   # data/processed/hf/
python -m sim_miner.profile.authors stock
uv run --extra publish python -m sim_miner.benchmark.publish finish  # authorship, baselines, the card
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
