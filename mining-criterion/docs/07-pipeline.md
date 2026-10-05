# Layer 1, as built — running it end to end

Four commands. Parameters in, target repositories out.

```bash
python -m miner.run          --per-band 110 --out candidates.jsonl   # 1-2  frame + gates
python -m miner.build_files  --corpus candidates.jsonl --out files.jsonl   # 5-6  acquire + columns
python -m miner.finalise     --files files.jsonl --target 50         # 7-9  dedup + rank + cut
```

## The order, and why it is this order

```
filter  ──>  columns  ──>  dedup  ──>  rank  ──>  cut
```

Nothing is ranked until the columns exist. The earlier design ranked on API
metadata at stage 3 and cut to 50 before cloning anything, which fixed the
corpus on reputation — stars and a file count — before a single property of the
code had been measured. Stage 2 now only **gates**; every survivor goes forward.

Dedup runs before ranking because a repository padded with vendored copies must
not out-rank one holding the same amount of original code.

| stage | module | reads | writes |
|---|---|---|---|
| 0 derive | `peps.py` | `data/pep_registry.json` | floor + window |
| 1 frame | `run.py` | GitHub search, 4 star bands | — |
| 2 gates | `gates.py` | ~2 API calls/candidate | — |
| — emit | `run.py` | | `candidates.jsonl` |
| 5 acquire | `build_files.py` | blobless clone | pinned SHA |
| 6 columns | `filetable.py` · `files.py` · `floor.py` | the clone | `files.jsonl` |
| 7 dedup | `dedup.py` | `files.jsonl` | `dedup-report.json` |
| 8 rank | `rank_final.py` | the deduped columns | — |
| 9 cut | `finalise.py` | | `corpus.jsonl` |

## Two grain traps, both hit and both fixed

`files.jsonl` is **one row per (file, commit)**. That grain is the point — the
commit chain is the timeseries, and it is what lets a first use be dated and
compared against its PEP's release. It also breaks anything that assumes one
row per file.

**Dedup.** Comparing rows scored a file against its own history: five commits of
one unchanged file looked like 80% duplication. Measured at 72% on a two-repo
sample before the fix, 0.8% after. It would have fed the `survival` ranking term
and penalised precisely the long-lived repositories this study wants.
`dedup_file_rows()` collapses to one entry per `(repo, file)`, compares those,
and propagates each verdict across that file's whole chain.

**Profiles.** Summing `sloc` over rows multiplied a repository's size by its
commit depth — `huggingface/accelerate` read as 224,851 SLOC across 745 "files"
when it has 199. Same correction: aggregate distinct files, keep `commit_rows`
separately.

Both were found by looking at output that seemed implausible, not by a test.
Tests exist for both now.

## Ranking terms

Five, equally weighted, each a percentile over the pool, none able to see
whether an idiom is present:

| term | measure | why |
|---|---|---|
| volume | distinct SLOC | how much original code there is to find idioms in |
| density | AST nodes per SLOC | dense code has more to detect than config-like code |
| documentation | comment ratio, **target band** | rewards maintained code without rewarding docstring-only files |
| survival | 1 − duplicate rate | what fraction is not a copy of something else |
| health | 1 − parse-failure rate | a file that will not parse is invisible to every AST count |

## What is still missing

- **`eligible.jsonl`** — the per-idiom table. `floor.py` resolves the floor at
  any commit and `peps.py` gives each PEP's requirement; joining them is the
  remaining work.
- **`--peps` is not wired into `run.py`**, so the corpus is still selected
  without reference to the idiom set.
- **Near-duplicate detection is skipped at scale.** `files.jsonl` stores hashes,
  not text, so `finalise` runs exact dedup only and says so in the report. The
  near rate is **unmeasured, not zero**.
- **File content is read at HEAD**, not at each row's commit. Dates, SHAs and
  the resolved floor are per-commit and correct; the text is current. Reading
  historical blobs costs one git call per row.
- **`--max-chain 20`** caps commits kept per file, and `--max-commits` caps the
  walk. On a tight smoke run that visibly reduced coverage: flask has 83 `.py`
  files but only 43 appeared in the last 3,000 first-parent commits.

## Outputs

`candidates.jsonl` · `files.jsonl` · `files.deduped.jsonl` · `dedup-report.json`
· `funnel.json` · `corpus.jsonl`

All gitignored. A corpus meant to be shared is committed deliberately, by hand —
one that differs per machine makes everyone's results incomparable.
