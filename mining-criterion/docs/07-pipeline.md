# Layer 1, as built — running it end to end

Four commands. Parameters in, target repositories out.

```bash
python -m miner.run          --per-band 110 --out candidates.jsonl        # 1-2  frame + gates
python -m miner.build_files  --corpus candidates.jsonl --out files.jsonl  # 3-4  acquire + columns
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
| 4 columns | `filetable.py` · `files.py` · `floor.py` | the clone | `files.jsonl` | no |
| 5 rank | `rank_final.py` | the measured columns | — | no |
| 6 cut | `finalise.py` | | `corpus.jsonl` | no |
| 7 eligibility | *not built* | files.jsonl + registry | `eligible.jsonl` | **yes** |

Stages 1–6 touch no PEP at all. That is deliberate and it is the load-bearing
property of the design: **one corpus serves many PEP selections.** Change the
idiom set and only stages 0 and 7 re-run.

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

Four, equally weighted, each a percentile over the pool, none able to see
whether an idiom is present:

| term | measure | why |
|---|---|---|
| volume | `sloc_original` | how much of the repo's own code there is to find idioms in |
| density | AST nodes per SLOC | dense code has more to detect than config-like code |
| documentation | comment ratio, **target band** | rewards maintained code without rewarding docstring-only files |
| health | 1 − parse-failure rate | a file that will not parse is invisible to every AST count |

## What is still missing

- **`eligible.jsonl`** — the per-idiom table. `floor.py` resolves the floor at
  any commit and `peps.py` gives each PEP's requirement; joining them is the
  remaining work.
- **`--peps` is not wired into `run.py`**, so the corpus is still selected
  without reference to the idiom set.
- **File content is read at HEAD**, not at each row's commit. Dates, SHAs and
  the resolved floor are per-commit and correct; the text is current. Reading
  historical blobs costs one git call per row.
- **`--max-chain 20`** caps commits kept per file, and `--max-commits` caps the
  walk. On a tight smoke run that visibly reduced coverage: flask has 83 `.py`
  files but only 43 appeared in the last 3,000 first-parent commits.

## Outputs

`candidates.jsonl` · `files.jsonl` · `funnel.json` · `corpus.jsonl`

All gitignored. A corpus meant to be shared is committed deliberately, by hand —
one that differs per machine makes everyone's results incomparable.
