# Understanding the SIM experiment plots and CSVs

This guide explains what each generated artifact measures, how to read it, and
which analysis it supports. The three main groups are **models**, **Python rule
versions**, and **repositories**. Historical repository trends are included in
the repository group.

The outputs describe rule detections in candidate repositories. They do not
use validation labels or establish precision, recall, accuracy, or PEP
compliance.

## Where to find the outputs

New real experiments use a unique timestamped output root:

```text
data/processed/analysis_experiments/<timestamp>/
```

The timestamp uses `America/New_York`. The runner prints the chosen directory
and archives `experiment_config.json` before its first phase. One folder
contains all stages of an experiment, including its scan artifacts and reports.
Default `all`, `select`, and `inventory` commands start a new real experiment;
`collect`, `scan`, and `report` use the latest real experiment. `--resume`
lets a normally new-run command reuse that latest experiment.

The existing 50-repository experiment remains at
`data/processed/analysis_experiments/main/`. A supplied `--output-root`, or a
custom config with a non-null `output_root`, selects a particular named run.
For example:

```bash
# Start a separate experiment with its own timestamped directory.
uv run python -m analysis_experiments.run all

# Continue the latest real experiment, reusing completed work.
uv run python -m analysis_experiments.run all --resume

# Regenerate reports within the latest real experiment.
uv run python -m analysis_experiments.run report

# Regenerate the existing main report specifically.
uv run python -m analysis_experiments.run report \
  --output-root data/processed/analysis_experiments/main
```

Rerunning `report` replaces report files in the selected experiment. It does
not create a new timestamped folder for that phase. The latest real-run pointer
is `latest.json` under the configured `output_base` (default
`data/processed/analysis_experiments/`). If that pointer does not yet exist,
later stages can fall back to the legacy `main/` directory.

Demo runs use separate `demo_<timestamp>/` directories and a
`latest_demo.json` pointer in the same base. `demo --resume` reuses the latest
demo, with legacy `demo/` as a fallback when no demo pointer exists. Demo
activity does not change the latest real experiment. The legacy folders are
retained without automatic migration.

All artifact paths below are relative to the selected experiment root. Open
`reports/index.html` to browse the plots and tables. `reports/index.json`
records the generated artifacts, settings, controls, and interpretation
policies. `experiment_config.json` records the actual experiment settings.

Some SVG filenames contain a stable 12-character hash of a run or idiom. In
this guide, `<run-hash>` and `<idiom-hash>` stand for those identifiers. The
plot title names the corresponding run or idiom.

| Group | What varies? | What stays fixed? | Main question |
| --- | --- | --- | --- |
| Models | Generation run | Current repository commits, parser, source policy, latest rule snapshot, common successful target/file domain | How sensitive are detections and mining conclusions to the generated rules? |
| Versions | Selected Python rule snapshot within a run | Current repository commits, parser, source policy, generation run | How do detector coverage and detected occurrences change across rule snapshots? |
| Repositories | Repository or repository group | Latest rule snapshot, parser, source policy within each run | How widespread, dense, concentrated, or associated are detected idioms? |
| Repository history | Sampled source date/commit | Repository cohort, latest detectors, parser, source policy | How does detected occurrence change over the sampled history? |

The default rule snapshots are `3.8`, `3.10`, `3.12`, and `3.15`. Model,
repository, and historical comparisons use the configured `latest_version`,
which defaults to `3.15`.

## Definitions used throughout

### Units and coverage

- **Generation run:** one generated rule collection, identified by `run_id`.
  Different runs can come from the same model. Comparing four runs does not
  necessarily mean comparing four independent model families.
- **Rule snapshot:** the rule collection generated for a particular Python
  version. Its version is distinct from a repository's declared Python support.
- **Idiom:** a detector target identified by `idiom_id`, with a PEP mapping.
  Several rules/forms can represent one idiom; an idiom count is not a rule
  count or necessarily a distinct-PEP count.
- **Occurrence:** one detected idiom at an exact source span, within one rule
  set and source snapshot. Rules matching the same idiom at the same span are
  pooled, retaining their rule IDs. Overlapping or nested spans remain distinct.
- **Fully valid detector:** all registered rules for that idiom pass preflight
  validation. Actual file/target eligibility also depends on scan success.
- **Eligible file:** an included source file successfully processed for the
  particular target. Parser/source failures and failures affecting that target
  are excluded. Another target in the same partially failed file may remain
  eligible.
- **Common domain:** the intersection of eligible files for the detectors
  being compared. Pairwise comparisons and all-run comparisons can therefore
  use different domains.

Counts pool the registered forms of an idiom, including legacy-side forms
where encoded by the rules. A detected idiom does not, by itself, mean that
the modern form is present. Rule/form metadata is retained for investigation.

In source audits, line numbers are one-based and Unicode-character columns
are zero-based.
Byte offsets refer to UTF-8 source bytes, with an inclusive `start_byte` and
exclusive `end_byte`.

### Agreement and prevalence

For occurrence sets `A` and `B` on a common successful domain:

```text
Exact Jaccard = identical spans / distinct spans in either set

Span IoU = byte intersection length / byte union length

Overlap Jaccard = M / (|A| + |B| - M)
```

`M` is the maximum number of one-to-one occurrence pairs with IoU at least
`overlap_threshold` (default `0.5`). Pairs must belong to the same snapshot,
file, and idiom. One occurrence cannot match several occurrences. The matching
maximizes the number of pairs, rather than total IoU.

```text
File prevalence = files with a detection / eligible files

Repository prevalence = repositories with a detection / eligible repositories

Occurrences per KLOC = 1,000 × occurrences / eligible source lines of code
```

SLOC excludes blank and comment-only lines. A file with several occurrences
contributes one matched file but several occurrences.

### Reading missing values and plots

- A numeric **zero** can mean a detector ran successfully and found no hits.
  A blank/null value or gray cell means the metric is unavailable or undefined.
  Always inspect the status and eligible-domain counts.
- If both compared occurrence sets are empty, Jaccard is null, not `1`.
- Bar charts sort values from largest to smallest and show at most **35**
  entries. Heatmaps show at most the first **45 labels on each axis**; this is
  not a selection of the 45 largest values. CSVs retain the complete data.
- Heatmap color intensity is scaled to that figure's maximum. Read the numeric
  values/CSV when comparing different figures. Gray is not the lowest score.
- Agreement and disagreement describe detector consistency. Several detectors
  can agree on the same false positive or share the same omission.

## 1. Across models / generation runs

Artifacts live in `reports/models/`. These comparisons use current pinned
repository code and the latest rule snapshot. For fair comparisons, each
metric restricts its files to the relevant successful common domain.

### CSVs

#### `model_agreement.csv`

**One row:** generation-run pair × idiom.

`common_files` and `common_sloc` describe the pair's comparison population.
`occurrences_a` and `occurrences_b` count detections there. The table reports
`exact_shared`, `exact_union`, `exact_jaccard`, `overlap_shared`,
`overlap_jaccard`, `overlap_only_a`, `overlap_only_b`, and `file_jaccard`.
File Jaccard compares files with detections while ignoring span boundaries.

**Helps analyze:** rule stability, idioms with cross-run disagreement, and
relative detector breadth. High file/overlap agreement with lower exact
agreement suggests that span boundaries explain some differences. Low overlap
agreement warrants inspection of the actual matched constructs.

Compare occurrence counts only alongside coverage. A missing/invalid detector
does not supply evidence of successful non-detection.

#### `model_agreement_summary.csv`

**One row:** generation-run pair, summarized across idioms.

- `macro_exact_jaccard` / `macro_overlap_jaccard`: arithmetic mean of defined
  per-idiom scores, giving each included idiom equal weight.
- `micro_exact_jaccard` / `micro_overlap_jaccard`: pool shared and union counts
  before taking the ratio, giving frequent idioms greater influence.
- Coverage fields count idioms with common successful files and with a
  nonempty exact union.

**Helps analyze:** overall sensitivity to generation run. A high micro score
and lower macro score can mean agreement is stronger for frequent idioms than
for less frequent ones. Check the per-idiom table to establish which ones.

#### `occurrence_disagreements.csv`

**One row:** an overlap-matched pair or an unmatched occurrence in a comparison.

Despite the filename, this table includes `match_status = matched`, `only_a`,
and `only_b`. It records repository, commit, original file path, both sides'
line/column and byte spans, matched-code hashes, rule IDs, form statuses, and
the pair's IoU.

**Helps analyze:** concrete reasons for disagreement. Filter `only_a` and
`only_b` to inspect examples detected by one run. Inspect matched rows with
different coordinates to investigate boundary choices. These rows support
manual review; `only_a` does not establish a false positive or false negative.

#### `model_unique_detections.csv`

**One row:** generation run × idiom, on a domain shared by **all** latest runs.

Only idioms with valid detector coverage in every compared run are eligible.
`exact_occurrences` counts that run's detections; `exclusive_occurrences`
counts exact spans found only by that run; `shared_occurrences` counts spans
also found by at least one other run; `all_run_occurrences` counts unanimous
spans. Thus `exact_occurrences = exclusive_occurrences + shared_occurrences`.

**Helps analyze:** whether a run produces many distinctive detections and
which idioms drive that behavior. Exact-span exclusivity can arise from
boundary differences, so compare it with the overlap results before concluding
that a run detects additional constructs.

#### `cross_model_occurrence_membership.csv`

**One row:** distinct exact-span occurrence in the all-run common domain.

It lists the source identity, span, detecting `run_ids` / `ruleset_ids`,
`runs_detecting`, and `runs_compared`.

**Helps analyze:** unanimous versus partial consensus and the source examples
behind exclusive counts. For example, select `runs_detecting = runs_compared`
for unanimous detections or `runs_detecting = 1` for exclusive spans.

#### `mining_robustness.csv`

**Ordinary row:** generation-run pair × commonly supported idiom.

Within each repository, both runs use the same successful files. The table
compares repository prevalence, its absolute difference between runs, and
Spearman correlation between repository rankings by file prevalence.
Spearman near `1` means similar ordering; near `0` means little rank
association; a negative value means reversed ordering. It is null when there
are too few observations or a constant vector.

The special `idiom_id = __idiom_prevalence_rank__` row instead correlates the
ranking of **idioms** by repository prevalence. Its other metric fields are
intentionally blank.

**Helps analyze:** whether higher-level conclusions survive detector changes.
Two runs can disagree on exact source spans yet still identify similar
repository prevalence and repository rankings.

#### `repo_rank_inputs.csv`

**One row:** generation-run pair × idiom × eligible repository.

It exports `common_files`, `file_prevalence_a`, and `file_prevalence_b`, which
are the inputs to the ordinary repository-rank correlations above.

**Helps analyze:** which repositories drive rank disagreement and how to
reproduce or extend the robustness analysis. These values can support a
scatter plot, but the current reporter does not generate a rank/scatter SVG.

### Plots

| Plot | What is displayed? | What it helps analyze |
| --- | --- | --- |
| `macro_exact_jaccard.svg` | Run × run heatmap of macro exact-span Jaccard from `model_agreement_summary.csv`. | Which generation runs produce similar exact occurrence sets? Higher means stronger agreement. The diagonal is uncomputed/gray. |
| `macro_overlap_jaccard.svg` | Run × run heatmap of macro one-to-one overlap Jaccard. | Does agreement improve when modest boundary differences are tolerated? Compare with the exact heatmap. |
| `disagreement_by_idiom.svg` | Horizontal bars: idiom versus mean defined pairwise `1 - overlap_jaccard`. | Which idioms are most sensitive to generation run? Higher means more disagreement, not a higher error rate. |
| `unique_detections.svg` | Horizontal bars: `run / idiom` versus exclusive exact-span occurrence count. | Which run/idiom combinations produce distinctive detections? Raw counts are influenced by idiom frequency. |
| `prevalence_sensitivity.svg` | Horizontal bars: idiom versus mean absolute difference in repository prevalence across applicable run pairs. | How much does the conclusion about an idiom's spread change with the run? Lower means greater stability. A value of `0.10` is a 10-percentage-point difference. |

**Suggested reading order:** summary heatmaps → per-idiom agreement → source
audits → all-run uniqueness → mining robustness. Pairwise and all-run domains
can differ; their counts should not be compared as if they shared one population.

## 2. Across Python rule versions

Artifacts live in `reports/versions/`. Repository code stays fixed while the
generated rule snapshot changes within a run. This measures detector evolution,
not changes to repository code over time.

Comparisons use adjacent **selected** snapshots. With the defaults, the
transitions are `3.8 → 3.10`, `3.10 → 3.12`, and `3.12 → 3.15`; they are not
individual-release transitions.

### CSVs

#### `registry_growth.csv`

**One row:** generation run × rule snapshot.

It records total, valid, and invalid rule counts; distinct idiom and PEP
counts; fully valid idiom/PEP coverage; and total matcher complexity.
`fully_valid_idioms` requires every rule for that idiom to pass preflight.
`fully_valid_peps` counts distinct PEPs represented by those valid idioms;
it does not certify that every feature of each PEP is implemented.

**Helps analyze:** detector-registry growth, differences in how many rules
runs generate, and how much nominal coverage survives preflight validation.
More rules alone does not establish broader or more accurate coverage.

#### `idiom_rule_complexity.csv`

**One row:** generation run × rule snapshot × idiom.

It records rule counts and validity, `fully_valid_target`, introduction
version, `age_in_minor_releases`, complexity total/maximum, and form statuses.
Age is the difference between rule-snapshot and introduction **minor version
numbers**, when both have the same major version. It is not elapsed years or
time since a PEP was written.

Structural complexity recursively counts dictionary keys in the matcher
configuration (`rule`, `constraints`, `utils`), traversing lists. Scalar text
does not add complexity. This is a measure of configuration structure, not
semantic difficulty or runtime cost.

**Helps analyze:** idioms requiring larger/more numerous matcher definitions,
variation across runs, and associations between idiom age, coverage, and rule
structure. Use generation logs or review to support claims about generation
difficulty.

#### `rule_changes.csv`

**One row:** stable rule ID × run × adjacent selected-snapshot transition.

`event` is `added`, `removed`, `body_changed`, `metadata_changed`, or
`unchanged`. Body changes are detected using matcher-config hashes; metadata
changes are reported when the body hash is unchanged. If both change, the
event is `body_changed`. The table also records before/after validity and
config hashes. Renaming a rule appears as removal plus addition.

**Helps analyze:** whether registry growth comes from new rules, edits to
existing matchers, or metadata changes. Join rule IDs back to the registry
and YAML when explaining a detection change.

#### `occurrence_changes.csv`

**One row:** run × selected-snapshot transition × idiom in either snapshot's
valid coverage.

It contains the pairwise agreement/count fields and a `coverage_change`:
`retained`, `added_detector`, or `removed_detector`. For retained detectors,
on common successful files:

- `retained_occurrences`: one-to-one overlap-matched earlier/later occurrences.
- `gained_occurrences`: later-only occurrences under that overlap policy.
- `lost_occurrences`: earlier-only occurrences under that policy.

Gained/lost/retained change counts are blank for added or removed detectors.
The earlier absence of a detector is not evidence that the idiom was absent
from the fixed repository code.

**Helps analyze:** behavioral stability of existing detectors across rule
versions, separately from newly available coverage. A changed detection is
not automatically a correctness regression. Retained overlap matches can
still have different exact boundaries.

#### `occurrence_change_audit.csv`

**One row:** matched, earlier-only (`only_a`), or later-only (`only_b`)
occurrence in a rule-snapshot comparison.

It retains repository/commit/file, both spans, rule IDs, form statuses,
matched-code hashes, and IoU. Use the ruleset pair to connect a row to the
version transition in `occurrence_changes.csv`.

**Helps analyze:** which concrete code examples explain gains/losses and
whether a matcher edit changed syntax coverage or only span boundaries.
The audit contains matched rows as well as changed rows.

#### `agreement_by_idiom_age.csv`

**One row:** latest-snapshot generation-run pair × idiom, annotated with
introduction version and age in minor releases.

The table records `overlap_jaccard`, both occurrence counts, and
`common_files`. Although stored under versions, it reuses cross-run agreement
at the **fixed latest rule snapshot**; it does not calculate cross-run
agreement separately at every historical rule version.

**Helps analyze:** whether older and newer idioms show different cross-run
consistency. Frequency, detector coverage, and idiom type can also explain
differences, so an age association does not establish an age effect.

#### `generation_effort.csv`

**One row:** supplied raw generation-log event.

It retains source path, event index, optional run/version, event/type, status,
and the raw event. Logs are not normalized into retry counts, cost, duration,
or a difficulty score. `generation_effort_status.json` states whether events
were available; an empty/header-only CSV with `unavailable` means there is
no evidence to score effort, rather than zero generation effort.

**Helps analyze:** generation attempts or failures when the supplied log
schema actually records them. Final YAML files alone cannot establish how
many attempts were required.

### Plots

| Plot | What is displayed? | What it helps analyze |
| --- | --- | --- |
| `registry_growth.svg` | X: selected Python rule snapshot. Y: number of fully valid idiom detectors. One line per generation run. | How does usable target coverage grow or shrink? This chart plots idiom coverage, not raw rule count or PEP count. |
| `occurrence_changes.svg` | X: `run: version_from → version_to`. Y: idiom. Cell: gained + lost occurrences for a comparable transition; gray means unavailable. | Which detectors change behavior most on the same source code? Inspect coverage and the audit before interpreting a large count. |
| `agreement_by_idiom_age.svg` | X: age in minor releases. Y: unweighted mean defined overlap Jaccard across pair/idiom observations at that age. | Do older/newer idioms have different cross-run consistency at the latest snapshot? Check contributing rows and counts in the CSV. |

**Suggested reading order:** coverage growth → rule/config changes →
occurrence changes → source audit → age/complexity associations. The parser
is held fixed, so these outputs do not test parser upgrades or establish
support for new syntax in a different parser version.

## 3. Across repositories

Current-snapshot artifacts live in `reports/repositories/`. Within each
generation run, the latest detector snapshot and source inclusion policy stay
fixed. Repository comparisons are produced separately for each run rather
than merging all runs into one occurrence count.

### 3.1 Current repository CSVs

#### `repo_idiom_prevalence.csv`

**One row:** latest generation-run ruleset × current repository × idiom.

It records the pinned commit, inventory/eligible files, eligible SLOC,
matched files, occurrences, file prevalence, occurrences/KLOC, Python support
floor, star stratum, and domain. The table includes unsupported idioms with
`missing_or_invalid_detector` and valid targets with no usable files as
`no_successful_files`. Their match metrics are blank. Successful zero-hit
cells contain numeric zeros.

**Helps analyze:** how strongly an idiom occurs in each repository after
accounting for code volume and coverage. Prefer prevalence or density when
comparing differently sized repositories, and retain counts as supporting
evidence.

#### `idiom_spread.csv`

**One row:** latest generation-run ruleset × idiom, aggregated across eligible
current repositories.

| Metric | Meaning |
| --- | --- |
| `eligible_repositories` / `repositories_with_detection` | The denominator and numerator of repository prevalence. |
| `repo_prevalence` | Fraction of eligible repositories with at least one detection. |
| `occurrences` | Total eligible occurrences across repositories. |
| `pooled_file_prevalence` | Sum of matched files divided by sum of eligible files; larger repositories have more influence. |
| `mean_repo_file_prevalence` | Mean of repository file prevalences; repositories have equal weight. |
| `pooled_occurrences_per_kloc` | Density computed from total occurrences and total eligible SLOC. |
| `mean_repo_occurrences_per_kloc` | Mean of per-repository densities; repositories have equal weight. |
| `top_repo_occurrence_share` | Largest repository's occurrence count divided by total occurrences. |
| `concentration_hhi` | Sum of squared repository occurrence shares. Undefined when there are no occurrences. |

**Helps analyze:** prevalence versus concentration. An idiom can have many
occurrences but appear in only a few repositories. With occurrences present,
HHI approaches `1` when one repository dominates; equal distribution over
`N` positive repositories gives `1/N`. Compare eligible/positive repository
counts alongside HHI.

#### `repo_group_comparison.csv`

**One row:** run × idiom × grouping dimension × group value.

The grouping dimensions are `python_floor`, `star_stratum`, and `domain`.
The table reports repository count, repository prevalence, and equal-weight
means of repository file prevalence and occurrence density. Unknown metadata
remains an explicit `unknown` group.

**Helps analyze:** associations between detections and declared Python
support, popularity bands, or project domains. Check group sizes before
comparing means. `star_stratum` is a popularity band, not a code-size band.
Domains require supplied metadata; they are not automatically inferred.

`python_floor` is an advisory minimum-support estimate from packaging,
classifiers, or CI. It is not the rule snapshot, a verified runtime, or proof
of compatibility. Group differences do not establish causal effects.

#### `idiom_cooccurrence.csv`

**One row:** run × pair of valid idioms.

For each repository, both idioms are evaluated on their common successful
files. The table reports common eligible files/repos, counts with both/either
idiom, and file/repository Jaccard:

```text
File Jaccard = files containing both idioms / files containing either idiom
Repo Jaccard = repos containing both idioms / repos containing either idiom
```

For repository co-occurrence, the idioms can appear in different files within
the common domain. File co-occurrence requires the same file, but does not
require overlapping source spans. An empty union has a null score.

**Helps analyze:** idiom combinations that tend to occur in the same files or
projects. High co-occurrence is an association, not evidence of dependency or
causation. Common domains can differ between idiom pairs.

### 3.2 Current repository plots

Each template below produces a plot per latest generation run.

| Plot | What is displayed? | What it helps analyze |
| --- | --- | --- |
| `repo_prevalence_<run-hash>.svg` | X: idiom. Y: repository. Cell: file prevalence from `repo_idiom_prevalence.csv`. | Repository heterogeneity: where is each idiom widely used within the included files? |
| `idiom_spread_<run-hash>.svg` | Horizontal bars: idiom versus repository prevalence. | Which idioms are broadly distributed across eligible projects? |
| `concentration_<run-hash>.svg` | Horizontal bars: idiom versus occurrence-share HHI. | Which idioms are dominated by a small number of repositories? Use with the spread plot. |
| `cooccurrence_<run-hash>.svg` | Idiom × idiom heatmap of **repository** Jaccard. The diagonal is uncomputed/gray. | Which idioms tend to occur together across repositories? File-level Jaccard is in the CSV, not this heatmap. |
| `group_density_python_floor_<run-hash>.svg` | X: declared support-floor group. Y: idiom. Cell: mean repository occurrences/KLOC. | Are detected idioms denser in particular support-floor groups? |
| `group_density_star_stratum_<run-hash>.svg` | X: popularity band. Y: idiom. Cell: mean repository occurrences/KLOC. | Do repository popularity groups show different occurrence densities? |
| `group_density_domain_<run-hash>.svg` | X: supplied domain group. Y: idiom. Cell: mean repository occurrences/KLOC. | Are idioms concentrated in particular project domains? A single `unknown` group cannot answer domain-specific questions. |

If no latest-version ruleset exists, `repo_prevalence.svg` is a placeholder
explaining the lack of comparable data.

### 3.3 Repository evolution over time

These artifacts live in `reports/history/`, even though they belong to the
repository-analysis axis. The default history cohort contains 10 selected
repositories sampled at six-month intervals. The latest detectors are held
fixed while historical source trees change; those trees include files later
deleted from the current branch.

#### Historical CSVs

| CSV | One row represents | What it measures and helps analyze |
| --- | --- | --- |
| `adoption_timeseries.csv` | Run × repository × sampled date × valid idiom. | Per-date commit, snapshot status, eligible files/SLOC, matched files, occurrences, file prevalence, density, support floor, and repeated/canonical commit markers. Supports individual-project trajectories and investigation of apparent jumps. |
| `adoption_aggregate.csv` | Run × idiom × sampled date. | Repository prevalence and equal-weight means of repository density/file prevalence over the eligible cohort. It also records eligible repository count, unique commits, and repeated-commit time points. Supports cohort trends while exposing coverage changes. |
| `first_observed_use.csv` | Run × repository × idiom. | First sampled positive date/commit, earlier negative boundary, observation status, eligible/unavailable snapshot counts, introduction version, release metadata, and release-to-first-observation days when available. Supports bounded first-observation analysis. |
| `support_change_events.csv` | Observed repository support-floor transition. | Before/after known floors, sampled dates, commit, and domain. Helps place detection changes alongside observed support-declaration changes; it does not establish that one caused the other. |

`first_observed_use.csv` distinguishes four observation statuses:

- **`interval_censored`:** a fully scanned earlier negative exists. The
  sampled transition falls in `(last_negative_date, first_observed_date]`.
- **`left_censored`:** no fully scanned earlier negative exists. Presence
  could predate the first observed positive; the exact beginning is unknown.
- **`not_observed`:** eligible snapshots exist, but none has a detection.
- **`no_eligible_snapshots`:** there is no usable observation population.

A prior zero supplies a negative boundary only if all inventoried files were
eligible for that target. Before-repository-history or otherwise unavailable
snapshots are missing observations rather than evidence of absence. Repeated
commits remain visible at scheduled dates, but count once as independent
evidence for first observation.

Historical dates reflect first-parent commit sampling. A positive at a
sampled date is not necessarily the first-ever use: the feature might have
appeared, disappeared, or been backported between observations. Release-lag
calculations use **actual** release dates only, excluding expected/provisional
release dates. Negative lags are possible when pooled forms include older
constructs.

#### Historical plots

| Plot | What is displayed? | What it helps analyze |
| --- | --- | --- |
| `density_<idiom-hash>.svg` | X: sampled date. Y: mean repository occurrences/KLOC. One line per run. | How does occurrence density change over time under fixed detectors? |
| `file_prevalence_<idiom-hash>.svg` | X: sampled date. Y: mean repository file prevalence. One line per run. | Does the idiom spread across more files within eligible projects? |
| `cohort_coverage_<idiom-hash>.svg` | X: sampled date. Y: number of eligible repositories. One line per run. | Could a changing observation cohort explain a density/prevalence trend? Read alongside both trend plots. |
| `first_observed_lag.svg` | Horizontal bars: `run / repo / idiom` versus days from Python release to first sampled detection. | Compare sampled lags among interval-censored observations with actual release dates. Left-censored observations are excluded from this plot and remain in the CSV. |

If no eligible history exists, `adoption_timeseries.svg` is a placeholder.
Despite the `adoption_*` filenames, the current metrics pool registered forms;
these plots do not independently establish adoption of a modern syntax form.

**Suggested reading order for repositories:** per-repo prevalence → idiom
spread and concentration → group comparisons → co-occurrence → historical
trends with cohort coverage → first-observation audit. Compare conclusions
across generation runs using the model robustness outputs.

## Shared coverage checks and source evidence

These artifacts support all three groups. Check them before interpreting low
counts, missing plots, or apparent absence.

| Artifact | What it represents | How it supports analysis |
| --- | --- | --- |
| `reports/quality/scan_quality.csv` | One row per ruleset/snapshot job: status, inventory and processed-file counts, parse/source/rule failures, deduplicated occurrence count, and diagnostic paths. | Distinguish low occurrence from incomplete scanning. Job occurrence totals can include incomplete-target rows excluded from scientific summary domains. |
| `reports/quality/invalid_rules.csv` | One row per invalid registered rule, with run, rule version, idiom, and error. | Explain unavailable detector coverage. An invalid detector is not a successful negative. |
| `reports/quality/snapshot_coverage.csv` | One row per requested snapshot, with date, repo, kind, commit, status, and repeated-commit markers. | Identify unavailable dates and repeated source states; duplicate commits are tracked within repository and snapshot kind. |
| `reports/quality/scan_failures.svg` | Horizontal bars: job versus parse + source + rule file-failure counts. | Prioritize coverage problems for investigation; the CSV contains all jobs. |
| `repos_selected.csv` | Selected candidate repositories, selection order, strata, and supplied metadata. | Establish the studied population and group sizes. Findings describe this sample, not a representative estimate of the whole Python ecosystem. |
| `snapshots.csv` | Requested current/historical source states, pinned commits, included volume, status, and support metadata. | Trace comparisons to exact code states and check cohort availability. |
| `rules_inventory.csv` | Per-rule metadata, matcher/config hashes, structural complexity, validity, and diagnostics. | Connect aggregate coverage or changes back to the generated rules; full matcher definitions are in `rulesets.json` and the original YAML. |
| `occurrences.csv.gz` | Streaming export of all active occurrence shards, including run, rule version, source snapshot, repo/commit/file, exact spans, rule IDs, forms, and `target_complete`. | Perform additional occurrence-level analysis or locate examples. Do not treat every exported row as eligible for every comparison; apply the relevant coverage/status policy. |

`files.jsonl` and per-job `file_status.jsonl` provide the included-file and
success/failure populations behind zero-hit results. Per-job
`occurrences.jsonl` and `rule_errors.jsonl` provide detailed detections and
diagnostics. `occurrence_store.sqlite3` is the derived, resumable query cache;
it is an implementation artifact rather than a separate experiment result.

For any written finding, record the run(s), rule snapshot, target(s),
comparison domain, metric, source CSV, and representative audited examples.
This makes the statement reproducible and separates measured detection
patterns from explanations that still require review.
