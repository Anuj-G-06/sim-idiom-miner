# SIM

**An evolving benchmark for Python idiom adoption.** Mines real repositories for
PEP-defined idioms and locates each one — repository, commit, file, line span —
against the Python version that project supported at the time.

Evolving in two senses: idioms are rule files, so a new PEP is a YAML file and
not a code change; and every measurement is taken at a *moment* — a file as it
was at a commit, judged against the Python version that project supported then.

## Set up

```bash
uv sync                          # creates .venv from uv.lock
cp .env.example .env             # then paste a token into GITHUB_TOKEN
uv run sim paths                 # check: prints where data goes
uv run pytest                    # 322 tests, no network
```

Also needs **git 2.36+** (`--diff-merges=first-parent` drives both history walks).

> [!NOTE]
> Create the GitHub token with **no scopes ticked**. It buys rate limit
> (60/hr → 5,000/hr), not access: everything read is public and nothing is ever
> written. Don't tick `public_repo` — that grants *write* access to your repos.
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
> A full run clones ~7 GB for 79 repositories into `data/external/repos/` and
> takes hours. Start with `--repos 5`. `SIM_CACHE` and `SIM_DATA` in `.env`
> move the tree to another disk.

## Output

Four tables. `full_name` joins them; `(full_name, commit_sha)` addresses a moment.

| file | one row per | |
| --- | --- | --- |
| `interim/repos.jsonl` | repository | what doesn't change |
| `interim/repo_commits.jsonl` | (repo, commit) | the repo over time |
| `interim/files.jsonl` | (file, commit) | the file over time |
| `processed/instances.jsonl` | **code block** | where an idiom occurs |

A row is a reference, never a copy — the clones are on disk and the rest is one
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
with the legacy one it replaced — a pair is a *task*, and tasks are built in
[`sim_miner/evaluation/`](sim_miner/evaluation/) from these rows.

## Limitations

Measured, not suspected.

- **Rule precision varies**, and this is the open problem. PEP 526's rule counts
  function parameters as variable annotations; PEP 484's returns whole function
  bodies; PEP 698's fires on any method override. Detector accuracy is unmeasured
  against human labels.
- **The pairing baseline is 86.8% wrong.** On eval-side pairing, 86.8% of rows
  called `paired` still have the legacy form present at the commit that
  supposedly replaced it — the key is `(file, idiom)` when it needs the enclosing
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
  rules/       41 ast-grep rules across 26 PEPs
data/
  external/    committed inputs + the clone cache (gitignored)
  raw/         pulled unchanged, immutable
  interim/     transformed
  processed/   the dataset
```

[`criterion-v1.yaml`](criterion-v1.yaml) is the pre-registered mining criterion:
every threshold and why, including retired stages and the reason they went.
[`docs/`](docs/) has the literature review, parameter catalogue and worked example.

## Licence

MIT, see [LICENSE](LICENSE). The dataset is **references** — repository,
commit, path, line span — and contains no source from any mined project, so
no mined licence propagates. Resolving a reference fetches code from the
project that published it, under that project's terms. Every repository's
SPDX licence is recorded in `interim/repos.jsonl`.

---

Two rules the code enforces mechanically: a filter may ask whether a repository
gives an idiom a *chance* to appear, never whether it does; and the detection
engine knows no PEP — a test reads its source and fails if a PEP number appears.
