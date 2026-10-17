"""CPython miner: CPython's own tests of runtime idioms, as per-version validation examples.

    dataset/python/cpython_tests/<version>/<idiom>/modern_NN.py    uses the idiom
    dataset/python/cpython_tests/<version>/manifest.json           provenance

The source is CPython's test suite (Lib/test) in baselines/cpython, read at
each release tag (v3.6.0 ... v3.15.0), so every version folder holds the
tests exactly as that release shipped them, and a test only appears once its
feature exists. These are validation cases only: never shown to the rule writer.

Which tests show which idiom was decided by reading them, and is the MAPPING
below. One example is one test class, or, where the class is about something
broader (ExceptionTests, DictTest), the one method that tests the idiom. The
module's top-level imports are copied above it, verbatim, so names resolve.
An example is kept where the version's parser accepts it.

zoneinfo's tests mostly reach ZoneInfo through `self.klass` (they test the C
and Python implementations at once), so only the classes that name it
directly are mapped, and even those use it sparingly.

    python -m sim_miner.mining.cpython_miner
"""

from __future__ import annotations

import json
import shutil
import subprocess
import textwrap

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS, interpreter
from sim_miner.mining.ruff_miner import parses
from sim_miner.schemas.taxonomy import BY_ID

CPYTHON = paths.REPO / "baselines" / "cpython"  # blobless clone with release tags
OUT = paths.LANGUAGE_DIR / "cpython_tests"

_DATACLASSES = ["Lib/test/test_dataclasses/__init__.py", "Lib/test/test_dataclasses.py"]
_ZONEINFO = ["Lib/test/test_zoneinfo/test_zoneinfo.py"]

# idiom -> [(paths to try, first that exists at the tag wins), unit];
# unit is "Class" or "Class.method"
MAPPING = {
    "breakpoint": [(["Lib/test/test_builtin.py"], "TestBreakpoint")],
    "exception-notes": [(["Lib/test/test_exceptions.py"], "ExceptionTests.test_notes")],
    "tarfile-filter": [
        (["Lib/test/test_tarfile.py"], "TestExtractionFilters"),
        (["Lib/test/test_tarfile.py"], "NoneInfoExtractTests"),
    ],
    "frozendict": [(["Lib/test/test_dict.py"], "FrozenDictTests")],
    "dict-union": [(["Lib/test/test_dict.py"], "DictTest.test_merge_operator")],
    "class-creation-hooks": [(["Lib/test/test_subclassinit.py"], "Test")],
    "numeric-underscores": [
        (["Lib/test/test_int.py"], "IntStrDigitLimitsTests"),
        (["Lib/test/test_int.py"], "PyLongModuleTests"),
    ],
    "async-generators": [
        (["Lib/test/test_asyncgen.py"], "AsyncGenSyntaxTest"),
        (["Lib/test/test_asyncgen.py"], "AsyncGenTest"),
        (["Lib/test/test_asyncgen.py"], "AsyncGenAsyncioTest"),
    ],
    "context-vars": [(["Lib/test/test_context.py"], "ContextTest")],
    "zoneinfo": [
        (_ZONEINFO, unit)
        for unit in (
            "ZoneInfoCacheTest",
            "TzPathTest",
            "TestModule",
            "MiscTests",
            "ExtensionBuiltTest",
        )
    ],
    "dataclasses": [
        (_DATACLASSES, unit)
        for unit in (
            "TestFieldNoAnnotation",
            "TestDocString",
            "TestInit",
            "TestRepr",
            "TestEq",
            "TestOrdering",
            "TestHash",
            "TestFrozen",
            "TestSlots",
            "TestDescriptors",
            "TestMakeDataclass",
            "TestReplace",
            "TestAbstract",
            "TestMatchArgs",
            "TestKeywordArgs",
        )
    ],
}

# Run by the version's own interpreter, so each release's test file is read
# with that release's grammar. Prints the module's top-level imports and the
# requested units' source, or null for a unit the file does not have.
_EXTRACT = """\
import ast, json, sys
src = sys.stdin.read()
tree = ast.parse(src)
seg = lambda n: ast.get_source_segment(src, n)
imports = [seg(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
classes = {n.name: n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
lines = src.splitlines(keepends=True)
units = {}
for unit in sys.argv[1:]:
    cls, _, method = unit.partition(".")
    node = classes.get(cls)
    if node is not None and method:
        node = next((m for m in node.body if isinstance(m, ast.FunctionDef) and m.name == method), None)
    if node is None:
        units[unit] = None
        continue
    start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
    units[unit] = "".join(lines[start - 1 : node.end_lineno])
print(json.dumps({"imports": imports, "units": units}))
"""


def show(tag: str, path: str) -> str | None:
    r = subprocess.run(
        ["git", "-C", str(CPYTHON), "show", f"{tag}:{path}"],
        capture_output=True,
        text=True,
    )
    return r.stdout if r.returncode == 0 else None


def export(version: str) -> dict:
    python, out, tag = interpreter(version), OUT / version, f"v{version}.0"
    v = tuple(map(int, version.split(".")))
    sources: dict[str, tuple[str, dict] | None] = {}  # path -> (path found, extracted)

    def extract(candidates: list[str], units: list[str]):
        for path in candidates:
            if path not in sources:
                text = show(tag, path)
                sources[path] = None
                if text is not None:
                    r = subprocess.run(
                        [python, "-I", "-c", _EXTRACT, *units],
                        input=text,
                        capture_output=True,
                        text=True,
                    )
                    if r.returncode == 0:
                        sources[path] = json.loads(r.stdout)
            if sources[path] is not None:
                return path, sources[path]
        return None, None

    idioms = {}
    for idiom, entries in MAPPING.items():
        spec = BY_ID[idiom]
        if spec.introduced_in and tuple(map(int, spec.introduced_in.split("."))) > v:
            continue
        files = []
        for candidates, unit in entries:
            # ask for every unit mapped to the same file at once
            wanted = [u for _, es in MAPPING.items() for c, u in es if c == candidates]
            path, got = extract(candidates, wanted)
            body = got and got["units"].get(unit)
            if not body:
                continue
            code = "\n".join(got["imports"]) + "\n\n\n" + textwrap.dedent(body)
            if not parses(code, version, python):
                continue
            name = f"modern_{len(files) + 1:02d}.py"
            (out / idiom).mkdir(parents=True, exist_ok=True)
            (out / idiom / name).write_text(code)
            files.append(
                {
                    "file": f"{idiom}/{name}",
                    "kind": "modern",
                    "source": f"{path}::{unit}",
                }
            )
        if files:
            idioms[idiom] = files
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": version,
        "source": "https://github.com/python/cpython",
        "tag": tag,
        "how": "CPython's tests at this release tag: one test class (or one method, where the class "
        "is broader than the idiom) per file, under the module's top-level imports, verbatim. "
        "Each file is a modern use of its idiom; kept where this version's parser accepts it.",
        "idioms": idioms,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    for version in VERSIONS:
        m = export(version)
        counts = {i: len(fs) for i, fs in m["idioms"].items()}
        print(f"Python {version}: {sum(counts.values())} files, {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
