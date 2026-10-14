"""Render the idiom table: PEP, version, date introduced, status, previous works.

Deliberately few columns. PEP number, version, release date and status are read
from `idiom-analysis.json` (sourced from peps.python.org) and never retyped.
Richer per-idiom detail — detection surface, legacy form, whether a rate is
computable — lives in `docs/idiom-analysis.md`, not here.

    python scripts/build_idiom_table.py
"""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "idiom-table.md"

# The 27 as supplied, in the order supplied. PEP 8 has no Python version.
SUPPLIED_ORDER = [
    8,
    484,
    526,
    544,
    560,
    561,
    589,
    591,
    593,
    604,
    612,
    613,
    646,
    647,
    655,
    673,
    675,
    681,
    688,
    692,
    695,
    696,
    698,
    702,
    705,
    742,
    749,
]

# Candidates we raised; not part of the set unless adopted.
CANDIDATES = {
    585: "`List[int]` -> `list[int]`: the most-used typing modernisation, and SIM already detects it",
    563: "`from __future__ import annotations` itself — needed to measure early use at all",
    649: "the set has PEP 749 (*Implementing PEP 649*) but not 649",
    3107: "where annotations came from (2008); only needed for a long-run baseline",
    586: "completes the 3.8 cohort alongside 544, 589 and 591",
}

# Names exactly as supplied.
NAME = {
    8: "Documentation / Formatting Guidelines",
    484: "Type Hints",
    526: "Syntax for Variable Annotations",
    544: "Protocols (structural subtyping / static duck typing)",
    560: "Core support for typing module and generic types",
    561: "Distributing and Packaging Type Information",
    589: "TypedDict",
    591: "Final qualifier (typing.final)",
    593: "Annotated / flexible function and variable annotations",
    604: "Union types as X | Y",
    612: "Parameter Specification Variables (ParamSpec)",
    613: "Explicit Type Aliases",
    646: "Variadic Generics",
    647: "User-Defined Type Guards",
    655: "Marking TypedDict items as required or potentially-missing",
    673: "Self Type",
    675: "Arbitrary Literal String Type",
    681: "Data Class Transforms",
    688: "Buffer protocol accessible in Python",
    692: "TypedDict for more precise kwargs typing",
    695: "Type Parameter Syntax",
    696: "Type Defaults for Type Parameters",
    698: "Override Decorator",
    702: "Marking deprecations using the type system",
    705: "TypedDict: Read-only items",
    742: "Narrowing types with TypeIs",
    749: "Implementing PEP 649",
}

# --- OURS: the level a detector has to operate at. A judgement, not a fact from
# the PEP. Four values only:
#   file        everything needed is inside one .py file
#   cross-file  visible in one file, but scoring it needs the class hierarchy
#   package     not a .py construct at all
#   interpreter no user-written source surface exists
LEVEL = {
    8: "file",
    484: "file",
    526: "file",
    544: "cross-file",
    560: "file",
    561: "package",
    589: "file",
    591: "file",
    593: "file",
    604: "file",
    612: "file",
    613: "file",
    646: "file",
    647: "file",
    655: "file",
    673: "file",
    675: "file",
    681: "file",
    688: "file",
    692: "file",
    695: "file",
    696: "file",
    698: "cross-file",
    702: "file",
    705: "file",
    742: "file",
    749: "interpreter",
    585: "file",
    563: "file",
    649: "interpreter",
    586: "file",
    3107: "file",
}

LEVEL_NOTES = """
### What `level` means

Ours, not from the PEPs — a judgement about where a detector has to operate, recorded so the
handoff contract does not silently assume every row is file-scoped.

| value | of the %(n)d | meaning |
|---|---|---|
| `file` | %(file)d | everything needed is inside one `.py` file |
| `cross-file` | %(cross-file)d | the pattern is visible in one file, but scoring it needs the class hierarchy |
| `package` | %(package)d | not a `.py` construct at all |
| `interpreter` | %(interpreter)d | no user-written source surface exists |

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
"""

# The PEP 8 attribution is preserved from the supplied table.
# † = relevant from the study's title and venue; per-PEP scope NOT yet read.
PRIOR = {
    8: "TypyBench *(as supplied)*",
    484: "Di Grazia & Pradel 2022 †; Lin 2023 †; Rak-amnouykit 2020 †; ManyTypes4Py †; Typilus †",
    526: "Di Grazia & Pradel 2022 †; Lin 2023 †",
    3107: "Di Grazia & Pradel 2022 †; Malloy & Power 2018 †",
    563: "Di Grazia & Pradel 2022 †",
}

TOPIC_PRIOR = """
| study | venue | DOI |
|---|---|---|
| Di Grazia & Pradel, *The evolution of type annotations in Python: an empirical study* | ESEC/FSE 2022 | [`10.1145/3540250.3549114`](https://doi.org/10.1145/3540250.3549114) |
| Lin, Hua, Wang & Pan, *Towards a Large-Scale Empirical Study of Python Static Type Annotations* | SANER 2023 | [`10.1109/saner56733.2023.00046`](https://doi.org/10.1109/saner56733.2023.00046) |
| Rak-amnouykit, McCrevan, Milanova & Hirzel, *Python 3 types in the wild* | DLS 2020 | [`10.1145/3426422.3426981`](https://doi.org/10.1145/3426422.3426981) |
| Mir, Latoskinas & Gousios, *ManyTypes4Py* | MSR 2021 | [`10.1109/msr52588.2021.00079`](https://doi.org/10.1109/msr52588.2021.00079) |
| Allamanis, Barr, Ducousso & Gao, *Typilus: neural type hints* | PLDI 2020 | [`10.1145/3385412.3385997`](https://doi.org/10.1145/3385412.3385997) |
| Malloy & Power, *An empirical analysis of the transition from Python 2 to Python 3* | EMSE 2018 | [`10.1007/s10664-018-9637-2`](https://doi.org/10.1007/s10664-018-9637-2) |
"""


def esc(s: str) -> str:
    return (s or "").replace("|", r"\|")


def row(r, pep):
    lvl = LEVEL.get(pep, "?")
    return "| %s | [PEP %s](%s) | %s | %s | %s | %s | %s |" % (
        esc(NAME.get(pep) or r["title"]),
        pep,
        r["url"],
        r["python_version"] or "—",
        r["release_date"] or "—",
        ("**%s**" % r["status"]) if r["status"] != "Final" else r["status"],
        lvl if lvl == "file" else "**%s**" % lvl,
        PRIOR.get(pep, "—"),
    )


HEAD = [
    "| code idiom pattern | PEP | version | date introduced | status | level | previous works |",
    "|---|---|---|---|---|---|---|",
]


def main() -> int:
    ana = json.loads(
        (ROOT.parent / "data" / "external" / "idiom-analysis.json").read_text(
            encoding="utf-8"
        )
    )
    by = {r["pep"]: r for r in ana["idioms"]}
    gone = [p for p in SUPPLIED_ORDER if p not in by]
    if gone:
        sys.exit(
            "not in idiom-analysis.json: %s - rerun scripts/analyze_idioms.py" % gone
        )

    md = [
        "# The idiom table\n",
        "**Generated** by [`scripts/build_idiom_table.py`](../scripts/build_idiom_table.py) from",
        "[`../idiom-analysis.json`](../idiom-analysis.json), read from `peps.python.org`. Do not edit"
        " by hand.\n",
        "**%d idioms**, in the order supplied. *Date introduced* is the release date of the Python"
        " version the PEP landed in.\n" % len(SUPPLIED_ORDER),
    ]
    md += HEAD
    for pep in SUPPLIED_ORDER:
        md.append(row(by[pep], pep))

    md.append(
        "\n> **Corrections applied.** PEPs **604, 612, 613** and **647** are Python **3.10**, "
        "not 3.1 — the same paste truncation in all four. Every other version matched, and our "
        "stored index matched the official PEP pages on all of them.\n"
    )
    md.append(
        "> **PEP 8** has no Python version and no release date: it is a style guide, not a "
        "language feature, so *date introduced* does not apply. Its status is `Active`, not "
        "`Final`.\n"
    )
    md.append(
        "> **PEP 563** would read `Superseded` (by PEP 649) if adopted — the only non-`Final` "
        "entry among the candidates.\n"
    )

    counts = {k: 0 for k in ("file", "cross-file", "package", "interpreter")}
    for p in SUPPLIED_ORDER:
        counts[LEVEL[p]] += 1
    counts["n"] = len(SUPPLIED_ORDER)
    assert sum(v for k, v in counts.items() if k != "n") == counts["n"], counts
    md.append(LEVEL_NOTES % counts)
    md.append("\n## Candidates, not in the set\n")
    md.append(
        "Raised during the PEP review; **not part of the %d** unless you adopt them.\n"
        % len(SUPPLIED_ORDER)
    )
    md += HEAD
    for pep in sorted(CANDIDATES, key=lambda p: by[p]["release_date"] or ""):
        md.append(row(by[pep], pep))
    md.append("")
    for pep in sorted(CANDIDATES, key=lambda p: by[p]["release_date"] or ""):
        md.append("- **PEP %s** — %s" % (pep, CANDIDATES[pep]))

    md.append("\n## Previous works\n")
    md.append(
        "The PEP 8 row is preserved from the supplied table. Everything else is marked **†**:"
    )
    md.append(
        "relevant from the study's title and venue, but **per-PEP scope not yet read** — none of"
    )
    md.append(
        "these serves an abstract through Crossref, so mapping them onto individual rows means"
    )
    md.append("reading them.")
    md.append(TOPIC_PRIOR)
    md.append(
        "Per-idiom detail — detection surface, the prior spelling, whether an adoption rate is"
    )
    md.append(
        "computable at all — is in [`idiom-analysis.md`](idiom-analysis.md), kept out of this"
    )
    md.append("table on purpose.")

    OUT.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print(
        "wrote %s - %d supplied + %d candidates"
        % (OUT, len(SUPPLIED_ORDER), len(CANDIDATES))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
