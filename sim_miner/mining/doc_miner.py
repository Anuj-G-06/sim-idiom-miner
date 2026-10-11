"""Golden-source doc miner: ONE runnable example file per PEP.

Mines the authoritative source repos — the PEPs (github.com/python/peps) and
the CPython library docs (github.com/python/cpython, Doc/library) — and emits
exactly one file per idiom:

    sim_miner/fixtures/<idiom_id>/pep_example.py
    sim_miner/fixtures/<idiom_id>/manifest.json     # provenance + runner-up count

Selection, not concatenation: every code block in the sources is a candidate;
a candidate qualifies only if it EXECUTES as-is (exit 0) — either standalone
or prefixed with the preceding blocks of its own document section, verbatim
and in document order. Nothing is injected or edited. Among qualifying
candidates the best one wins: modern side preferred, then the most substantial
example that still reads as one example (<= MAX_EXAMPLE_LINES).

PEPs whose docs never show a runnable whole yield no file and are reported;
those go to the curated suite (sim_miner/examples/) during PEP intake.

    python -m sim_miner.doc_miner --kind static
    python -m sim_miner.doc_miner --idiom union-syntax
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from sim_miner.mining.taxonomy import ALL_IDIOMS, IdiomSpec

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SOURCES = HERE / "sources"          # shallow clones; gitignored

PEPS_REPO = "https://github.com/python/peps"
CPYTHON_REPO = "https://github.com/python/cpython"

RUN_TIMEOUT = 5           # seconds per candidate execution
MAX_CONTEXT_CHARS = 6000  # cap on section-prefixed candidates
MAX_EXAMPLE_LINES = 80    # above this a candidate stops reading as ONE example

# Not minable as code (style compliance / repo marker / no surface syntax).
SKIP = {"pep8-style", "py-typed", "inlined-comprehensions"}

# idiom_id -> side -> regex markers (searched with re.MULTILINE).
# Candidate filters only, never detectors.
MARKERS: dict[str, dict[str, list[str]]] = {
    "type-hints": {"modern": [r"def \w+\(\w+: ", r"\) -> "], "legacy": [r"#\s*type:"]},
    "variable-annotations": {"modern": [r"^\s*\w+\s*:\s*[A-Za-z][\w.\[\]| ]*\s*=",
                                        r"^class \w+.*:\n\s+\w+: "],
                             "legacy": [r"#\s*type:"]},
    "protocol": {"modern": [r"\bProtocol\b"], "legacy": [r"\bABC\b", r"@abstractmethod"]},
    "class-getitem": {"modern": [r"__class_getitem__", r"__mro_entries__"]},
    "typed-dict": {"modern": [r"\bTypedDict\b"], "legacy": [r"[Dd]ict\[str, Any\]"]},
    "final-qualifier": {"modern": [r"\bFinal\b", r"@final\b"]},
    "annotated": {"modern": [r"\bAnnotated\["]},
    "union-syntax": {"modern": [r"\w \| \w", r"\| None"],
                     "legacy": [r"\bUnion\[", r"\bOptional\["]},
    "param-spec": {"modern": [r"\bParamSpec\b"], "legacy": [r"Callable\[\.\.\.,"]},
    "type-alias": {"modern": [r"\bTypeAlias\b"]},
    "variadic-generics": {"modern": [r"\bTypeVarTuple\b", r"\[\*\w+"]},
    "type-guard": {"modern": [r"\bTypeGuard\b"]},
    "required-notrequired": {"modern": [r"\bRequired\[", r"\bNotRequired\["],
                             "legacy": [r"total=False"]},
    "self-type": {"modern": [r"\bSelf\b"], "legacy": [r"TypeVar\([^)]*bound="]},
    "literal-string": {"modern": [r"\bLiteralString\b"]},
    "dataclass-transform": {"modern": [r"dataclass_transform"]},
    "buffer-protocol": {"modern": [r"\bBuffer\b"]},
    "typed-kwargs": {"modern": [r"\*\*kwargs: Unpack\["], "legacy": [r"\*\*kwargs: Any"]},
    "type-param-syntax": {"modern": [r"(?:class|def) \w+\[", r"^type \w+ *="],
                          "legacy": [r"\bTypeVar\(", r"\bGeneric\["]},
    "type-param-defaults": {"modern": [r"\[\w+ = ", r"\[\w+: [\w\[\], ]+ = ", r"default="]},
    "override-decorator": {"modern": [r"@override\b"]},
    "deprecated-decorator": {"modern": [r"@deprecated\b", r"@warnings\.deprecated"],
                             "legacy": [r"DeprecationWarning"]},
    "readonly-items": {"modern": [r"\bReadOnly\["]},
    "type-is": {"modern": [r"\bTypeIs\b"], "legacy": [r"\bTypeGuard\b"]},
    "deferred-annotations": {"modern": [r"\bannotationlib\b"],
                             "legacy": [r"from __future__ import annotations"]},
    # dynamic idioms get their markers when we turn to them
}


# ---------------------------------------------------------------------------
# Source acquisition — shallow clones, pinned SHAs
# ---------------------------------------------------------------------------

def _git(cwd: Path | None, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def ensure_sources() -> dict[str, str]:
    """Clone (once) and return {repo_name: pinned_sha}."""
    SOURCES.mkdir(parents=True, exist_ok=True)
    peps = SOURCES / "peps"
    if not peps.exists():
        _git(None, "clone", "--quiet", "--depth", "1", PEPS_REPO, str(peps))
    cpy = SOURCES / "cpython"
    if not cpy.exists():
        _git(None, "clone", "--quiet", "--depth", "1", "--filter=blob:none",
             "--sparse", CPYTHON_REPO, str(cpy))
        _git(cpy, "sparse-checkout", "set", "Doc/library")
    return {"peps": _git(peps, "rev-parse", "HEAD").strip(),
            "cpython": _git(cpy, "rev-parse", "HEAD").strip()}


def rst_files_for(spec: IdiomSpec) -> list[Path]:
    files: list[Path] = []
    hits = sorted((SOURCES / "peps").rglob(f"pep-{spec.pep:04d}.rst")) or \
           sorted((SOURCES / "peps").rglob(f"pep-{spec.pep:04d}.txt"))
    files.extend(hits)
    lib = SOURCES / "cpython" / "Doc" / "library"
    if spec.bucket == "typing" and (lib / "typing.rst").exists():
        files.append(lib / "typing.rst")
    if spec.idiom_id == "deprecated-decorator" and (lib / "warnings.rst").exists():
        files.append(lib / "warnings.rst")
    if spec.idiom_id == "deferred-annotations" and (lib / "annotationlib.rst").exists():
        files.append(lib / "annotationlib.rst")
    return files


# ---------------------------------------------------------------------------
# RST extraction — literal blocks with their section, in document order
# ---------------------------------------------------------------------------

_DIRECTIVE = re.compile(r"^\s*\.\.\s+(code-block|sourcecode|doctest|testcode)::")
_UNDERLINE = re.compile(r"^[=\-~^\"'`#*+.]{3,}\s*$")
_OPTION_LINE = re.compile(r"^\s*:\w[\w-]*:")


def rst_blocks(text: str) -> list[tuple[str, str]]:
    """Return [(section_title, dedented_block_text)] in document order."""
    lines = text.splitlines()
    out: list[tuple[str, str]] = []
    section = ""
    i = 0
    while i < len(lines):
        ln = lines[i]
        if (ln.strip() and i + 1 < len(lines) and _UNDERLINE.match(lines[i + 1])
                and len(lines[i + 1].rstrip()) >= len(ln.strip())):
            section = ln.strip()
            i += 2
            continue
        starts_block = bool(_DIRECTIVE.match(ln)) or ln.rstrip().endswith("::")
        if not starts_block:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or _OPTION_LINE.match(lines[j])):
            j += 1
        block: list[str] = []
        indent: int | None = None
        while j < len(lines):
            cur = lines[j]
            if not cur.strip():
                block.append("")
                j += 1
                continue
            cind = len(cur) - len(cur.lstrip())
            if indent is None:
                if cind == 0:
                    break
                indent = cind
            if cind < indent:
                break
            block.append(cur)
            j += 1
        if block:
            body = textwrap.dedent("\n".join(block)).strip("\n")
            if body:
                out.append((section, body + "\n"))
        i = j if j > i else i + 1
    return out


def clean(block: str) -> str:
    """Turn doctest transcripts into plain source (drop output lines)."""
    text = block.strip("\n")
    if ">>>" in text:
        keep = []
        for ln in text.splitlines():
            if re.match(r"\s*>>> ?", ln):
                keep.append(re.sub(r"^\s*>>> ?", "", ln))
            elif re.match(r"\s*\.\.\. ?", ln):
                keep.append(re.sub(r"^\s*\.\.\. ?", "", ln))
        text = "\n".join(keep)
    return text.rstrip() + "\n"


def match_side(text: str, spec: IdiomSpec) -> str | None:
    """'modern' / 'legacy' / None. Modern wins when both match."""
    m = MARKERS.get(spec.idiom_id, {})
    for side in ("modern", "legacy"):
        for pat in m.get(side, []):
            if re.search(pat, text, re.MULTILINE):
                return side
    return None


# Gate driver: run the snippet, then FORCE evaluation of every annotation.
# Under PEP 649 (3.14) annotations are lazy, so `def f(x: Unpack[Movie])` with
# neither name imported still exits 0 — an incomplete file passing as complete.
_GATE_DRIVER = """\
import annotationlib, inspect, runpy, sys

ns = runpy.run_path(sys.argv[1])
if ns.get("__annotate__") is not None:
    ns["__annotate__"](annotationlib.Format.VALUE.value)
for obj in list(ns.values()):
    if inspect.isfunction(obj) or inspect.isclass(obj):
        annotationlib.get_annotations(obj, format=annotationlib.Format.VALUE)
        if inspect.isclass(obj):
            for m in list(vars(obj).values()):
                if inspect.isfunction(m):
                    annotationlib.get_annotations(m, format=annotationlib.Format.VALUE)
"""


def runs_clean(text: str, tmp_dir: str) -> bool:
    """The gate: must execute unmodified, with all annotations evaluable, and exit 0."""
    driver = Path(tmp_dir) / "_gate.py"
    if not driver.exists():
        driver.write_text(_GATE_DRIVER, encoding="utf-8")
    path = Path(tmp_dir) / "snippet.py"
    path.write_text(text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, "-W", "ignore", str(driver), str(path)],
            capture_output=True, timeout=RUN_TIMEOUT, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return False
    return proc.returncode == 0


# ---------------------------------------------------------------------------
# Mine: collect qualifying candidates, keep the single best
# ---------------------------------------------------------------------------

def _candidates(spec: IdiomSpec, tmp: str) -> list[dict]:
    found: list[dict] = []
    seen: set[str] = set()
    for rst in rst_files_for(spec):
        repo = "peps" if "peps" in rst.parts else "cpython"
        rel = rst.relative_to(SOURCES / repo).as_posix()
        context: list[str] = []
        cur_section: str | None = None
        for section, raw in rst_blocks(rst.read_text(encoding="utf-8", errors="replace")):
            if section != cur_section:
                cur_section, context = section, []
            text = clean(raw)
            side = match_side(text, spec)
            qualified: str | None = None
            if side and 10 <= len(text) <= 4000:
                if runs_clean(text, tmp):
                    qualified = text
                else:
                    prefix = "\n".join(c.rstrip() for c in context)
                    assembled = (prefix + "\n\n" + text) if prefix else text
                    if prefix and len(assembled) <= MAX_CONTEXT_CHARS and runs_clean(assembled, tmp):
                        qualified = assembled
            context.append(text)
            if qualified is None:
                continue
            digest = hashlib.sha256(qualified.encode()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            found.append({
                "text": qualified, "side": match_side(qualified, spec) or side,
                "lines": qualified.count("\n"), "assembled": qualified != text,
                "has_import": bool(re.search(r"^\s*(import|from)\s+\w", qualified, re.MULTILINE)),
                "source": f"{repo}@:{rel}", "section": section, "sha256": digest,
            })
    return found


def _best(cands: list[dict]) -> dict | None:
    """Modern side preferred; import-bearing preferred (usage examples import
    the construct — implementation sketches and syntax fragments don't); then
    the most substantial candidate that still reads as one example."""
    if not cands:
        return None
    pool = [c for c in cands if c["side"] == "modern"] or cands
    pool = [c for c in pool if c["has_import"]] or pool
    fit = [c for c in pool if c["lines"] <= MAX_EXAMPLE_LINES]
    if fit:
        return max(fit, key=lambda c: c["lines"])
    return min(pool, key=lambda c: c["lines"])


def mine_idiom(spec: IdiomSpec, shas: dict[str, str]) -> dict | None:
    out_dir = FIXTURES / spec.idiom_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.py"):        # one file per PEP, nothing else
        old.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        cands = _candidates(spec, tmp)
    best = _best(cands)
    if best is not None:
        (out_dir / "pep_example.py").write_text(best["text"], encoding="utf-8")
        repo = best["source"].split("@:")[0]
        best = {**best, "file": "pep_example.py",
                "source": f"{repo}@{shas[repo][:12]}:{best['source'].split('@:')[1]}"}
        del best["text"]

    manifest = {
        "idiom_id": spec.idiom_id, "pep": spec.pep, "kind": spec.kind,
        "mined_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": ".".join(map(str, sys.version_info[:3])),
        "sources": shas,
        "candidates_considered": len(cands),
        "example": {**best, "reviewed": False} if best else None,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return best


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Mine ONE complete, runnable example file per PEP from the doc repos.")
    ap.add_argument("--kind", choices=["static", "dynamic"], default=None)
    ap.add_argument("--idiom", default=None, help="mine a single idiom_id")
    args = ap.parse_args(argv)

    specs = [s for s in ALL_IDIOMS if s.idiom_id not in SKIP]
    if args.idiom:
        specs = [s for s in specs if s.idiom_id == args.idiom]
    if args.kind:
        specs = [s for s in specs if s.kind == args.kind]
    if not specs:
        print("nothing to mine (unknown idiom / all skipped)")
        return 1

    shas = ensure_sources()
    print(f"sources: peps@{shas['peps'][:12]} cpython@{shas['cpython'][:12]}\n")

    mined, missing = 0, []
    for spec in specs:
        if spec.idiom_id not in MARKERS:
            print(f"  {spec.idiom_id:<24} SKIPPED (no markers defined yet)")
            continue
        best = mine_idiom(spec, shas)
        if best:
            mined += 1
            print(f"  {spec.idiom_id:<24} {best['lines']:>3} lines  {best['side']:<6} "
                  f"{'(assembled)' if best['assembled'] else '(standalone)':<13} {best['source']}")
        else:
            missing.append(spec.idiom_id)
            print(f"  {spec.idiom_id:<24} --- no runnable example in the docs ---")

    print(f"\n{mined}/{len(specs)} PEPs yield a complete runnable example -> {FIXTURES}")
    if missing:
        print(f"need curated examples (docs show no runnable whole): {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
