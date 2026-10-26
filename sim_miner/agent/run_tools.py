"""The rule-writing agent's tools for reading and running things.

The agent runs inside the image for one Python version (docker/Dockerfile),
where everything a tool can reach is that version's: /pydocs holds the
release's PEPs and examples, /rules the agent's rules, and
/opt/interpreters.json the interpreters for that version and every earlier
one (never a later one). Rule changes are in rule_tools.py; the notebook is
Strands' vended one.

Locations come from the environment, so the same tools run in tests:

    PYTHON_VERSION   the version being worked on, e.g. "3.12"
    PYDOCS_DIR       default /pydocs
    RULES_DIR        default /rules
    INTERPRETERS     default /opt/interpreters.json: {"3.8": "/path/to/python3.8", ...}

Outputs are returned in full; the agent's conversation manager keeps the
context in bounds.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from strands import tool

TIMEOUT = 60  # seconds per python_tool or ast_grep run


def _pydocs() -> Path:
    return Path(os.environ.get("PYDOCS_DIR", "/pydocs")).resolve()


def _rules() -> Path:
    return Path(os.environ.get("RULES_DIR", "/rules")).resolve()


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.split("."))


def _result(r: subprocess.CompletedProcess) -> str:
    return f"exit code {r.returncode}\n--- stdout\n{r.stdout}--- stderr\n{r.stderr}"


# ---------------------------------------------------------------- file_read
@tool
def file_read(path: str) -> str:
    """Read a file, or list a directory, under /pydocs or /rules.

    /pydocs holds, per idiom, the PEP(s) as of this Python release
    (pep-NNNN.rst) and the examples taken from them (modern_NN.py for the
    idiom's modern form, legacy_NN.py for a form it replaces), plus
    manifest.json describing every example. /rules holds your rules, one
    <rule_id>.yml each.

    Args:
        path: e.g. "/pydocs/walrus/pep-0572.rst", "/pydocs/walrus" or "/rules";
            a relative path is taken to be under /pydocs.

    Returns:
        The file's text, or the directory's entries.
    """
    if path == "/rules" or path.startswith("/rules/"):
        root, rel = _rules(), path.removeprefix("/rules")
    else:
        root, rel = _pydocs(), path.removeprefix("/pydocs")
    target = (root / rel.lstrip("/")).resolve()
    if not target.is_relative_to(root):
        return f"error: {path} is outside /pydocs and /rules"
    if not target.exists():
        return f"error: {path} does not exist"
    if target.is_dir():
        return "\n".join(
            p.name + ("/" if p.is_dir() else "") for p in sorted(target.iterdir())
        )
    return target.read_text()


# ---------------------------------------------------------------- python_tool
@tool
def python_tool(code: str, version: str | None = None) -> str:
    """Run Python code with the interpreter of a given Python version.

    Use it, for example, to check whether code parses or runs at a version,
    such as whether a construct is a syntax error before the version that
    introduced it. Interpreters exist for the version you are working on and
    every earlier one, never a later one.

    Args:
        code: Python source to run, as a script.
        version: e.g. "3.9"; defaults to the version you are working on.

    Returns:
        The exit code, stdout and stderr.
    """
    interpreters = json.loads(
        Path(os.environ.get("INTERPRETERS", "/opt/interpreters.json")).read_text()
    )
    version = version or os.environ["PYTHON_VERSION"]
    python = interpreters.get(version)
    if python is None:
        available = ", ".join(sorted(interpreters, key=_ver))
        return f"error: no interpreter for Python {version}; available: {available}"
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "snippet.py"
        script.write_text(code)
        try:
            # an empty environment: the agent's holds the AWS credentials
            r = subprocess.run(
                [python, "-I", str(script)],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
                stdin=subprocess.DEVNULL,
                env={},
            )
        except subprocess.TimeoutExpired:
            return f"error: timed out after {TIMEOUT}s"
    return f"Python {version}, " + _result(r)


# ---------------------------------------------------------------- ast_grep
@tool
def ast_grep(args: list[str]) -> str:
    """Run the ast-grep command line, in /pydocs.

    The arguments are passed to `ast-grep` as they are (no shell). Useful forms:

        ["run", "--lang", "python", "--pattern", "Optional[$T]", "union-syntax/"]
        ["scan", "--inline-rules", "<rule YAML>", "union-syntax/"]
        ["run", "--lang", "python", "--pattern", "x: Optional[int]", "--debug-query=cst"]

    --debug-query (ast, cst, sexp or pattern) shows how tree-sitter parses a
    pattern: node kinds and field names, which rules match on. --json gives
    structured matches. `ast-grep <command> --help` lists every option.

    Args:
        args: the arguments after `ast-grep`.

    Returns:
        The exit code, stdout and stderr.
    """
    try:
        r = subprocess.run(
            ["ast-grep", *args],
            cwd=_pydocs(),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return f"error: timed out after {TIMEOUT}s"
    return _result(r)
