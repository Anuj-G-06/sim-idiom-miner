"""CPython docs miner: Python's own documentation at each release, for the rule writer.

    dataset/python/pydocs/<version>/docs/whatsnew/3.6.rst ... <version>.rst
    dataset/python/pydocs/<version>/docs/library/typing.rst, reference/..., ...
    dataset/python/pydocs/<version>/manifest.json    gains "docs": tag and files

The source is CPython's Doc/ tree (the source of docs.python.org) in
baselines/cpython, read at the release tag v<version>.0, so nothing written
after the release is included. The files are a fixed list: What's New for
this release and every earlier one, and the parts of the language and library
reference our idioms live in. They are copied verbatim; `.. versionadded::`
and `.. deprecated::` markers in them say when a form became modern or legacy.

Run after doc_miner, which rebuilds each version folder from scratch.

    python -m sim_miner.mining.cpython_docs_miner
"""

from __future__ import annotations

import json
import shutil
import subprocess

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS

CPYTHON = paths.REPO / "baselines" / "cpython"
OUT = paths.PYDOCS

# paths under Doc/; where a file moved, every place it has lived (3.15 moved
# stdtypes, functions and exceptions from library/ to builtins/)
FILES = [
    ["library/typing.rst"],
    ["library/stdtypes.rst", "builtins/stdtypes.rst"],
    ["library/functions.rst", "builtins/functions.rst"],
    ["library/exceptions.rst", "builtins/exceptions.rst"],
    ["library/dataclasses.rst"],
    ["library/zoneinfo.rst"],
    ["library/tarfile.rst"],
    ["library/contextvars.rst"],
    ["library/enum.rst"],
    ["library/string.rst"],
    ["library/string.templatelib.rst"],
    ["library/annotationlib.rst"],
    ["library/__future__.rst"],
    ["library/collections.abc.rst"],
    ["library/warnings.rst"],
    ["reference/compound_stmts.rst"],
    ["reference/simple_stmts.rst"],
    ["reference/expressions.rst"],
    ["reference/lexical_analysis.rst"],
    ["reference/datamodel.rst"],
]


def show(tag: str, path: str) -> str | None:
    r = subprocess.run(
        ["git", "-C", str(CPYTHON), "show", f"{tag}:Doc/{path}"],
        capture_output=True,
        text=True,
    )
    return r.stdout if r.returncode == 0 else None


def export(version: str) -> list[str]:
    tag, out = f"v{version}.0", OUT / version / "docs"
    shutil.rmtree(out, ignore_errors=True)
    earlier = VERSIONS[: VERSIONS.index(version) + 1]
    wanted = [[f"whatsnew/{v}.rst"] for v in earlier] + FILES
    written = []
    for places in wanted:
        for path in places:
            text = show(tag, path)
            if text is not None:
                (out / path).parent.mkdir(parents=True, exist_ok=True)
                (out / path).write_text(text)
                written.append(path)
                break
    manifest_path = OUT / version / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["docs"] = {
        "source": "https://github.com/python/cpython (Doc/)",
        "tag": tag,
        "files": [f"docs/{p}" for p in written],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return written


def main() -> int:
    for version in VERSIONS:
        written = export(version)
        print(f"Python {version}: {len(written)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
