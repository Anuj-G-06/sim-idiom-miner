"""Golden-source doc miner: ONE runnable example file per PEP, per Python version.

Mines the authoritative source repos — the PEPs (github.com/python/peps) and
the CPython library docs (github.com/python/cpython, Doc/library) — AS THEY
STOOD AT A RELEASE, and emits one file per idiom introduced by that release:

    dataset/python/pydocs/<version>/<idiom_id>/pep_example.py
    dataset/python/pydocs/<version>/<idiom_id>/manifest.json   # provenance

For version v: the CPython docs are read at the release tag, the PEPs repo at
the last commit on or before that tag's date, and every candidate is executed
under the Python v interpreter. Files are read from git history, never from a
checkout, so versions cannot leak into each other.

Selection, not concatenation: every code block in the sources is a candidate;
a candidate qualifies only if it EXECUTES as-is (exit 0) — either standalone
or prefixed with the preceding blocks of its own document section, verbatim
and in document order. Nothing is injected or edited. Among qualifying
candidates the best one wins: modern side preferred, then the most substantial
example that still reads as one example (<= MAX_EXAMPLE_LINES).

PEPs whose docs never show a runnable whole yield no file and are reported;
those go to the curated suite (sim_miner/examples/) during PEP intake.

    python -m sim_miner.mining.doc_miner                       # 3.13, 3.14, 3.15
    python -m sim_miner.mining.doc_miner --python 3.15 --idiom type-is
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

from sim_miner import paths
from sim_miner.mining.taxonomy import ALL_IDIOMS, IdiomSpec

FIXTURES = paths.PYDOCS
SOURCES = paths.REPO / "sim_miner" / "sources"   # blobless clones; gitignored

RELEASES = {"3.13": "v3.13.0", "3.14": "v3.14.0", "3.15": "v3.15.0"}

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
    "numeric-underscores": {"modern": [r"\b\d{1,3}(?:_\d{3})+\b"]},
    "positional-only-params": {"modern": [r"def \w+\([^)]*,\s*/\s*[,)]"]},
    "literal-types": {"modern": [r"\bLiteral\["]},
    "builtin-generics": {"modern": [r"\b(?:list|dict|tuple|set|frozenset|type)\[\w"],
                         "legacy": [r"\b(?:List|Dict|Tuple|Set|FrozenSet|Type)\["]},
    "fstring-grammar": {"modern": [r'f"[^"\n]*\{[^}\n]*"[^"\n]*"[^}\n]*\}',
                                   r"f'[^'\n]*\{[^}\n]*'[^'\n]*'[^}\n]*\}"]},
    "except-without-parens": {"modern": [r"^\s*except\*?\s+[\w.]+\s*,\s*\w"],
                              "legacy": [r"^\s*except\*?\s*\(\s*[\w.]+\s*,"]},
    "typeddict-extra-items": {"modern": [r"closed\s*=\s*True", r"extra_items\s*="]},
    "type-form": {"modern": [r"\bTypeForm\b"]},
    "disjoint-base": {"modern": [r"\bdisjoint_base\b"]},
    "class-creation-hooks": {"modern": [r"__init_subclass__", r"__set_name__"],
                             "legacy": [r"metaclass\s*="]},
    "secrets-module": {"modern": [r"\bsecrets\.\w", r"from secrets import"]},
    "dataclasses": {"modern": [r"@dataclass\b", r"@dataclasses\.dataclass"],
                    "legacy": [r"\bnamedtuple\("]},
    "zoneinfo": {"modern": [r"\bZoneInfo\("], "legacy": [r"\bpytz\b"]},
    "explicit-encoding": {"modern": [r"\bopen\([^)]*encoding\s*="]},
    "tomllib": {"modern": [r"\btomllib\b"], "legacy": [r"^\s*import (?:toml|tomli)\b"]},
    "tarfile-filter": {"modern": [r"\.extract(?:all)?\([^)]*filter\s*="]},
    "sentinel": {"modern": [r"\bsentinel\("]},
    "comprehension-unpacking": {"modern": [r"[\[{(]\s*\*\*?\w+\s+for\b"],
                                "legacy": [r"chain\.from_iterable"]},
    "lazy-imports": {"modern": [r"^\s*lazy\s+(?:import|from)\b"]},
    "frozendict": {"modern": [r"\bfrozendict\("], "legacy": [r"\bMappingProxyType\b"]},
    # dynamic idioms from the first tables get their markers when we turn to them
}

# Doc pages (besides the PEP itself) that document each idiom. Every listed
# path is tried; the ones that exist at the release are read. Built-ins moved
# from Doc/library/ to Doc/builtins/ in 3.15, so both are listed.
_BUILTINS = ["Doc/library/functions.rst", "Doc/builtins/functions.rst"]
_STDTYPES = ["Doc/library/stdtypes.rst", "Doc/builtins/stdtypes.rst"]
DOCS: dict[str, list[str]] = {
    "deprecated-decorator": ["Doc/library/warnings.rst"],
    "deferred-annotations": ["Doc/library/annotationlib.rst"],
    "numeric-underscores": ["Doc/reference/lexical_analysis.rst"],
    "positional-only-params": ["Doc/reference/compound_stmts.rst", "Doc/tutorial/controlflow.rst"],
    "builtin-generics": _STDTYPES,
    "fstring-grammar": ["Doc/reference/lexical_analysis.rst"],
    "except-without-parens": ["Doc/reference/compound_stmts.rst"],
    "class-creation-hooks": ["Doc/reference/datamodel.rst"],
    "secrets-module": ["Doc/library/secrets.rst"],
    "dataclasses": ["Doc/library/dataclasses.rst"],
    "zoneinfo": ["Doc/library/zoneinfo.rst"],
    "explicit-encoding": ["Doc/library/io.rst"],
    "tomllib": ["Doc/library/tomllib.rst"],
    "tarfile-filter": ["Doc/library/tarfile.rst"],
    "sentinel": _BUILTINS,
    "comprehension-unpacking": ["Doc/reference/expressions.rst", "Doc/tutorial/datastructures.rst"],
    "lazy-imports": ["Doc/reference/simple_stmts.rst"],
    "frozendict": _STDTYPES + ["Doc/builtins/functions.rst"],
}


# ---------------------------------------------------------------------------
# Source acquisition — shallow clones, pinned SHAs
# ---------------------------------------------------------------------------

def _git(cwd: Path | None, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def _ok(cwd: Path, *args: str) -> bool:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=600).returncode == 0


def ensure_sources(version: str) -> dict[str, str]:
    """Clone once (history without blobs), pin both repos for `version`."""
    SOURCES.mkdir(parents=True, exist_ok=True)
    cpy, peps = SOURCES / "cpython", SOURCES / "peps"
    if not cpy.exists():
        _git(None, "clone", "--quiet", "--filter=blob:none", "--no-checkout",
             "--depth", "1", CPYTHON_REPO, str(cpy))
    tag = RELEASES[version]
    if not _ok(cpy, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}"):
        _git(cpy, "fetch", "--quiet", "--filter=blob:none", "--depth", "1", "origin", "tag", tag)
    if not peps.exists():
        _git(None, "clone", "--quiet", "--filter=blob:none", "--no-checkout", PEPS_REPO, str(peps))
    cpython_sha = _git(cpy, "rev-parse", f"{tag}^{{commit}}").strip()
    released = _git(cpy, "log", "-1", "--format=%cI", cpython_sha).strip()
    peps_sha = _git(peps, "rev-list", "-1", f"--before={released}", "origin/HEAD").strip()
    return {"version": version, "tag": tag, "released": released,
            "cpython": cpython_sha, "peps": peps_sha}


def rst_files_for(spec: IdiomSpec, pin: dict[str, str]) -> list[tuple[str, str]]:
    """(repo, path) of every source document for `spec`, as of `pin`."""
    files: list[tuple[str, str]] = []
    peps_files = _git(SOURCES / "peps", "ls-tree", "-r", "--name-only", pin["peps"]).split()
    for ext in (".rst", ".txt"):
        hit = [f for f in peps_files if f.endswith(f"pep-{spec.pep:04d}{ext}")]
        if hit:
            files.append(("peps", hit[0]))
            break
    wanted = (["Doc/library/typing.rst"] if spec.bucket == "typing" else []) + DOCS.get(spec.idiom_id, [])
    for path in wanted:
        if _ok(SOURCES / "cpython", "cat-file", "-e", f"{pin['cpython']}:{path}"):
            files.append(("cpython", path))
    return files


def read_at(repo: str, path: str, pin: dict[str, str]) -> str:
    return _git(SOURCES / repo, "show", f"{pin[repo]}:{path}")


def interpreter(version: str) -> str:
    out = subprocess.run(["uv", "python", "find", "--managed-python", version],
                         capture_output=True, text=True)
    if out.returncode != 0:
        out = subprocess.run(["uv", "python", "find", version], capture_output=True,
                             text=True, check=True)
    return out.stdout.strip()


def _version_of(python: str) -> str:
    return subprocess.run([python, "-c", "import sys; print(sys.version.split()[0])"],
                          capture_output=True, text=True, check=True).stdout.strip()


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


def _without_comments(text: str) -> str:
    """Drop comments, so a form mentioned only in a comment is not a match."""
    import io
    import tokenize
    try:
        toks = [t for t in tokenize.generate_tokens(io.StringIO(text).readline)
                if t.type != tokenize.COMMENT]
        return tokenize.untokenize(toks)
    except (tokenize.TokenError, SyntaxError):
        return text


def match_side(text: str, spec: IdiomSpec) -> str | None:
    """'modern' / 'legacy' / None. Modern wins when both match."""
    m = MARKERS.get(spec.idiom_id, {})
    code = _without_comments(text)
    for side in ("modern", "legacy"):
        for pat in m.get(side, []):
            if re.search(pat, code, re.MULTILINE):
                return side
    return None


# Gate driver: run the snippet, then FORCE evaluation of every annotation.
# Under PEP 649 (3.14+) annotations are lazy, so `def f(x: Unpack[Movie])` with
# neither name imported still exits 0 — an incomplete file passing as complete.
# Before 3.14 annotations are evaluated when defined, so running is enough.
_GATE_DRIVER = """\
import inspect, runpy, sys
try:
    import annotationlib
except ImportError:
    annotationlib = None

ns = runpy.run_path(sys.argv[1])
if annotationlib is None:
    sys.exit(0)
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


def runs_clean(text: str, tmp_dir: str, python: str) -> bool:
    """The gate: must execute unmodified, with all annotations evaluable, and exit 0."""
    driver = Path(tmp_dir) / "_gate.py"
    if not driver.exists():
        driver.write_text(_GATE_DRIVER, encoding="utf-8")
    path = Path(tmp_dir) / "snippet.py"
    path.write_text(text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [python, "-I", "-W", "ignore", str(driver), str(path)],
            cwd=tmp_dir, capture_output=True, timeout=RUN_TIMEOUT, stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return False
    return proc.returncode == 0


# ---------------------------------------------------------------------------
# Mine: collect qualifying candidates, keep the single best
# ---------------------------------------------------------------------------

def _candidates(spec: IdiomSpec, tmp: str, pin: dict[str, str], python: str) -> list[dict]:
    found: list[dict] = []
    seen: set[str] = set()
    for repo, rel in rst_files_for(spec, pin):
        context: list[str] = []
        cur_section: str | None = None
        for section, raw in rst_blocks(read_at(repo, rel, pin)):
            if section != cur_section:
                cur_section, context = section, []
            text = clean(raw)
            side = match_side(text, spec)
            qualified: str | None = None
            if side and 10 <= len(text) <= 4000:
                if runs_clean(text, tmp, python):
                    qualified = text
                else:
                    prefix = "\n".join(c.rstrip() for c in context)
                    assembled = (prefix + "\n\n" + text) if prefix else text
                    if prefix and len(assembled) <= MAX_CONTEXT_CHARS and runs_clean(assembled, tmp, python):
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
                "source": f"{repo}@{pin[repo][:12]}:{rel}", "section": section, "sha256": digest,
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


def mine_idiom(spec: IdiomSpec, pin: dict[str, str], python: str) -> dict | None:
    out_dir = FIXTURES / pin["version"] / spec.idiom_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.py"):        # one file per PEP, nothing else
        old.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        cands = _candidates(spec, tmp, pin, python)
    best = _best(cands)
    if best is not None:
        (out_dir / "pep_example.py").write_text(best["text"], encoding="utf-8")
        best = {**best, "file": "pep_example.py"}
        del best["text"]

    manifest = {
        "idiom_id": spec.idiom_id, "pep": spec.pep, "kind": spec.kind,
        "mined_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": _version_of(python),
        "sources": pin,
        "candidates_considered": len(cands),
        "example": {**best, "reviewed": False} if best else None,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return best


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.split("."))


def mine_version(version: str, kind: str | None, idioms: list[str] | None) -> int:
    specs = [s for s in ALL_IDIOMS if s.idiom_id not in SKIP and s.idiom_id in MARKERS
             and s.introduced_in and _ver(s.introduced_in) <= _ver(version)]
    if kind:
        specs = [s for s in specs if s.kind == kind]
    if idioms:
        specs = [s for s in specs if s.idiom_id in idioms]
    if not specs:
        print(f"{version}: nothing to mine")
        return 0

    pin = ensure_sources(version)
    python = interpreter(version)
    print(f"\nPython {version}: cpython {pin['tag']}@{pin['cpython'][:12]} "
          f"(released {pin['released'][:10]}), peps@{pin['peps'][:12]}, "
          f"interpreter {_version_of(python)}")

    mined, missing = 0, []
    for spec in specs:
        best = mine_idiom(spec, pin, python)
        if best:
            mined += 1
            print(f"  {spec.idiom_id:<24} {best['lines']:>3} lines  {best['side']:<6} "
                  f"{'(assembled)' if best['assembled'] else '(standalone)':<13} {best['source']}")
        else:
            missing.append(spec.idiom_id)
            print(f"  {spec.idiom_id:<24} --- no runnable example in the docs ---")
    print(f"  {mined}/{len(specs)} idioms yield a complete runnable example "
          f"-> {FIXTURES / version}")
    if missing:
        print(f"  no runnable whole in the docs: {', '.join(missing)}")
    return mined


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Mine ONE complete, runnable example file per PEP, per Python version.")
    ap.add_argument("--python", nargs="+", default=list(RELEASES), choices=list(RELEASES))
    ap.add_argument("--kind", choices=["static", "dynamic"], default=None)
    ap.add_argument("--idiom", nargs="+", default=None, help="mine only these idiom_ids")
    args = ap.parse_args(argv)
    for version in args.python:
        mine_version(version, args.kind, args.idiom)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
