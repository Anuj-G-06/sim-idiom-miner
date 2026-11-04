# TypyBench — how it mined its repositories

**Audit question:** does the TypyBench reproduction contain a mining criterion?
**Answer: yes.** TypyBench has an explicit repository-selection criterion, stated in the
paper. Our own notes missed it because they only examined the *evaluation harness*
(`run.py`, `scripts/evaluation.py`), which does no mining. The upstream package also ships
a **screening tool**, `analyze_repo.py`, that measures part of that criterion.

What is missing is not the criterion but its **reproducibility**: the weights, the term
formulas, the candidate pool, the collection date and any commit pinning are all absent.
The criterion can be described; it cannot be re-run as specified.

- Paper: Dong, Yang, Deng, Jiang, Pekhimenko, Long & Si, *TypyBench: Evaluating LLM Type
  Inference for Untyped Python Repositories*, ICML 2025 (PMLR 267); arXiv
  [2507.22086](https://arxiv.org/abs/2507.22086), submitted 28-Jul-2025.
  Quotes below are from the arXiv HTML (`arxiv.org/html/2507.22086v1`), fetched 2026-09-26.
- Code: `github.com/typybench/typybench` @ `51feed1` (vendored at
  `../code-refactor-benchmarks/upstream/typybench`, MIT).
- Data: one Google Drive zip, 656,943,500 bytes, sha256
  `312b0885a208849ee0225d8fc77f3c6a14df3c7477a67d7a1715d37d1dea239a`, extracted to
  `data/external/typybench/extracted/typybenchdata/` (in sim-idiom-miner, ignored) (51 directories, 50 usable; `pylint/` is empty).

## Stated — the criterion, verbatim from the paper

| step | quote |
|---|---|
| candidate pool | "We select candidate repositories from GitHub's trending repositories and frequently downloaded PyPI Packages." |
| hard gates | "In the initial filtering stage, we enforce the constraints of a maximum of 1.5M tokens, a minimum of 30 Python files, at least 50% typed functions, and valid mypy configurations to ensure the suitability of type inference evaluation." |
| ranking | "We then define a quality score as below and rank the candidate repositories by their score: S = α·S_coverage + β·S_popularity + γ·S_complexity" |
| terms | "S_coverage measures the percentage of typed functions, S_popularity is calculated from the number of GitHub stars and PyPI downloads, and S_complexity considers the depth and variety of type annotations" |
| cut | "The top 50 repositories with the highest candidate scores are selected into the dataset." |
| split | "We split the 50 repositories into Train/Validation/Test splits, with 20/10/20 repositories correspondingly. The 20 test repositories are selected and further split into two sets with 10 repositories each based on the date created to estimate the level of data contamination." |
| untyping | annotations are removed from "function signatures, and variable declarations", and from the "docstring...type hint for the function arguments or returns" |

The split is the one piece worth copying outright: **two test sets divided by repository
creation date, so contamination can be measured rather than assumed.** It is visible in the
shipped data (`split.json`: 20 train / 10 dev / 10 test1 / 10 test2).

## Shipped — what the released code actually does

`src/typybench/cli/analyze_repo.py` is a screening tool, not a crawler. It reads a file of
repository URLs and emits per-repo statistics.

| does | where |
|---|---|
| GitHub metadata: stars, `created_at`, `updated_at`, latest commit sha | `analyze_repo.py:125-143` |
| lists `.py` files through the GitHub contents API | `analyze_repo.py:24-55` |
| counts functions, annotated functions, annotations per function | `analyze_repo.py:69-114` |
| strips annotations from a function (`def f(x: int)` → `def f(x)`) | `analyze_repo.py:117-122` |

So it measures **two of the four gates** (file count, typed-function share) and **one score
input** (stars). Everything else in the criterion is absent from the repository:

- no code that builds the candidate pool (trending / PyPI downloads);
- no code that computes `S_coverage`, `S_popularity`, `S_complexity`, or ranks by `S`;
- no token counting (the 1.5M gate) and no mypy-config validation;
- no commit pinning: the dataset ships plain directories, no `.git`, no manifest of
  upstream URLs or SHAs (`find` over the dataset returns only `LICENSE`, `README.md`,
  `split.json`).

## Missing — what blocks a re-run

Each of these was checked against the paper text and found absent (not "we didn't look"):

1. **Weights α, β, γ — not stated.** Any ranking is unreproducible without them.
2. **Term formulas — not stated.** "Depth and variety of type annotations" has no
   definition, and the three terms have no stated normalisation.
3. **Candidate pool — not stated.** No snapshot date for GitHub trending or PyPI
   downloads, and no count of candidates screened before the top-50 cut. Trending is a
   rolling list, so the pool cannot be reconstructed later at all.
4. **Test split cutoff — not stated.** The date that separates test1 from test2, and which
   set is the newer one, are not given, so the contamination estimate cannot be repeated.
5. **No commit pinning anywhere.** `analyze_repo.py` fetches a `latest_commit`, but the
   released dataset does not carry it. The ground truth cannot be traced back to an upstream
   commit, which rules out any temporal analysis on their artifact as shipped.

## Measurement bugs in the shipped screener

These matter because the same statistics feed the gates. All four are in code we read, not
inferred:

| # | bug | effect |
|---|---|---|
| 1 | `analyze_repository` calls the file walker with `max_depth=1` (`analyze_repo.py:150-155`) although the walker defaults to 3 | only the root and one directory level are listed. For any `src/pkg/sub/...` layout the file count and every function statistic are partial, so "≥30 Python files" and "≥50% typed functions" are not repo-wide values |
| 2 | counts `ast.FunctionDef` only (`analyze_repo.py:81`) | every `async def` is invisible, in numerator and denominator alike. The corpus includes async-heavy repos (fastapi, vllm, TEN-Agent) |
| 3 | annotations counted over `node.args.args` and the return only (`analyze_repo.py:86-88`) | keyword-only, positional-only, `*args` and `**kwargs` annotations are ignored; a function annotated only on keyword-only arguments reads as unannotated |
| 4 | statistics are fetched from the default branch at analysis time | the numbers describe whatever HEAD was that day, while the dataset froze a different snapshot; nothing records either |

## What this means for our mining criterion

Useful to adopt:

- **Gate, then rank.** Cheap hard gates first, a score only over survivors.
- **Split test data by repository creation date** and report contamination instead of
  claiming there is none. Directly relevant to our AI-versus-human dimension.
- **Ship the derived artifact** (they ship `repo_without_types`, saving every user the
  rebuild).

Must not copy:

- **Selection on the outcome.** "≥50% typed functions" picks repos that already adopted the
  thing being measured. For type inference that is a defensible ground-truth requirement;
  for *idiom adoption* the same move would guarantee our finding.
  `sim/docs/repo-selection.md` already warns about this trap.
- **An unreproducible score.** If we weight terms, the weights, formulas and normalisation
  go in the repository, with the candidate list and its collection date.
- **No commit pinning.** Our questions are temporal (idiom release date versus code
  authoring date), so every mined artifact needs a repo URL, a commit SHA and a date, or it
  cannot be used at all.
- **A trending-heavy pool.** The corpus skews to recent AI applications (AutoGPT, gpt4free,
  LLaMA-Factory, private-gpt, screenshot-to-code). Fine for contamination work; it is not a
  sample of Python practice.

## Corrections this audit forces on our own notes

| claim | where | correction |
|---|---|---|
| "The harness is **evaluation-only**" | `code-refactor-benchmarks/README.md`, `PROVENANCE.md` | true of `run.py` / `evaluation.py`, but the package also ships `analyze_repo.py`, which screens repositories against part of the selection criterion |
| TypyBench status "**nothing acquired yet**" | `code-refactor-benchmarks/README.md` papers table | stale: upstream pinned and the dataset acquired and hashed on 2026-09-17 (see `PROVENANCE.md`) |
