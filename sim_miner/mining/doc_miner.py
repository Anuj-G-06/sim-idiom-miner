"""Doc miner: each idiom's PEP, and the runnable examples in it, per Python version.

    dataset/python/pydocs/<version>/<idiom_id>/pep-NNNN.rst     the PEP as of the release date
    dataset/python/pydocs/<version>/<idiom_id>/example_NN.py    its runnable examples that use the idiom
    dataset/python/pydocs/<version>/manifest.json               provenance

The PEPs repo is read at its last commit before the release date
(data/external/python_releases.json). An example is a code block from the PEP
that runs, unmodified, under that version's interpreter: on its own, or after
the earlier blocks of its section.

Whether an example actually uses its idiom was judged by reading it, and is
recorded in dataset/python/pydocs/review.json (keyed by the example's SHA-256).
Examples judged not to use their idiom are not written, so the rule writer is
never shown them. An example nobody has read yet is written with null.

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
PEPS = paths.REPO / "sim_miner" / "sources" / "peps"     # blobless clone; gitignored
VERSIONS = [f"3.{m}" for m in range(6, 16)]
REVIEW = OUT / "review.json"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(PEPS), *args], capture_output=True,
                          text=True, check=True).stdout


def pin(version: str) -> dict:
    """The PEPs commit in force when `version` was released."""
    if not PEPS.exists():
        PEPS.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout",
                        "https://github.com/python/peps", str(PEPS)], check=True)
    release = json.loads(paths.PYTHON_RELEASES.read_text())[version]
    sha = git("rev-list", "-1", f"--before={release['release_date']}T23:59:59", "origin/HEAD").strip()
    return {"version": version, "release_date": release["release_date"],
            "release_state": release["state"], "peps": sha}


def interpreter(version: str) -> str:
    """This version's interpreter, or the oldest uv provides (3.8) for 3.6 and 3.7."""
    for v in (version, "3.8"):
        out = subprocess.run(["uv", "python", "find", v], capture_output=True, text=True)
        if out.returncode == 0:
            return out.stdout.strip()
    raise RuntimeError(f"no interpreter for {version}: run `uv python install {version}`")


# ---------------------------------------------------------------- code blocks
_HEADING = re.compile(r"^[=\-~^\"'`#*+.]{3,}\s*$")


def code_blocks(rst: str) -> list[tuple[str, str]]:
    """(section title, code) for every literal block, doctest prompts removed."""
    lines, out, section, i = rst.splitlines(), [], "", 0
    while i < len(lines):
        line = lines[i]
        if line.strip() and i + 1 < len(lines) and _HEADING.match(lines[i + 1]):
            section, i = line.strip(), i + 2
            continue
        if not (line.rstrip().endswith("::") or re.match(r"\s*\.\. code-block::", line)):
            i += 1
            continue
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or re.match(r"\s*:\w[\w-]*:", lines[j])):
            j += 1
        indent = len(lines[j]) - len(lines[j].lstrip()) if j < len(lines) else 0
        body = []
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip()) >= indent > 0):
            body.append(lines[j])
            j += 1
        code = textwrap.dedent("\n".join(body)).strip("\n")
        if ">>>" in code:          # doctest: keep the input lines, drop the output
            code = "\n".join(re.sub(r"^(>>>|\.\.\.) ?", "", l)
                             for l in code.splitlines() if re.match(r"(>>>|\.\.\.)", l))
        if code.strip():
            out.append((section, code.rstrip() + "\n"))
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
            return subprocess.run([python, "-I", "-W", "ignore", "runner.py", "example.py"],
                                  cwd=tmp, capture_output=True, timeout=5).returncode == 0
        except subprocess.TimeoutExpired:
            return False


def examples(rst: str, python: str) -> list[str]:
    found, earlier = [], {}
    for section, code in code_blocks(rst):
        before = earlier.setdefault(section, [])
        for candidate in (code, "\n".join(before + [code])):
            if candidate not in found and runs(candidate, python):
                found.append(candidate)
                break
        before.append(code)
    return found


# ---------------------------------------------------------------- export
def export(version: str) -> dict:
    p, python = pin(version), interpreter(version)
    out = OUT / version
    shutil.rmtree(out, ignore_errors=True)
    review = json.loads(REVIEW.read_text())["idioms"] if REVIEW.exists() else {}
    pep_files = {f.rsplit("/", 1)[-1]: f for f in git("ls-tree", "-r", "--name-only", p["peps"]).split()}
    idioms = {}
    for spec in ALL_IDIOMS:
        if spec.introduced_in and tuple(map(int, spec.introduced_in.split("."))) > tuple(map(int, version.split("."))):
            continue
        name = next((f"pep-{spec.pep:04d}{ext}" for ext in (".rst", ".txt")
                     if f"pep-{spec.pep:04d}{ext}" in pep_files), None)
        if name is None:
            idioms[spec.idiom_id] = {"pep": spec.pep, "doc": None, "examples": []}
            continue
        rst = git("show", f"{p['peps']}:{pep_files[name]}")
        folder = out / spec.idiom_id
        folder.mkdir(parents=True)
        (folder / name).write_text(rst)
        files = []
        for code in examples(rst, python):
            verdict = review.get(spec.idiom_id, {}).get(hashlib.sha256(code.encode()).hexdigest(), {})
            if verdict.get("uses_idiom") is False:
                continue
            name_ = f"example_{len(files) + 1:02d}.py"
            (folder / name_).write_text(code)
            files.append({"file": f"{spec.idiom_id}/{name_}",
                          "uses_idiom": verdict.get("uses_idiom"), "note": verdict.get("note")})
        idioms[spec.idiom_id] = {"pep": spec.pep, "doc": f"{spec.idiom_id}/{name}", "examples": files}
    python_version = subprocess.run([python, "-c", "import sys; print(sys.version.split()[0])"],
                                    capture_output=True, text=True).stdout.strip()
    manifest = {**p, "python": python_version,
                "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "idioms": idioms}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Export each idiom's PEP and its runnable examples, per version.")
    ap.add_argument("--python", nargs="+", default=VERSIONS, choices=VERSIONS)
    for version in ap.parse_args(argv).python:
        m = export(version)
        no_example = sorted(i for i, e in m["idioms"].items() if not e["examples"])
        exs = [x for e in m["idioms"].values() for x in e["examples"]]
        total, unread = len(exs), sum(x["uses_idiom"] is None for x in exs)
        note = "" if m["release_state"] == "actual" else f"  (release date is '{m['release_state']}')"
        print(f"Python {version}: peps@{m['peps'][:12]} ({m['release_date']}), interpreter {m['python']}, "
              f"{total} examples ({unread} not yet reviewed), "
              f"{len(m['idioms']) - len(no_example)}/{len(m['idioms'])} idioms have one{note}")
        if no_example:
            print(f"  no example that uses the idiom: {', '.join(no_example)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
