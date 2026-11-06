"""The paper's baseline tools, Ruff, pyupgrade and vermin, on the curated examples and the corpus.

They are detectors written by people, against which the agent-written rules are compared (RQ1,
RQ2b; the team's slides of 27 October):

- **Ruff** flags legacy forms. RUFF maps its rule codes to idioms. The map is Aditya Oke's, from
  `paper_artifacts/evaluation/baselines.py` on the `final-runs` branch (e58406c).
- **pyupgrade** rewrites legacy forms but names no idiom, so it flags a file, not an idiom.
- **vermin** reports the language features a file uses and the Python each needs, so it sees
  modern forms. VERMIN maps its wording to idioms by hand: an entry names the idiom's own
  construct, never something an example merely contains, such as a `typing` import or a `with`.
  `validate` measures the map on the curated examples before it is used on mined code.

Versions are pinned: Ruff 0.17.2 at target py315, pyupgrade 3.21.2 at --py314-plus (its newest),
and vermin 1.6.0 under Python 3.13, the newest it runs on (3.14 removed `ast.Str`). vermin
therefore cannot read 3.14 or 3.15 syntax, and it predates TypeIs, ReadOnly and
warnings.deprecated, so those idioms have no vermin detector.

    python -m sim_miner.benchmark.baselines validate           # the maps on the curated examples
    python -m sim_miner.benchmark.baselines corpus --workers 8  # every .py file at each corpus pin
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .. import paths
from ..corpus.version import parse as parse_version
from .build import read_repo_content, scratch, unreadable

RUFF_CMD = ["uvx", "ruff@0.17.2", "check", "--isolated", "--preview", "--no-cache", "--target-version", "py315",
            "--output-format", "json", "--exit-zero"]
PYUPGRADE_CMD = ["uvx", "--from", "pyupgrade==3.21.2", "pyupgrade", "--py314-plus", "--exit-zero-even-if-changed"]
VERMIN_CMD = ["uvx", "--python", "3.13", "vermin@1.6.0", "--no-tips", "--no-parse-comments", "--eval-annotations",
              "-vv", "--processes", "1"]

# Ruff rule codes per idiom (Aditya Oke's map; a code matches by prefix, so ANN is every ANN rule).
RUFF = {
    "builtin-generics": ["UP006", "UP035"], "union-syntax": ["UP007", "UP045"],
    "typed-dict": ["UP013"], "fstring": ["UP031", "UP032"], "variadic-generics": ["UP044"],
    "type-param-defaults": ["UP043"], "deferred-annotations": ["UP037"],
    "str-affix-removal": ["FURB188"], "explicit-encoding": ["PLW1514"],
    "type-param-syntax": ["UP040", "UP046", "UP047", "UP049"], "type-alias": ["PYI026"],
    "self-type": ["PYI019"], "positional-only-params": ["PYI063"], "type-hints": ["ANN"],
    "tarfile-filter": ["S202"],
}
RUFF_CODES = sorted({c for cs in RUFF.values() for c in cs})

# vermin's wording, as it prints it, per idiom. A key ending in "(" matches every feature that
# starts with it, for vermin's families such as "builtin generic type annotation (list[..])".
VERMIN = {
    "f-strings": "fstring",
    "named expressions": "walrus",
    "pattern matching": "pattern-matching",
    "positional-only parameters": "positional-only-params",
    "`except*`": "exception-groups",
    "'ExceptionGroup' member": "exception-groups",
    "'BaseExceptionGroup' member": "exception-groups",
    "'BaseException.add_note' member": "exception-notes",
    "type alias statement (`type X = SomeType`)": "type-param-syntax",
    "'typing.TypeAliasType' member": "type-param-syntax",
    "'typing.TypeAlias' member": "type-alias",
    "union types as `X | Y`": "union-syntax",
    "union types as `a = X; a |= Y`": "union-syntax",
    "builtin generic type annotation (": "builtin-generics",
    "variable annotations": "variable-annotations",
    "final variable annotations": "final-qualifier",
    "'typing.Final' member": "final-qualifier",
    "'typing.final' member": "final-qualifier",
    "literal variable annotations": "literal-types",
    "'typing.Literal' member": "literal-types",
    "'typing.LiteralString' member": "literal-string",
    "'typing.Protocol' member": "protocol",
    "'typing.TypedDict' member": "typed-dict",
    "'typing.Required' member": "required-notrequired",
    "'typing.NotRequired' member": "required-notrequired",
    "'typing.Annotated' member": "annotated",
    "'typing.ParamSpec' member": "param-spec",
    "'typing.Concatenate' member": "param-spec",
    "'typing.TypeGuard' member": "type-guard",
    "'typing.Self' member": "self-type",
    "'typing.override' member": "override-decorator",
    "'typing.dataclass_transform' member": "dataclass-transform",
    "'typing.TypeVarTuple' member": "variadic-generics",
    "dict union (dict | dict)": "dict-union",
    "dict union merge (dict var |= dict)": "dict-union",
    "'str.removeprefix' member": "str-affix-removal",
    "'str.removesuffix' member": "str-affix-removal",
    "'bytes.removeprefix' member": "str-affix-removal",
    "'bytes.removesuffix' member": "str-affix-removal",
    "'zoneinfo' module": "zoneinfo",
    "'contextvars' module": "context-vars",
    "'dataclasses' module": "dataclasses",
    "'breakpoint' member": "breakpoint",
    "'collections.abc.Buffer' member": "buffer-protocol",
    "'inspect.BufferFlags' member": "buffer-protocol",
    "async generators (await and yield in same func)": "async-generators",
    "'io.text_encoding' member": "explicit-encoding",
    "annotations": "type-hints",
}
_PREFIXES = [(k, v) for k, v in VERMIN.items() if k.endswith("(")]
_V_FILE = re.compile(r"^(\S.*?)\s{2,}(\S.*\.py)\s*$")
_V_FEATURE = re.compile(r"^\s{2}(.+?) requires? ")
_MIN = re.compile(r"(\d+\.\d+)")


def vermin_idiom(feature: str) -> str | None:
    if feature in VERMIN:
        return VERMIN[feature]
    for prefix, idiom in _PREFIXES:
        if feature.startswith(prefix):
            return idiom
    return None


def _run(argv: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)


def ruff_flags(folder: Path) -> dict[str, dict[str, list[str]]]:
    """{file name: {idiom: [codes]}} for the .py files under `folder`."""
    p = _run(RUFF_CMD + ["--select", ",".join(RUFF_CODES), str(folder)])
    if p.returncode != 0:
        raise RuntimeError("ruff exited %d: %s" % (p.returncode, p.stderr[:300]))
    out: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for d in json.loads(p.stdout or "[]"):
        code = d.get("code") or ""
        for idiom, prefixes in RUFF.items():
            if any(code.startswith(x) for x in prefixes):
                out[Path(d["filename"]).name][idiom].append(code)
    return {f: {i: sorted(set(c)) for i, c in by.items()} for f, by in out.items()}


def pyupgrade_flags(folder: Path, names: list[str]) -> set[str]:
    """The files pyupgrade rewrites. It edits in place, so contents are compared before and after."""
    before = {n: hashlib.sha1((folder / n).read_bytes()).hexdigest() for n in names}
    for i in range(0, len(names), 200):  # a bounded command line, run in the folder with bare names
        _run(PYUPGRADE_CMD + names[i:i + 200], cwd=folder)
    return {n for n in names if hashlib.sha1((folder / n).read_bytes()).hexdigest() != before[n]}


def vermin_flags(folder: Path) -> dict[str, dict]:
    """{file name: {"idioms": {idiom: [features]}, "min": "3.x" or None}} for every file vermin read."""
    p = _run(VERMIN_CMD + [str(folder)])
    out: dict[str, dict] = {}
    current = None
    for line in p.stdout.splitlines():
        m = _V_FILE.match(line)
        if m and not line.startswith(" "):
            current = Path(m.group(2)).name
            mins = [v for v in _MIN.findall(m.group(1)) if not v.startswith("2.")]
            out[current] = {"idioms": defaultdict(list), "min": mins[-1] if mins else None}
            continue
        m = _V_FEATURE.match(line)
        if m and current is not None:
            idiom = vermin_idiom(m.group(1).strip())
            if idiom:
                out[current]["idioms"][idiom].append(m.group(1).strip())
    return {f: {"idioms": {i: sorted(set(x)) for i, x in d["idioms"].items()}, "min": d["min"]}
            for f, d in out.items()}


# ---- the maps on the curated examples ---------------------------------------------------------


def validate() -> dict:
    """File-level detection on every curated example, newest release folder of each source.

    A modern file counts as found when vermin maps one of its features to the file's idiom; a
    legacy file, when Ruff reports one of the idiom's codes. Unchanged files are lookalikes, so
    any hit on them is a false alarm. This is Aditya Oke's file-level scheme.
    """
    result = {}
    for source in ("pydocs", "pyupgrade_tests", "ruff_tests", "typing_tests", "cpython_tests", "synthetic_tests"):
        root = paths.LANGUAGE_DIR / source
        if not root.exists():
            continue
        versions = [p for p in root.iterdir() if p.is_dir() and parse_version(p.name)]
        if not versions:
            continue
        newest = max(versions, key=lambda p: parse_version(p.name))
        with scratch("sim-baselines-") as tmp:
            files = []
            for f in sorted(newest.glob("*/*.py")):
                kind = f.name.split("_")[0]
                if kind in ("modern", "legacy", "unchanged"):
                    name = "%d.py" % len(files)
                    Path(tmp, name).write_bytes(f.read_bytes())
                    files.append((name, f.parent.name, kind))
            if not files:
                continue
            ruff, verm = ruff_flags(Path(tmp)), vermin_flags(Path(tmp))
        per = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # idiom -> measure -> [hits, of]
        for name, idiom, kind in files:
            v = idiom in verm.get(name, {}).get("idioms", {})
            r = idiom in ruff.get(name, {})
            if kind == "modern":
                per[idiom]["vermin_modern_found"][0] += v
                per[idiom]["vermin_modern_found"][1] += 1
            elif kind == "legacy":
                per[idiom]["ruff_legacy_found"][0] += r
                per[idiom]["ruff_legacy_found"][1] += 1
            else:
                per[idiom]["vermin_false_alarm"][0] += v
                per[idiom]["ruff_false_alarm"][0] += r
                per[idiom]["vermin_false_alarm"][1] += 1
                per[idiom]["ruff_false_alarm"][1] += 1
        result["%s/%s" % (source, newest.name)] = {i: dict(m) for i, m in sorted(per.items())}
    return result


# ---- the corpus -------------------------------------------------------------------------------

CHUNK = 500


def _repo(job) -> tuple[str, int, int]:
    """Every .py file at one repository's pin through the three tools; rows go straight to `part`."""
    full_name, sha, part = job
    repo_dir = paths.CACHE / full_name.replace("/", "__")
    ls = _run(["git", "-C", str(repo_dir), "ls-tree", "-r", "-z", "--name-only", sha])
    if ls.returncode != 0:
        raise RuntimeError("%s: git ls-tree failed: %s" % (full_name, ls.stderr[:200]))
    files = [p for p in ls.stdout.split("\0") if p.endswith(".py")]
    flagged = 0
    tmp_part = Path(part).with_suffix(".tmp")
    with open(tmp_part, "w", encoding="utf-8", newline="\n") as fh:
        for i in range(0, len(files), CHUNK):
            chunk = files[i:i + CHUNK]
            blobs = read_repo_content(repo_dir, [(sha, p) for p in chunk])
            with scratch("sim-baselines-") as tmp:
                names = {}
                for j, p in enumerate(chunk):
                    text = blobs.get((sha, p))
                    if text is not None:
                        names["%d.py" % j] = p
                        Path(tmp, "%d.py" % j).write_text(text, encoding="utf-8", newline="")
                if not names:
                    continue
                ruff = ruff_flags(Path(tmp))
                verm = vermin_flags(Path(tmp))
                # A file Windows Defender blocked as malware no tool could read (#64).
                unread = unreadable(Path(tmp), names)
                pyup = pyupgrade_flags(Path(tmp), sorted(set(names) - unread))  # last: it rewrites the files
            for name, path in names.items():
                row = {"full_name": full_name, "commit_sha": sha, "file_path": path,
                       "ruff": ruff.get(name, {}), "pyupgrade": name in pyup,
                       "vermin": verm.get(name, {}).get("idioms", {}), "vermin_min": verm.get(name, {}).get("min"),
                       "vermin_read": name in verm, "read": name not in unread}
                flagged += bool(row["ruff"] or row["pyupgrade"] or row["vermin"])
                fh.write(json.dumps(row) + "\n")
    tmp_part.replace(part)  # whole files only: a part on disk is a finished repository
    return full_name, len(files), flagged


def corpus(workers: int, out: Path) -> int:
    manifest = [json.loads(l) for l in paths.MANIFEST.read_text(encoding="utf-8").splitlines() if l.strip()]
    (out / "r").mkdir(parents=True, exist_ok=True)
    jobs = [(m["full_name"], m["commit_sha"], str(out / "r" / (m["full_name"].replace("/", "__") + ".jsonl")))
            for m in manifest]
    todo = [j for j in jobs if not Path(j[2]).exists()]
    print("%d repositories, %d to scan" % (len(jobs), len(todo)), flush=True)
    failed = []
    with ProcessPoolExecutor(workers) as pool:
        futures = {pool.submit(_repo, j): j[0] for j in todo}
        for n, f in enumerate(as_completed(futures), 1):
            try:
                name, nfiles, nflag = f.result()
                if n % 50 == 0:
                    print("  %4d/%d %-44s %6d files %6d flagged" % (n, len(todo), name[:44], nfiles, nflag), flush=True)
            except Exception as e:  # noqa: BLE001  recorded; the repository is scanned again on a rerun
                failed.append({"full_name": futures[f], "error": str(e)[:300]})
                print("  FAILED %s: %s" % (futures[f], str(e)[:200]), flush=True)
    (out / "errors.jsonl").write_text("".join(json.dumps(e) + "\n" for e in failed), encoding="utf-8")
    print("done: %d scanned, %d failed" % (len(todo) - len(failed), len(failed)), flush=True)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    os.environ["GIT_CEILING_DIRECTORIES"] = str(paths.CACHE.resolve())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    c = sub.add_parser("corpus")
    c.add_argument("--workers", type=int, default=8)
    c.add_argument("--out", default=str(paths.INTERIM / "baselines"))
    a = ap.parse_args(argv)
    if a.cmd == "validate":
        res = validate()
        dest = paths.LANGUAGE_DIR / "baseline_tools" / "validation.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(res, indent=1)[:6000])
        return 0
    return corpus(a.workers, Path(a.out))


if __name__ == "__main__":
    sys.exit(main())
