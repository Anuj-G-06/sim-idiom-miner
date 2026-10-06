# Layer 1, as built — running it end to end

Four commands. Parameters in, target repositories out.

```bash
python -m miner.run          --per-band 110 --out candidates.jsonl        # 1-2  frame + gates
python -m miner.build_files  --corpus candidates.jsonl                    # 3-4  acquire + columns
python -m miner.finalise     --files files.jsonl --target 50              # 5-6  rank + cut
```

## The order, and why it is this order

```
filter  ──>  columns  ──>  rank  ──>  cut
```

Nothing is ranked until the columns exist. The earlier design ranked on API
metadata at stage 3 and cut to 50 before cloning anything, which fixed the
corpus on reputation — stars and a file count — before a single property of the
code had been measured. Stage 2 now only **gates**; every survivor goes forward.

A repository padded with vendored copies must still not out-rank one holding
the same amount of its own code — but that is settled by **path**
(`is_vendored`, `is_generated` → excluded from `sloc_original`), not by
comparing contents. See *Why dedup is not here* below.

One numbering, used in `criterion-v1.yaml` and here. It is execution order and
it has no gaps — an earlier version had two schemes that disagreed, so "stage
7" meant *eligibility* in the spec and *rank* in this file.

| stage | module | reads | writes | PEPs? |
|---|---|---|---|---|
| 0 derive | `peps.py` | `data/pep_registry.json` | floor + window | **yes** |
| 1 frame | `run.py` | GitHub search, 4 star bands | — | no |
| 2 gates | `gates.py` | ~2 API calls/candidate | `candidates.jsonl` | no |
| 3 acquire | `build_files.py` | blobless clone | pinned SHA | no |
| 4 columns | `filetable.py` · `files.py` · `floor.py` · `repotable.py` · `commits.py` · `blobs.py` | the clone, at each commit | `files.jsonl` + `repo_commits.jsonl` + `repos.jsonl` | no |
| 5 rank | `rank_final.py` | the measured columns | — | no |
| 6 cut | `finalise.py` | | `corpus.jsonl` | no |


Stages 1–6 touch no PEP at all. That is deliberate and it is the load-bearing
property of the design: **one corpus serves many PEP selections.**

Eligibility is not a stage. It is a join —
`files.python_floor_key >= required_version_for(pep)` — and layer 1 emits both
sides. Materialising it would be ~435,000 rows for 16k files × 27 PEPs, all
derivable with a `WHERE` clause, and it would bake one idiom selection into a
corpus whose value is being idiom-independent.

`miner.finalise --peps 604 695` does use the floor, but only to **select the
corpus for the question**: it drops repositories whose declared floor never
reaches the version those PEPs need, so an empty result means "no adoption"
rather than "no opportunity". Default is no filter.

### Two stages were removed, and the spec says so rather than going quiet

| removed | was | why |
|---|---|---|
| prefilter rank | 5 API-metadata terms, cut to 200 before cloning | ranked reputation, not code, and cut before any column existed |
| dedup | MinHash-LSH + a `survival` term | equivalence is AST-level; matching owns it |

Both survive in `criterion-v1.yaml` as blocks with `performed_here: false` and
a rationale, and `tests/test_criterion_matches_code.py` fails if either ever
claims to run again.

## Two grain traps, both hit and both fixed

`files.jsonl` is **one row per (file, commit)**. That grain is the point — the
commit chain is the timeseries, and it is what lets a first use be dated and
compared against its PEP's release. It also breaks anything that assumes one
row per file.

**Profiles.** Summing `sloc` over rows multiplied a repository's size by its
commit depth — `huggingface/accelerate` read as 224,851 SLOC across 745 "files"
when it has 199. Same correction: aggregate distinct files, keep `commit_rows`
separately.

Found by looking at output that seemed implausible, not by a test. A test
exists for it now.

The same grain trap bit the dedup stage before it was removed — comparing rows
scored a file against its own history, so five commits of one unchanged file
read as 80% duplication (72% measured on a two-repo sample, 0.8% after the
fix). Recorded because the trap outlives the stage: anything that compares
files must collapse to one entry per `(repo, file)` first.

## Why dedup is not here

Layer 1 used to run MinHash-LSH over token shingles and feed a `survival` term
into the ranking. Both are gone. The reason is a limitation we measured rather
than assumed:

> Rename every identifier in a function and the token shingles share nothing.
> The clone scores **0.0** similarity.

So text comparison catches byte-identical copies and essentially nothing else.
Everything past that — reformatted code, renamed variables, restructured
equivalents — needs AST normalisation, which is precisely what the **matching
layer** already does, on parsed code blocks that detection has handed it.

Running a weaker version here would have meant dropping files on a judgement
layer 1 cannot defend, *before detection had even seen them*. Instead layer 1
publishes the evidence and stops:

| emitted | what it supports |
|---|---|
| `content_sha256` | exact identity, per `(file, commit)` |
| `identifier_literal_tokens` | Allamanis's ≥20-token triviality threshold |

Path-based exclusion stays, because it is a fact about where a file sits rather
than a claim about what it means: `vendor/`, `third_party/`, `site-packages/`,
`*_pb2.py`, `migrations/` are counted in `sloc_total` but excluded from
`sloc_original`, the volume term. Counted, not deleted.

## Ranking terms

Equally weighted, each a percentile over the pool, none able to see whether
an idiom is present:

| term | measure | why |
|---|---|---|
| volume | `sloc_original` | how much of the repo's own code there is to find idioms in |
| density | AST nodes per SLOC | dense code has more to detect than config-like code |
| documentation | comment ratio, **target band** | rewards maintained code without rewarding docstring-only files |

Three, not four. `health` (`1 − parse_failure_rate`) was removed after the
5 October audit measured it: 16,148 of 16,151 rows parsed, so **18 of 20
repos tied** at a failure rate of 0 and shared one percentile. For 90% of the
pool it contributed a constant, diluting the real terms by 25% while ranking
nothing. Parse health is now a **guard** — `max_parse_failure_rate = 0.10`,
applied before ranking, with every dropped repo named.

## What is still missing

- **File content is read at HEAD**, not at each row's commit. Dates, SHAs and
  the resolved floor are per-commit and correct; the text is current. Reading
  historical blobs costs one git call per row.
- **`--max-chain 20`** caps commits kept per file, and `--max-commits` caps the
  walk. On a tight smoke run that visibly reduced coverage: flask has 83 `.py`
  files but only 43 appeared in the last 3,000 first-parent commits.

## Outputs

`candidates.jsonl` · **`repos.jsonl`** · **`repo_commits.jsonl`** · **`files.jsonl`** · `funnel.json` · `corpus.jsonl`

Any of them as CSV: `python -m miner.export`.

## Three tables, and why there are three

Everything here is time-dependent &mdash; that is the main ingredient of an
evolving benchmark &mdash; so every level is addressable at a *moment*, not
only at HEAD.

```
repos.jsonl          one row per repo             PK  full_name
   ^                                                  what does not change
   |  full_name
   |
repo_commits.jsonl   one row per (repo, commit)   PK  full_name + commit_sha
   ^                                                  the repo's state, over time
   |  full_name + commit_sha
   |
files.jsonl          one row per (file, commit)   PK  + file_path
                                                      the file's state, over time
```

The split is not only tidiness. Three things the pipeline already computed had
nowhere to live and were being thrown away:

- **the floor chain.** `build_files` reconstructs the whole step function to
  resolve each commit's floor, then discards it. The chain is the gate-lag
  signal, and it cannot be rebuilt from the per-commit column — that column
  only reports the floor on days a file happened to change.
- **`floor_source` and `floor_confidence`.** `FloorPeriod` has carried both all
  along and nothing ever wrote them, so a floor inferred from trove classifiers
  was indistinguishable from one the project declared.
- **the profile of every gated repo.** `corpus.jsonl` holds only what survived
  the cut, so the rest were cloned, measured, and forgotten.

Dropping `repo_url` from the file table — it is a function of `full_name` —
saved 0.88 MB of 10.4 MB, 8.5%, spent saying the same thing 16,151 times.

### Content is read at the row's own commit

This is what makes the grain real rather than decorative. Content used to be
read at HEAD: the row knew its own commit and date, the interpreter floor
resolved correctly &mdash; and `loc`, `sloc`, `ast_nodes` and `content_sha256`
all silently described **today's** file. Only 3 of 22 columns actually varied
across a file's commits. The table looked temporal and the measurements were
not.

Reading each blob at its own commit took that to **17 of 22**. The five that
stay fixed (`full_name`, `file_path`, `is_test`, `is_vendored`,
`is_generated`) are genuinely per-file facts.

It is affordable only because of two changes together, measured on this corpus:

| approach | per read | 16,151 rows |
|---|---|---|
| `git show <sha>:<path>`, blobless clone | 225 ms | 61 min |
| `cat-file --batch`, blobless clone | 237 ms | 64 min |
| `cat-file --batch`, **blobs backfilled** | **0.1 ms** | **~1 s** |

The middle row is the one worth knowing: batching alone buys nothing, because
in a partial clone every missing blob is its own network round trip and git
does not coalesce lazy fetches within a batch session. The backfill
(`fetch --refetch` *after* unsetting the clone filter &mdash; it honours the
filter otherwise and downloads nothing) costs about 3 s and 20 MB per repo.

`--at-head` restores the old behaviour for a fast smoke run. It is wrong for
any temporal question, so the manifest records which mode produced each repo.

All gitignored. A corpus meant to be shared is committed deliberately, by hand —
one that differs per machine makes everyone's results incomparable.
