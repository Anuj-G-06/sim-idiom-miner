# peptime — PEP Chronicle

A time-indexed analysis of every Python Enhancement Proposal. It is independent of
`sim/` and `refactorbench`: it reads only public sources and its own clones.

The deliverable is `site/pep-chronicle.html`, published as the "PEP Chronicle" artifact.

## What it answers

1. **The time index** — every PEP with its created, posted, decided, Final and shipped dates.
2. **Trend layers** — volume, releases, lifecycle durations (Kaplan–Meier), outcomes,
   the release-cycle rhythm, change points, people and venues.
3. **Commit semantics** — NLTK analysis of 11,615 python/peps commit messages, validated
   against what each diff actually changed. It decides whether messages can label events.
   They can't (held-out F1 0.71 < 0.80), so every event is defined by its diff.
4. **Idiom adoption in real code** — 17 PEP idioms counted quarterly (2013–2026) in the 20
   most-downloaded PyPI projects that pass fixed gates.
5. **Forecasts** — 2026/2027 PEP volume, 3.15/3.16 content, open-PEP outcomes, and idiom
   adoption, each backtested before use.

Hypotheses H1–H9 were pre-registered in `ANALYSIS_PLAN.md` before any test ran. Verdicts
follow the plan's criteria with Holm correction; null results are reported alongside the rest.

## Reproduce

```bash
uv sync
uv run python -m peptime.sources        # the only networked step: snapshot + MANIFEST.json
uv run python -m peptime.git_status     # status / Python-Version history from python/peps
uv run python -m peptime.index          # canonical per-PEP time index + validation.json
uv run python -m peptime.layers         # trend layers
uv run python -m peptime.commits        # commit table + per-PEP chains
uv run python -m peptime.nlp            # NLTK semantics (train < 2015, test >= 2015)
uv run python -m peptime.chainstats     # burstiness, Markov chains, process variants
uv run python -m peptime.timeseries     # change points, seasonality
uv run python -m peptime.adoption.corpus                                  # networked: PyPI + GitHub
uv run --no-project --python 3.14 python src/peptime/adoption/scan.py      # quarterly idiom scan
uv run python -m peptime.adoption.analyze
uv run --no-project --python 3.14 python src/peptime/adoption/firstuse_files.py
uv run python -m peptime.hypotheses     # H1-H9, Holm
uv run python -m peptime.forecast       # backtested forecasts
uv run python -m peptime.build_site     # site/template.html + data -> site/pep-chronicle.html
uv run pytest                           # detector + parser contract tests
```

Clones live outside this folder, following the workspace convention:
`cache/peps` (python/peps, pinned in `data/raw/MANIFEST.json`) and
`cache/repos/*.git` (bare clones of the corpus).

## Layout

```text
ANALYSIS_PLAN.md         pre-registration (written before any test)
data/raw/                source snapshots + MANIFEST.json (URL, UTC time, bytes, sha256)
data/derived/            every intermediate result, as JSON/CSV
data/nltk_data/          NLTK models used, vendored for reproducibility
src/peptime/             pipeline modules (one per stage, see above)
src/peptime/adoption/    corpus selection, detectors, snapshot scan, adoption analysis
site/template.html       page template; prose numbers are {{placeholders}}
site/pep-chronicle.html  the built artifact
tests/                   detector and git-diff parser tests
```

## Honesty rules the code enforces

- Every number in the page prose is a placeholder filled from computed facts. An unknown
  placeholder is a build error, so no figure is typed by hand.
- External facts on the page were checked against primary sources, and each is quoted
  with its link.
- A decision date is only recorded when a status *transition* is observed. "Final" is
  treated as bookkeeping (PEP 1: set once the implementation is merged), not as a ship date.
- Models that fail to beat a naive baseline in backtest are reported as having lost.
