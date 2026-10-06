# The idiom table

**Generated** by [`scripts/build_idiom_table.py`](../scripts/build_idiom_table.py) from
[`../idiom-analysis.json`](../idiom-analysis.json), read from `peps.python.org`. Do not edit by hand.

**27 idioms**, in the order supplied. *Date introduced* is the release date of the Python version the PEP landed in.

| code idiom pattern | PEP | version | date introduced | status | level | previous works |
|---|---|---|---|---|---|---|
| Documentation / Formatting Guidelines | [PEP 8](https://peps.python.org/pep-0008/) | — | — | **Active** | file | TypyBench *(as supplied)* |
| Type Hints | [PEP 484](https://peps.python.org/pep-0484/) | 3.5 | 2015-09-13 | Final | file | Di Grazia & Pradel 2022 †; Lin 2023 †; Rak-amnouykit 2020 †; ManyTypes4Py †; Typilus † |
| Syntax for Variable Annotations | [PEP 526](https://peps.python.org/pep-0526/) | 3.6 | 2016-12-23 | Final | file | Di Grazia & Pradel 2022 †; Lin 2023 † |
| Protocols (structural subtyping / static duck typing) | [PEP 544](https://peps.python.org/pep-0544/) | 3.8 | 2019-10-14 | Final | **cross-file** | — |
| Core support for typing module and generic types | [PEP 560](https://peps.python.org/pep-0560/) | 3.7 | 2018-06-27 | Final | file | — |
| Distributing and Packaging Type Information | [PEP 561](https://peps.python.org/pep-0561/) | 3.7 | 2018-06-27 | Final | **package** | — |
| TypedDict | [PEP 589](https://peps.python.org/pep-0589/) | 3.8 | 2019-10-14 | Final | file | — |
| Final qualifier (typing.final) | [PEP 591](https://peps.python.org/pep-0591/) | 3.8 | 2019-10-14 | Final | file | — |
| Annotated / flexible function and variable annotations | [PEP 593](https://peps.python.org/pep-0593/) | 3.9 | 2020-10-05 | Final | file | — |
| Union types as X \| Y | [PEP 604](https://peps.python.org/pep-0604/) | 3.10 | 2021-10-04 | Final | file | — |
| Parameter Specification Variables (ParamSpec) | [PEP 612](https://peps.python.org/pep-0612/) | 3.10 | 2021-10-04 | Final | file | — |
| Explicit Type Aliases | [PEP 613](https://peps.python.org/pep-0613/) | 3.10 | 2021-10-04 | Final | file | — |
| Variadic Generics | [PEP 646](https://peps.python.org/pep-0646/) | 3.11 | 2022-10-24 | Final | file | — |
| User-Defined Type Guards | [PEP 647](https://peps.python.org/pep-0647/) | 3.10 | 2021-10-04 | Final | file | — |
| Marking TypedDict items as required or potentially-missing | [PEP 655](https://peps.python.org/pep-0655/) | 3.11 | 2022-10-24 | Final | file | — |
| Self Type | [PEP 673](https://peps.python.org/pep-0673/) | 3.11 | 2022-10-24 | Final | file | — |
| Arbitrary Literal String Type | [PEP 675](https://peps.python.org/pep-0675/) | 3.11 | 2022-10-24 | Final | file | — |
| Data Class Transforms | [PEP 681](https://peps.python.org/pep-0681/) | 3.11 | 2022-10-24 | Final | file | — |
| Buffer protocol accessible in Python | [PEP 688](https://peps.python.org/pep-0688/) | 3.12 | 2023-10-02 | Final | file | — |
| TypedDict for more precise kwargs typing | [PEP 692](https://peps.python.org/pep-0692/) | 3.12 | 2023-10-02 | Final | file | — |
| Type Parameter Syntax | [PEP 695](https://peps.python.org/pep-0695/) | 3.12 | 2023-10-02 | Final | file | — |
| Type Defaults for Type Parameters | [PEP 696](https://peps.python.org/pep-0696/) | 3.13 | 2024-10-07 | Final | file | — |
| Override Decorator | [PEP 698](https://peps.python.org/pep-0698/) | 3.12 | 2023-10-02 | Final | **cross-file** | — |
| Marking deprecations using the type system | [PEP 702](https://peps.python.org/pep-0702/) | 3.13 | 2024-10-07 | Final | file | — |
| TypedDict: Read-only items | [PEP 705](https://peps.python.org/pep-0705/) | 3.13 | 2024-10-07 | Final | file | — |
| Narrowing types with TypeIs | [PEP 742](https://peps.python.org/pep-0742/) | 3.13 | 2024-10-07 | Final | file | — |
| Implementing PEP 649 | [PEP 749](https://peps.python.org/pep-0749/) | 3.14 | 2025-10-07 | Final | **interpreter** | — |

> **Corrections applied.** PEPs **604, 612, 613** and **647** are Python **3.10**, not 3.1 — the same paste truncation in all four. Every other version matched, and our stored index matched the official PEP pages on all of them.

> **PEP 8** has no Python version and no release date: it is a style guide, not a language feature, so *date introduced* does not apply. Its status is `Active`, not `Final`.

> **PEP 563** would read `Superseded` (by PEP 649) if adopted — the only non-`Final` entry among the candidates.


### What `level` means

Ours, not from the PEPs — a judgement about where a detector has to operate, recorded so the
handoff contract does not silently assume every row is file-scoped.

| value | of the 27 | meaning |
|---|---|---|
| `file` | 23 | everything needed is inside one `.py` file |
| `cross-file` | 2 | the pattern is visible in one file, but scoring it needs the class hierarchy |
| `package` | 1 | not a `.py` construct at all |
| `interpreter` | 1 | no user-written source surface exists |

The three non-`file` kinds each break a different assumption:

- **PEP 561** (`package`) is a `py.typed` marker file plus packaging metadata. It has no line
  span, so it cannot key on `(repo, idiom, file, commit)` the way
  [`04-mining-interface.md`](04-mining-interface.md) assumes — it needs a package-scoped row.
- **PEP 544 and PEP 698** (`cross-file`) are detectable in one file — a `Protocol` base, an
  `@override` decorator — but the *denominator* is not. "Classes that could have used a
  Protocol" and "methods that override something" both need resolution across files.
- **PEP 749** (`interpreter`) changes how annotations are evaluated. Nothing in the source says
  whether it is in effect, so there is no idiom to count. Candidate PEP 649 is the same.

**PEP 560** is marked `file` because `__class_getitem__` and `__mro_entries__` *are*
user-writable, but it is mostly interpreter infrastructure — expect a very low yield.

**PEP 8** is marked `file`, but it is many rules at varying scope: SIM ships 15 of them, and a
few (`all-accuracy`, `module-importability`) are module-level rather than file-level.

**`level` is not static vs dynamic.** That is a property of the *detector*, not the idiom.
PEP 484 is file-level, yet SIM's only current detector for it (`annotation-resolvability`) is
**dynamic** — it calls `get_type_hints()`, so the module must import, with dependencies
installed. A purely static annotation-counting detector is possible and is what mining at scale
needs. Same for PEP 544's `runtime-checkable-protocol`. Detector detail lives in
[`idiom-analysis.md`](idiom-analysis.md).


## Candidates, not in the set

Raised during the PEP review; **not part of the 27** unless you adopt them.

| code idiom pattern | PEP | version | date introduced | status | level | previous works |
|---|---|---|---|---|---|---|
| Function Annotations | [PEP 3107](https://peps.python.org/pep-3107/) | 3.0 | 2008-12-03 | Final | file | Di Grazia & Pradel 2022 †; Malloy & Power 2018 † |
| Postponed Evaluation of Annotations | [PEP 563](https://peps.python.org/pep-0563/) | 3.7 | 2018-06-27 | **Superseded** | file | Di Grazia & Pradel 2022 † |
| Literal Types | [PEP 586](https://peps.python.org/pep-0586/) | 3.8 | 2019-10-14 | Final | file | — |
| Type Hinting Generics In Standard Collections | [PEP 585](https://peps.python.org/pep-0585/) | 3.9 | 2020-10-05 | Final | file | — |
| Deferred Evaluation Of Annotations Using Descriptors | [PEP 649](https://peps.python.org/pep-0649/) | 3.14 | 2025-10-07 | Final | **interpreter** | — |

- **PEP 3107** — where annotations came from (2008); only needed for a long-run baseline
- **PEP 563** — `from __future__ import annotations` itself — needed to measure early use at all
- **PEP 586** — completes the 3.8 cohort alongside 544, 589 and 591
- **PEP 585** — `List[int]` -> `list[int]`: the most-used typing modernisation, and SIM already detects it
- **PEP 649** — the set has PEP 749 (*Implementing PEP 649*) but not 649

## Previous works

The PEP 8 row is preserved from the supplied table. Everything else is marked **†**:
relevant from the study's title and venue, but **per-PEP scope not yet read** — none of
these serves an abstract through Crossref, so mapping them onto individual rows means
reading them.

| study | venue | DOI |
|---|---|---|
| Di Grazia & Pradel, *The evolution of type annotations in Python: an empirical study* | ESEC/FSE 2022 | [`10.1145/3540250.3549114`](https://doi.org/10.1145/3540250.3549114) |
| Lin, Hua, Wang & Pan, *Towards a Large-Scale Empirical Study of Python Static Type Annotations* | SANER 2023 | [`10.1109/saner56733.2023.00046`](https://doi.org/10.1109/saner56733.2023.00046) |
| Rak-amnouykit, McCrevan, Milanova & Hirzel, *Python 3 types in the wild* | DLS 2020 | [`10.1145/3426422.3426981`](https://doi.org/10.1145/3426422.3426981) |
| Mir, Latoskinas & Gousios, *ManyTypes4Py* | MSR 2021 | [`10.1109/msr52588.2021.00079`](https://doi.org/10.1109/msr52588.2021.00079) |
| Allamanis, Barr, Ducousso & Gao, *Typilus: neural type hints* | PLDI 2020 | [`10.1145/3385412.3385997`](https://doi.org/10.1145/3385412.3385997) |
| Malloy & Power, *An empirical analysis of the transition from Python 2 to Python 3* | EMSE 2018 | [`10.1007/s10664-018-9637-2`](https://doi.org/10.1007/s10664-018-9637-2) |

Per-idiom detail — detection surface, the prior spelling, whether an adoption rate is
computable at all — is in [`idiom-analysis.md`](idiom-analysis.md), kept out of this
table on purpose.
