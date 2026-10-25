# Repository mining experiments

This package compares generated rule sets across model runs, Python rule
snapshots, and repositories. It retains occurrence spans and derives file and
repository summaries. It does not run an LLM or use validation labels.

See [the output interpretation guide](writeup.md) for every CSV and plot,
grouped by models, Python rule versions, and repositories.

Run commands from the `sim-idiom-miner` repository root. Existing project
dependencies are sufficient; plots are standalone SVGs, so no plotting
dependency, browser, or display server is required.

## Run the experiments

First generate the candidate frame if `data/raw/candidates.jsonl` is absent:

```bash
uv run python -m sim_miner.cli mine
```

That stage requires the GitHub CLI (`gh`) and authentication. Experiment
selection and reporting do not use GitHub. Acquisition uses `git` to download
repository code; it never executes that code.

The default configuration selects 50 repositories; scans four generation runs
at Python rule snapshots 3.8, 3.10, 3.12, and 3.15; and samples six-monthly
historical trees for 10 of the selected repositories. Run the entire chain:

```bash
uv run python -m analysis_experiments.run all
```

Each default `all` invocation creates a unique timestamped directory under
`data/processed/analysis_experiments/`. Timestamps use `America/New_York`.
The runner prints the selected output directory and archives its effective
configuration before the first phase. All phases of that experiment share
the same directory.

To continue the latest real experiment, including an interrupted full run:

```bash
uv run python -m analysis_experiments.run all --resume
```

### New experiments and resumed stages

| Command / option | Output selection |
| --- | --- |
| `all`, `select`, or `inventory` with default output settings | Create a new timestamped experiment. |
| `collect`, `scan`, or `report` with default output settings | Use the latest real experiment. |
| `--resume` on `all`, `select`, or `inventory` | Use the latest real experiment. |
| `--output-root path/to/run` | Use that exact named experiment directory. |
| A custom config with a non-null `output_root` | Use that configured directory. |
| `demo` with default output settings | Create a new `demo_<timestamp>` experiment. |
| `demo --resume` | Reuse the latest demo experiment. |

`latest.json` and `latest_demo.json` in the configured `output_base` identify
the latest real and demo experiments separately. A demo does not change which
real experiment is selected by a later `report` command. For an older or
specific run, always pass its explicit `--output-root`.

One folder belongs to one experiment, rather than to one phase invocation.
For example, `report` regenerates report files within its selected run; it
does not create another timestamped copy. To preserve separate experiment
results, start a fresh default `all` run.

Existing `main/` and `demo/` directories are retained. If no corresponding
latest pointer exists, later real stages can fall back to legacy `main/`,
and `demo --resume` can fall back to legacy `demo/`. Neither legacy directory
is renamed or migrated automatically.

Acquisition can download substantial repository histories. A smaller first run:

```bash
uv run python -m analysis_experiments.run all \
  --output-root data/processed/analysis_experiments/pilot \
  --repo-count 2 --no-history
```

The same experiment can be advanced one stage at a time:

```bash
uv run python -m analysis_experiments.run select
uv run python -m analysis_experiments.run inventory --resume
uv run python -m analysis_experiments.run collect
uv run python -m analysis_experiments.run scan
uv run python -m analysis_experiments.run report
```

`inventory` checks the rule sets without cloning any repositories. `scan`
checks them again before mining. In the sequence above, `--resume` keeps the
inventory in the experiment created by `select`. An `inventory` command
without `--resume` or an explicit output root creates a separate preflight
experiment. On a resumed scan, completed jobs are reused
only after verifying the source, rule, parser, inventory, and artifact hashes.
Partial jobs remain explicitly partial rather than becoming successful zero
detections. To repeat a stage on a pilot, supply its output root:

```bash
uv run python -m analysis_experiments.run report \
  --output-root data/processed/analysis_experiments/pilot
```

Generate an individual experiment's CSVs and plots:

```bash
uv run python -m analysis_experiments.run report --experiments models
uv run python -m analysis_experiments.run report --experiments versions
uv run python -m analysis_experiments.run report --experiments repositories
uv run python -m analysis_experiments.run report --experiments history
```

Quality/coverage information accompanies reports. Empty or unavailable data
produces labeled empty plots and header-only CSVs, not artificial results.

### Resume reporting after a completed scan

The `Scan index: .../scan_index.json` message marks the end of scanning. To
generate or regenerate the reports from those saved results, run:

```bash
caffeinate -i uv run python -m analysis_experiments.run report
```

This selects the latest real experiment. To regenerate the earlier `main`
report explicitly:

```bash
caffeinate -i uv run python -m analysis_experiments.run report \
  --output-root data/processed/analysis_experiments/main
```

Reporting builds `occurrence_store.sqlite3` by streaming the active JSONL
shards in batches. It commits each imported job and verifies source hashes, so
an interrupted import resumes its completed jobs. The JSONL files remain the
source of truth. The database uses Python's standard-library SQLite support;
no server or additional package is needed.

Occurrence comparisons hold one file/idiom group in memory. Per-file SQL count
summaries supply prevalence, density, and co-occurrence; large audit tables
stream directly to temporary files and are published atomically when complete.
Progress messages identify imports, comparisons, report stages, and export.
Report CSVs themselves are regenerated on a rerun; completed scan jobs are
reused without scanning repositories again.

The detailed model and version audits retain matched and unmatched spans. They
can contain millions of rows and occupy several GB even though reporting uses
bounded occurrence memory. The SQLite cache also needs disk space. The
combined `occurrences.csv.gz` export is compressed and streamed.

## Offline demonstration

This command builds four tiny local git repositories, two synthetic generation
runs, and two rule snapshots, then executes selection, acquisition, scanning,
all reports, and plots without contacting GitHub or a model:

```bash
uv run python -m analysis_experiments.run demo
```

Demo outputs go to a new
`data/processed/analysis_experiments/demo_<timestamp>/` directory. They exercise
changed detections, historical later-deleted files, and Python support changes.
They are pipeline verification data, not findings about the real candidates.
Resume the latest demo with:

```bash
uv run python -m analysis_experiments.run demo --resume
```

An explicit `--output-root` can select an existing demo, including the legacy
`data/processed/analysis_experiments/demo/` directory.

## Configuration and frozen inputs

Edit a copy of [config.json](config.json) and pass `--config path/to/config.json`.
Paths in configuration files are relative to the SIM repository root. The
effective configuration is archived in each experiment's output root and reused
by later stages unless an explicit configuration or CLI override is supplied.
The default `output_root` is `null`, which enables timestamp/latest routing.
A non-null configured `output_root` or `--output-root` chooses a named directory
instead. The Git clone cache remains shared across experiments; a new output
timestamp does not itself refresh cached repository refs.

Important settings:

| Setting | Default | Meaning |
| --- | --- | --- |
| `output_base` | `data/processed/analysis_experiments` | Parent directory for timestamped experiments and latest-run pointers |
| `output_root` | `null` | Automatic new/latest selection; set a path to use a named experiment |
| `repo_count` | 50 | Number sampled from the gated candidate list |
| `seed` | 20260927 | Deterministic selection within star bands |
| `runs` | Four existing rule-run folders | Generation runs, not necessarily four distinct models |
| `rule_versions` | 3.8, 3.10, 3.12, 3.15 | Detector snapshots applied to frozen current code |
| `latest_version` | 3.15 | Snapshot used for model, repo, and historical comparisons |
| `history.repo_count` | 10 | First 10 selected repos, balanced by round-robin selection order |
| `history.start` | 2016-12-31 | First historical sampling date |
| `history.end` | Acquisition configuration date | Frozen when the experiment configuration is saved |
| `history.interval_months` | 6 | Calendar spacing, using UTC end-of-day cutoffs |
| `include_tests` | false | Include tests in the primary source population |
| `include_vendored` / `include_generated` | false | Include classified vendored/generated files |
| `overlap_threshold` | 0.5 | Minimum byte-span intersection-over-union for relaxed agreement |

CLI options include `--resume`, `--output-root`, `--repo-count`, `--seed`, `--runs`, `--rule-versions`,
`--latest-version`, `--history-start`, `--history-end`, `--history-repos`,
`--interval-months`, `--no-history`, `--include-tests`, `--include-vendored`,
`--include-generated`, and `--overlap-threshold`. `--no-network` requires
complete existing local clones. Full options:

```bash
uv run python -m analysis_experiments.run --help
```

Selection balances populated star bands, redistributes shortages, and samples
without consulting idiom detections. It refuses an undersized candidate frame.
The selection manifest freezes the candidate frame, sample size, and seed;
`pins.json` freezes repository commits and collection policy. Start a new
default experiment or use another output root for a different selection or
acquisition policy. No failed repository is
silently replaced by a different candidate.

Support metadata is read at each source snapshot from packaging declarations,
classifiers, then CI. It is advisory metadata, can be unknown, and is not
inferred from detected idioms. Dynamic setup files are not executed. A rule
folder's Python version describes the generated detector, not the scanned
repository's required interpreter. These experiments do not enforce runtime
eligibility or classify an entire file as modern/legacy.

## Experiments and controls

| Experiment | Vary | Hold fixed | Measurements and figures |
| --- | --- | --- | --- |
| Models | Generation run | Current source SHAs, rule snapshot, parser, comparable target/file domain | Exact-span, one-to-one overlapping-span, and file-set Jaccard; unique detections; prevalence robustness |
| Versions | Rule snapshot within a generation run | Current source trees, parser, shared targets | Registry growth, body/metadata changes, gained/retained/lost occurrences; agreement by idiom age |
| Repositories | Repository and support/size groups | Rule snapshot, parser, source inclusion policy | Occurrence density per KLOC, file/repo prevalence, concentration, co-occurrence |
| History | Source snapshot date | Repository cohort, latest detector per generation run, parser, inclusion policy | Density/prevalence trajectories; first observed detection with censoring and interval bounds |

Multiple rules matching the same idiom at exactly the same span are merged;
the occurrence retains all matching rule IDs and form metadata. Different or
nested spans remain distinct. This is exact-span deduplication, not a claim
that every remaining row is a different semantic construct.

Exact comparisons use `(repo, commit, file, idiom, start_byte, end_byte)`.
Relaxed comparisons match spans one-to-one within the same source file and
idiom; they do not merge overlapping spans transitively. Interpret the relaxed
metric as agreement under a documented overlap policy, not ground truth.

Primary analyses pool rules by idiom, including different recorded forms.
The artifacts retain `modern_from`, `legacy_from`, rule IDs, and the rule's
form status for audit. Those fields are generated metadata; equivalent form
coverage across models must not be assumed from a shared PEP number.

Parsing recovery, missing sources, malformed rules, and runtime rule failures
are recorded explicitly. Comparisons restrict their denominators to compatible
successful target/file domains. Unsupported detectors and empty-positive sets
are reported separately. Sources are currently scanned as strict UTF-8;
other encodings produce visible `source_error` records and are excluded from
comparable detection denominators.

Historical inventories come from each sampled commit's complete tree,
including files absent from today's branch. The first-parent committer-time
sampling clock and repeated commit SHAs are recorded. First observed use is
bounded by the sample interval; use present in the first observable snapshot
is left-censored. Repository size, file availability, incomplete history, and
backports can affect interpretation. A popularity-stratified candidate sample
does not represent all Python projects.

## Output layout

The default parent directory contains separate experiments and small pointers:

```text
data/processed/analysis_experiments/
  <timestamp>/                  a real experiment
  demo_<timestamp>/             a demo experiment
  latest.json                   latest real experiment pointer
  latest_demo.json              latest demo experiment pointer
  main/                         earlier named experiment, if present
  demo/                         earlier named demo, if present
```

All paths below are relative to the selected experiment directory, such as
`data/processed/analysis_experiments/<timestamp>/`. The same layout applies
to an existing named run such as `main/`:

```text
experiment_config.json            effective settings
selection.json                   sample method, frame hash, stratum counts
repos_selected.jsonl / .csv       selected repositories
pins.json                        immutable source refs and collection policy
snapshots.jsonl / .csv            current and historical source snapshots
files.jsonl                      source inventory with SLOC and content hashes
sources/<hash>.py                local cached third-party source bytes
inventory_rulesets.json           independent preflight registry
rules_inventory.csv              per-rule validity and metadata
rulesets.json                    registry used by the active scan index
scan_index.json                  active job list; no stale-job globbing
occurrence_store.sqlite3         resumable derived SQLite occurrence/count cache
occurrences.csv.gz               streaming export of all active occurrence spans
occurrences_export.json          export schema, row count, hashes
jobs/<ruleset>/<snapshot>/
  occurrences.jsonl              source spans and contributing rule IDs
  file_status.jsonl              zero-hit and failed files included
  rule_errors.jsonl              preflight/runtime diagnostics
  status.json                   timing, hashes, tool versions, counts
reports/
  models/                       CSVs and SVGs for model comparisons
  versions/                     registry and detection evolution
  repositories/                 prevalence, spread, groups, co-occurrence
  history/                      temporal summaries and first observed use
  quality/                      execution and coverage diagnostics
```

Generated source caches and experiment outputs are gitignored under `data/`.
CSV/JSONL artifacts are machine-readable; SVG figures open directly in a web
browser or vector editor. Open `reports/index.html` to browse figures and
download tables together. Keep the manifests with any exported analysis.

The combined occurrence CSV is gzip-compressed to limit storage and can be
read directly by tools such as pandas (`read_csv` supports `.csv.gz`). It
retains rule-version and source-snapshot provenance, plus `target_complete`.
Use the file inventories/status tables for absence and coverage denominators.

Repository domains are not guessed. Supply a `domain` field in candidate rows
before freezing the selection if domain-specific comparisons are desired;
otherwise those rows remain in the explicit unknown domain group.

## Verification

```bash
uv run pytest tests/test_analysis_acquisition.py tests/test_analysis_scanner.py \
  tests/test_analysis_reports.py tests/test_analysis_pipeline.py \
  tests/test_analysis_occurrence_store.py tests/test_analysis_run_routing.py
```

Tests use local repositories and synthetic rules; they make no paid model calls
and do not mine live GitHub projects.
