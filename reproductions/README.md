# reproductions

Everything we reproduce from other people's papers. Sits next to `mining-criterion/`,
where our own method is built.

Two kinds of thing live here, and they answer different questions:

| kind | question | shape |
|---|---|---|
| **running reproduction** | do their numbers come out again on our machine? | code + pinned data + results |
| **mining audit** | how did they decide what to mine, and can we re-run that? | `AUDIT.md` + `evidence/` |

`AUDIT.md` separates three things that are easy to conflate:

| section | means |
|---|---|
| **Stated** | in the paper, quoted verbatim with a link and a fetch date |
| **Shipped** | in the released code or data, cited as `file:line` |
| **Missing** | needed to re-run it, and absent from both |

## What is here

| folder | paper(s) | venue | what it is |
|---|---|---|---|
| [code-refactor-benchmarks](code-refactor-benchmarks/) | RIdiom (Zhang et al.), Hybrid-LLM (Zhang et al.), TypyBench (Dong et al.) | ESEC/FSE 2022, FSE 2024, ICML 2025 | **refactorbench**: running reproductions of three papers through one shared metric core, plus per-paper notebooks. Its own git repository. |
| [typybench-icml2025](typybench-icml2025/AUDIT.md) | Dong et al., *TypyBench* | ICML 2025 | **mining audit**: how its 50 repositories were selected, what the released code actually implements, and what is missing |

Moved here from `idiomatic-code-refactor/` on 2026-09-26 so that reproductions sit in one
place; `idiomatic-code-refactor/` now holds only capstone material (report, literature,
deliverables). On 2026-11-04 the folder moved again, into sim-idiom-miner (#55), so the project
folder holds only its two repositories. The RIdiom and TypyBench datasets moved with it to sim's
ignored `data/external/` (`ridiom/`, `typybench/`), and refactorbench's data paths now point
there. refactorbench stays its own repository, ignored by sim.

## refactorbench quick start

```bash
cd reproductions/code-refactor-benchmarks
uv sync
uv run python -m refactorbench.hybrid.prompt_llm_evaluator --idiom list_comprehension
```

Its data lives outside the repo and is pinned by hash in
[`code-refactor-benchmarks/PROVENANCE.md`](code-refactor-benchmarks/PROVENANCE.md). Do not run
`git clean -xdf` there: roughly 1.5 GB of irreplaceable, gitignored downloads sit inside it.

## Related, elsewhere

| what | where |
|---|---|
| our repo-selection method for SIM (adapts TypyBench's composite) | `sim/docs/repo-selection.md` |
| our PEP time analysis, including idiom adoption in 20 PyPI projects | `pep-timeline/` |
| the mining criterion being designed from these audits | `mining-criterion/` |
