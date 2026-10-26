"""Doc miner: each idiom's PEP, and the examples in it, per Python version.

    dataset/python/pydocs/<version>/<idiom_id>/pep-NNNN.rst     the PEP (and any extra_peps) as of the release date
    dataset/python/pydocs/<version>/<idiom_id>/modern_NN.py     examples of the idiom's modern form
    dataset/python/pydocs/<version>/<idiom_id>/legacy_NN.py     examples of a form the idiom replaces
    dataset/python/pydocs/<version>/manifest.json               provenance

The PEPs repo is read at its last commit before the release date
(data/external/python_releases.json). An example is a code block from the PEP
that is valid syntax for that version's interpreter, written verbatim on its
own and named by its kind (modern_NN.py or legacy_NN.py). A block whose only fault is a body holding nothing but comments
(`def f():` then `# Body`) gets `...` added and is marked "repaired": true.
Whether the example also runs is recorded as "runs", not required: most PEP
snippets never show their imports. Every block that is not written is listed
under "dropped" in the manifest, with its line in the PEP and the reason.

Each block's kind was judged by reading it, and is recorded in
dataset/python/pydocs/review.json: per example file its kind ("modern" or
"legacy"), and per idiom the blocks judged to be neither, each with the
SHA-256 of its text. Only modern and legacy blocks are written, so the rule
writer is never shown the others. A block nobody has judged yet is not
written either: the manifest lists it under "unreviewed".

    python -m sim_miner.mining.doc_miner              # 3.6 ... 3.15
    python -m sim_miner.mining.doc_miner --python 3.15
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import textwrap
from datetime import datetime, timezone
from pathlib import Path

from sim_miner import paths
from sim_miner.schemas.taxonomy import ALL_IDIOMS

OUT = paths.PYDOCS
PEPS = paths.REPO / "sim_miner" / "sources" / "peps"  # blobless clone; gitignored
VERSIONS = [f"3.{m}" for m in range(6, 16)]
REVIEW = OUT / "review.json"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(PEPS), *args], capture_output=True, text=True, check=True
    ).stdout


def pin(version: str) -> dict:
    """The PEPs commit in force when `version` was released."""
    if not PEPS.exists():
        PEPS.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "-q",
                "--filter=blob:none",
                "--no-checkout",
                "https://github.com/python/peps",
                str(PEPS),
            ],
            check=True,
        )
    release = json.loads(paths.PYTHON_RELEASES.read_text())[version]
    sha = git(
        "rev-list", "-1", f"--before={release['release_date']}T23:59:59", "origin/HEAD"
    ).strip()
    return {
        "version": version,
        "release_date": release["release_date"],
        "release_state": release["state"],
        "peps": sha,
    }


def interpreter(version: str) -> str:
    """This version's interpreter, or the oldest uv provides (3.8) for 3.6 and 3.7."""
    for v in (version, "3.8"):
        out = subprocess.run(
            ["uv", "python", "find", v], capture_output=True, text=True
        )
        if out.returncode == 0:
            return out.stdout.strip()
    raise RuntimeError(
        f"no interpreter for {version}: run `uv python install {version}`"
    )


# ---------------------------------------------------------------- code blocks
_HEADING = re.compile(r"^[=\-~^\"'`#*+.]{3,}\s*$")


def code_blocks(rst: str) -> list[tuple[int, str]]:
    """(line in the PEP, code) for every literal block, doctest prompts removed."""
    lines, out, i = rst.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if line.strip() and i + 1 < len(lines) and _HEADING.match(lines[i + 1]):
            i += 2
            continue
        if not (
            line.rstrip().endswith("::") or re.match(r"\s*\.\. code-block::", line)
        ):
            i += 1
            continue
        j = i + 1
        while j < len(lines) and (
            not lines[j].strip() or re.match(r"\s*:\w[\w-]*:", lines[j])
        ):
            j += 1
        start = j + 1
        indent = len(lines[j]) - len(lines[j].lstrip()) if j < len(lines) else 0
        body = []
        while j < len(lines) and (
            not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) >= indent > 0
        ):
            body.append(lines[j])
            j += 1
        code = textwrap.dedent("\n".join(body)).strip("\n")
        if ">>>" in code:  # doctest: keep the input lines, drop the output
            code = "\n".join(
                re.sub(r"^(>>>|\.\.\.) ?", "", l)
                for l in code.splitlines()
                if re.match(r"(>>>|\.\.\.)", l)
            )
        if code.strip():
            out.append((start, code.rstrip() + "\n"))
        i = max(j, i + 1)
    return out


# Run the code, then force every annotation: under PEP 649 (3.14+) annotations
# are lazy, so a missing import in one would otherwise pass unnoticed.
_RUNNER = """\
import inspect, runpy, sys
ns = runpy.run_path(sys.argv[1])
try:
    import annotationlib
except ImportError:
    sys.exit(0)
get = lambda o: annotationlib.get_annotations(o, format=annotationlib.Format.VALUE)
for obj in list(ns.values()):
    if inspect.isfunction(obj) or inspect.isclass(obj):
        get(obj)
        for m in (vars(obj).values() if inspect.isclass(obj) else ()):
            if inspect.isfunction(m):
                get(m)
"""


def runs(code: str, python: str) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "runner.py").write_text(_RUNNER)
        (Path(tmp) / "example.py").write_text(code)
        try:
            return (
                subprocess.run(
                    [python, "-I", "-W", "ignore", "runner.py", "example.py"],
                    cwd=tmp,
                    capture_output=True,
                    timeout=5,
                ).returncode
                == 0
            )
        except subprocess.TimeoutExpired:
            return False


def syntax_error(code: str, python: str) -> str | None:
    """Why the code is not valid syntax for this interpreter's version, or None.

    Only parsed, never executed. ast.parse, not compile: `return` or `await`
    outside a function is a fine snippet, and only compile rejects it.
    """
    out = subprocess.run(
        [python, "-I", "-c", "import ast, sys; ast.parse(sys.stdin.read())"],
        input=code,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return out.stderr.strip().splitlines()[-1] if out.returncode else None


def fill_empty_bodies(code: str) -> str:
    """Add `...` to every block whose body is only comments, e.g. `def f():` then `# Body`."""
    lines, out = code.splitlines(), []
    for i, line in enumerate(lines):
        out.append(line)
        if not re.sub(r"#.*", "", line).rstrip().endswith(":"):
            continue
        indent = len(line) - len(line.lstrip())
        body = next(
            (l for l in lines[i + 1 :] if l.strip() and not l.strip().startswith("#")),
            None,
        )
        if body is None or len(body) - len(body.lstrip()) <= indent:
            out.append(" " * (indent + 4) + "...")
    return "\n".join(out) + "\n"


def blocks(rst: str, python: str) -> list[tuple[int, str | None, bool, str | None]]:
    """(line, code, repaired, error) for every block: the code to write, or None and why not."""
    found = []
    for line, code in code_blocks(rst):
        error = syntax_error(code, python)
        if error is None:
            found.append((line, code, False, None))
        elif syntax_error(filled := fill_empty_bodies(code), python) is None:
            found.append((line, filled, True, None))
        else:
            found.append((line, None, False, error))
    return found


# ---------------------------------------------------------------- export
def export(version: str) -> dict:
    p, python = pin(version), interpreter(version)
    out = OUT / version
    shutil.rmtree(out, ignore_errors=True)
    review = json.loads(REVIEW.read_text()) if REVIEW.exists() else {}
    reviewed = {  # (idiom, sha256) -> verdict
        **{
            (f.split("/")[1], x["sha256"]): x
            for f, x in review.get("examples", {}).items()
        },
        **{
            (i, x["sha256"]): {**x, "kind": "neither"}
            for i, xs in review.get("rejected", {}).items()
            for x in xs
        },
    }
    pep_files = {
        f.rsplit("/", 1)[-1]: f
        for f in git("ls-tree", "-r", "--name-only", p["peps"]).split()
    }
    idioms = {}
    for spec in ALL_IDIOMS:
        if spec.introduced_in and tuple(
            map(int, spec.introduced_in.split("."))
        ) > tuple(map(int, version.split("."))):
            continue
        names = [
            n
            for n in (
                next(
                    (
                        f"pep-{num:04d}{ext}"
                        for ext in (".rst", ".txt")
                        if f"pep-{num:04d}{ext}" in pep_files
                    ),
                    None,
                )
                for num in [spec.pep, *spec.extra_peps]
            )
            if n
        ]
        if not names:
            idioms[spec.idiom_id] = {
                "pep": spec.pep,
                "docs": [],
                "examples": [],
                "unreviewed": [],
                "dropped": [],
            }
            continue
        folder = out / spec.idiom_id
        folder.mkdir(parents=True)
        verdict = lambda code: reviewed.get(
            (spec.idiom_id, hashlib.sha256(code.encode()).hexdigest()), {}
        )
        files, unreviewed, dropped, written = [], [], [], set()
        for name in names:
            rst = git("show", f"{p['peps']}:{pep_files[name]}")
            (folder / name).write_text(rst)
            for line, code, repaired, error in blocks(rst, python):
                source = f"{name}:{line}"
                if code is None:
                    dropped.append({"source": source, "reason": error})
                    continue
                if code in written:
                    continue  # the same block appears earlier
                kind = verdict(code).get("kind")
                written.add(code)
                if kind is None:
                    sha = hashlib.sha256(code.encode()).hexdigest()
                    unreviewed.append({"source": source, "sha256": sha})
                elif kind == "neither":
                    reason = f"reviewed: {verdict(code).get('note')}"
                    dropped.append({"source": source, "reason": reason})
                else:
                    n = sum(x["kind"] == kind for x in files) + 1
                    example = f"{kind}_{n:02d}.py"
                    (folder / example).write_text(code)
                    files.append(
                        {
                            "file": f"{spec.idiom_id}/{example}",
                            "kind": kind,
                            "source": source,
                            "runs": runs(code, python),
                            "repaired": repaired,
                            "note": verdict(code).get("note"),
                        }
                    )
        idioms[spec.idiom_id] = {
            "pep": spec.pep,
            "docs": [f"{spec.idiom_id}/{n}" for n in names],
            "examples": files,
            "unreviewed": unreviewed,
            "dropped": dropped,
        }
    python_version = subprocess.run(
        [python, "-c", "import sys; print(sys.version.split()[0])"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    manifest = {
        **p,
        "python": python_version,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "idioms": idioms,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Export each idiom's PEP and its examples, per version."
    )
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    for version in ap.parse_args(argv).python:
        m = export(version)
        exs = [x for e in m["idioms"].values() for x in e["examples"]]
        kinds = {k: sum(x["kind"] == k for x in exs) for k in ("modern", "legacy")}
        has = lambda k: {
            i for i, e in m["idioms"].items() for x in e["examples"] if x["kind"] == k
        }
        no_example = sorted(set(m["idioms"]) - has("modern"))
        unread = sum(len(e["unreviewed"]) for e in m["idioms"].values())
        not_run = sum(not x["runs"] for x in exs)
        repaired = sum(x["repaired"] for x in exs)
        dropped = sum(len(e.get("dropped", [])) for e in m["idioms"].values())
        note = (
            ""
            if m["release_state"] == "actual"
            else f"  (release date is '{m['release_state']}')"
        )
        print(
            f"Python {version}: peps@{m['peps'][:12]} ({m['release_date']}), interpreter {m['python']}, "
            f"{kinds['modern']} modern and {kinds['legacy']} legacy examples "
            f"({not_run} valid but not runnable, {repaired} repaired), "
            f"{unread} blocks not yet reviewed, {dropped} dropped, "
            f"{len(has('legacy'))}/{len(m['idioms'])} idioms have a legacy example{note}"
        )
        if no_example:
            print(f"  no modern example: {', '.join(no_example)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
