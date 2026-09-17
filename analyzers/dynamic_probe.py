"""Dynamic (runtime) idiom analysis.

Imports the target package and introspects live objects. This catches what a
parser structurally cannot:

  - `__all__` naming an attribute that does not exist (breaks `import *`)
  - annotations that never resolve under `typing.get_type_hints()`
  - `__eq__` defined without `__hash__`, silently making instances unhashable
  - half-implemented context-manager / async-CM protocols
  - warnings raised at import time, which leak into every consumer

Runs as a SUBPROCESS. Importing ~155 modules executes arbitrary module-level
code; that must not contaminate the analysis interpreter or let one bad import
abort the run. The child prints a single JSON document on stdout.

Caveat carried into the Limitations sheet: this only sees code reachable by
import. Modules behind optional extras (weaviate, mcp, optuna) never load, and
results reflect the *running* interpreter, not the project's 3.10 floor.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

# Executed in a child interpreter. Kept as a string so it stays self-contained.
_CHILD = r'''
import importlib, inspect, json, pkgutil, sys, typing, warnings

PKG = sys.argv[1]
findings = []      # per-object rows
counts = {}        # probe -> count
errors = []

def bump(k, n=1):
    counts[k] = counts.get(k, 0) + n

def add(probe, target, result, detail=""):
    findings.append({"probe": probe, "target": target, "result": result, "detail": detail[:300]})

warnings.simplefilter("always")
with warnings.catch_warnings(record=True) as caught:
    try:
        root = importlib.import_module(PKG)
    except Exception as exc:
        print(json.dumps({"fatal": f"{type(exc).__name__}: {exc}"}))
        raise SystemExit(0)
    for w in caught:
        if issubclass(w.category, (DeprecationWarning, FutureWarning, PendingDeprecationWarning)):
            add("import-warnings", PKG, "legacy", f"{w.category.__name__}: {w.message}")
            bump("import_warnings")

modules = [root]
bump("modules_ok")
for info in pkgutil.walk_packages(root.__path__, root.__name__ + "."):
    try:
        modules.append(importlib.import_module(info.name))
        bump("modules_ok")
    except Exception as exc:
        bump("modules_failed")
        add("module-importability", info.name, "legacy", f"{type(exc).__name__}: {exc}")
        errors.append({"module": info.name, "error": f"{type(exc).__name__}: {exc}"})

# ---- __all__ accuracy -------------------------------------------------
for mod in modules:
    for name in getattr(mod, "__all__", None) or []:
        bump("all_names")
        if not hasattr(mod, name):
            add("all-accuracy", f"{mod.__name__}.{name}", "legacy", "listed in __all__ but not defined")
            bump("all_broken")

# ---- object-level probes ----------------------------------------------
seen = set()
for mod in modules:
    modname = getattr(mod, "__name__", "?")
    try:
        members = list(vars(mod).items())
    except Exception:
        continue
    for name, obj in members:
        try:
            oid = id(obj)
        except Exception:
            continue
        if oid in seen:
            continue
        seen.add(oid)

        if inspect.isclass(obj):
            # only judge classes the package actually owns
            if not getattr(obj, "__module__", "").startswith(PKG):
                continue
            qual = f"{obj.__module__}.{obj.__qualname__}"
            d = obj.__dict__

            # annotation resolvability (PEP 484)
            try:
                typing.get_type_hints(obj)
                bump("hints_ok")
            except Exception as exc:
                bump("hints_unresolvable")
                add("annotation-resolvability", qual, "legacy", f"{type(exc).__name__}: {exc}")

            # __eq__ / __hash__ contract
            if "__eq__" in d:
                bump("eq_defined")
                if d.get("__hash__", "missing") is None:
                    bump("eq_unhashable")
                    add("eq-hash-contract", qual, "legacy", "__eq__ defined, __hash__ set to None")
                else:
                    bump("eq_hashable")
                    add("eq-hash-contract", qual, "idiomatic", "__eq__ with a usable __hash__")

            # context-manager protocol completeness
            has_enter, has_exit = "__enter__" in d, "__exit__" in d
            if has_enter or has_exit:
                if has_enter and has_exit:
                    bump("cm_complete"); add("context-manager-protocol", qual, "idiomatic")
                else:
                    bump("cm_partial")
                    add("context-manager-protocol", qual, "legacy",
                        "only " + ("__enter__" if has_enter else "__exit__"))
            ha, hx = "__aenter__" in d, "__aexit__" in d
            if ha or hx:
                if ha and hx:
                    bump("acm_complete"); add("async-context-manager", qual, "idiomatic")
                else:
                    bump("acm_partial")
                    add("async-context-manager", qual, "legacy",
                        "only " + ("__aenter__" if ha else "__aexit__"))

            if "__slots__" in d:
                bump("slots"); add("slots-adoption", qual, "idiomatic")
            if getattr(obj, "_is_runtime_protocol", False):
                bump("runtime_protocols"); add("runtime-checkable-protocol", qual, "idiomatic")

            nprops = sum(1 for v in d.values() if isinstance(v, property))
            if nprops:
                bump("properties", nprops); add("descriptor-properties", qual, "idiomatic", f"{nprops} property")

            # Methods are only reachable through the class dict; walking module
            # globals alone missed most async callables in the package.
            for _mn, _mv in d.items():
                if inspect.isfunction(_mv) and inspect.iscoroutinefunction(_mv):
                    bump("coroutines")
                    add("coroutine-functions", f"{qual}.{_mn}", "idiomatic")

        elif inspect.isfunction(obj):
            if not getattr(obj, "__module__", "").startswith(PKG):
                continue
            if inspect.iscoroutinefunction(obj):
                bump("coroutines")
                add("coroutine-functions", f"{obj.__module__}.{obj.__qualname__}", "idiomatic")
            try:
                typing.get_type_hints(obj); bump("fn_hints_ok")
            except Exception as exc:
                bump("fn_hints_unresolvable")
                # was counted but never emitted, so the idiom published as "not present"
                add("annotation-resolvability", f"{obj.__module__}.{obj.__qualname__}",
                    "legacy", f"{type(exc).__name__}: {exc}")

print(json.dumps({
    "counts": counts, "findings": findings, "errors": errors,
    "python": sys.version.split()[0],
}))
'''


def run(package: str, repo_root: Path, timeout: int = 900) -> dict:
    """Import `package` in a child interpreter and return its probe results."""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _CHILD, package],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"fatal": f"timed out after {timeout}s", "counts": {}, "findings": [], "errors": []}

    stdout = (proc.stdout or "").strip()
    # The child may emit noise before the JSON; the document is the last line.
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
                data.setdefault("counts", {})
                data.setdefault("findings", [])
                data.setdefault("errors", [])
                return data
            except json.JSONDecodeError:
                continue
    return {
        "fatal": f"no JSON on stdout (exit {proc.returncode})",
        "stderr": (proc.stderr or "")[-2000:],
        "counts": {}, "findings": [], "errors": [],
    }
