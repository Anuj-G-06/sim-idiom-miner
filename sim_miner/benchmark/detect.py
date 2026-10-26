"""The detection engine: source text in, idiom locations out.

Deliberately ignorant. It loads rule files from a directory and applies
them; it knows no PEP number, no idiom name and no syntax-tree node kind.
The benchmark is meant to evolve, so adding an idiom must be dropping a
YAML file -- an engine with idiom knowledge compiled into it stops
evolving the moment its author stops working on it. A test reads this
file's own source and fails if a PEP number appears in it.

Rules are ast-grep rule configs, written and owned by the detection work,
loaded here as data. ast-grep is tree-sitter based: it matches structure
rather than text, so `int | None` is found as a binary operator inside a
type annotation and not as a string containing a pipe.

    detect(source_text, rules) -> [Match]

Pure. No git, no filesystem beyond loading rules once, no layer-1 import.
That is what lets detection be tested against a curated fixture with no
corpus, and what keeps the layer boundary honest.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from ast_grep_py import SgRoot

LANGUAGE = "python"


@dataclass(frozen=True)
class Rule:
    """One loaded rule file."""

    rule_id: str
    idiom_id: str
    pep: int | None
    side: str  # "modern" | "legacy"
    config: dict  # passed to ast-grep unchanged
    source_path: str


@dataclass(frozen=True)
class Match:
    """One occurrence of one idiom, at a line span.

    Lines are 1-INDEXED. ast-grep counts from zero and the shared
    BenchmarkInstance schema requires line_start >= 1; converting at this
    boundary keeps every consumer on the same convention.
    """

    rule_id: str
    idiom_id: str
    pep: int | None
    side: str
    line_start: int
    line_end: int
    col_start: int
    col_end: int
    matched_code: str


def load_rules(directory: Path | str, peps: set[int] | None = None) -> list[Rule]:
    """Every rule under `directory`, optionally narrowed to an allowlist.

    The allowlist is how a RUN is scoped, not how the engine is written:
    the caller decides which idioms it trusts today, and the engine has no
    opinion. `peps=None` means every rule found.
    """
    out: list[Rule] = []
    for path in sorted(Path(directory).glob("*.yml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        rule = doc.get("rule")
        if not rule:
            continue
        meta = doc.get("metadata") or {}
        pep = meta.get("pep")
        if peps is not None and pep not in peps:
            continue
        config = {"rule": rule}
        for optional in ("constraints", "utils"):
            if doc.get(optional):
                config[optional] = doc[optional]
        out.append(
            Rule(
                rule_id=doc.get("id") or path.stem,
                idiom_id=meta.get("idiom_id") or path.stem,
                pep=pep,
                side=meta.get("side") or "modern",
                config=config,
                source_path=str(path),
            )
        )
    return out


def detect(source: str, rules: list[Rule]) -> list[Match]:
    """Every occurrence of every rule in one file, in source order.

    The tree is built ONCE and every rule queried against it, rather than
    re-parsing per rule: at 16k file rows and tens of rules the difference
    is the whole runtime.

    A file that will not parse yields nothing rather than raising. Layer 1
    already records `parses=False` for those, and they cluster in exactly
    the early history a temporal study cares about, so one Python 2 file
    must not take a run down.
    """
    if not source.strip() or not rules:
        return []
    try:
        root = SgRoot(source, LANGUAGE).root()
    except Exception:  # noqa: BLE001
        return []

    out: list[Match] = []
    for rule in rules:
        try:
            hits = root.find_all(rule.config)
        except Exception:  # noqa: BLE001
            continue  # a malformed rule skips itself, not the file
        for hit in hits:
            rng = hit.range()
            out.append(
                Match(
                    rule_id=rule.rule_id,
                    idiom_id=rule.idiom_id,
                    pep=rule.pep,
                    side=rule.side,
                    line_start=rng.start.line + 1,
                    line_end=rng.end.line + 1,
                    col_start=rng.start.column,
                    col_end=rng.end.column,
                    matched_code=hit.text(),
                )
            )
    out.sort(key=lambda m: (m.line_start, m.col_start, m.rule_id))
    return out


def count(source: str, rules: list[Rule]) -> dict[str, int]:
    """How many times each rule fires in one file, without building matches.

    The same parse-once, skip-what-fails contract as detect(). Run 1 scans
    every version of every file with every rule of every run and keeps only a
    count per rule, so the spans and matched text detect() builds would be
    made only to be thrown away. Rules that never fire are absent.
    """
    if not source.strip() or not rules:
        return {}
    try:
        root = SgRoot(source, LANGUAGE).root()
    except Exception:  # noqa: BLE001
        return {}
    out: dict[str, int] = {}
    for rule in rules:
        try:
            n = len(root.find_all(rule.config))
        except Exception:  # noqa: BLE001
            continue
        if n:
            out[rule.rule_id] = n
    return out
