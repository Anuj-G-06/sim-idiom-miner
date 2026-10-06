"""Reading a declared Python floor out of CI configuration.

Six of twenty measured repositories declare `requires-python` nowhere and
carry no trove classifiers, so they have no floor at all and fall out of
any eligibility denominator. CI config is the remaining declaration: a
matrix saying "we test on 3.9 through 3.12" is a support-policy statement,
the same kind of claim as a classifier.

WHY THIS IS ALLOWED AND SOURCE INFERENCE IS NOT. Tools like `vermin` derive
a minimum version from the code itself, by spotting syntax that requires
one. That reads the NUMERATOR -- "this file uses `match`, so it needs 3.10"
-- and the study then asks "could this file have used `match`?" Circular,
and it would guarantee its own result. A CI matrix is a declaration about
intent, not an observation of the code, so it stays on the denominator side
of standing rule 3.

It is weaker evidence than `requires-python`, and the timeline records that
as `inferred_from_ci` so a consumer can discount it.

The shapes below were measured across the corpus before this was written,
71 occurrences in 25 repositories:

    python-version: "3.12"                        41   scalar
    python-version: ${{ matrix.python-version }}  16   a reference
    python-version: ["3.7", "3.9", "3.10"]        14   inline list
    travis  python: / - 2.7                        2   block list
    tox     envlist = py38,py39                    1   env names

The reference form needs no special handling: the literals it points at sit
in a `matrix:` block that is itself a `python-version:` key.
"""
from __future__ import annotations

import re

Version = tuple[int, int]

# Paths worth reading, in the precedence order criterion-v1.yaml declares.
CI_PATHS = (
    ".github/workflows",          # a directory: every *.yml / *.yaml inside
    "tox.ini",
    ".travis.yml",
    "noxfile.py",
    ".python-version",
)

# A bare major.minor, not followed by another dot -- so "3.14.0-alpha.1" and
# "3.13-dev" are rejected rather than read as 3.14 and 3.13. Pre-releases
# declare what a project is TRYING, not what it supports.
_VER = re.compile(r"^(\d+)\.(\d+)$")

# Horizontal whitespace only, never \s: \s matches a newline, so a greedy
# run after the colon swallows the line break and captures the first item
# of a block list as if it were the scalar value.
_H = r"[ \t]*"
_PY_KEY = re.compile(r"^%spython[-_]version%s:%s(.*)$" % (_H, _H, _H), re.I | re.M)
# Travis writes the versions two ways: a top-level `python:` block list, and
# a `matrix: include:` whose entries are list items keyed `python`. Anchoring
# at column zero caught only the first, and tensornets -- which uses only the
# second -- read as having no floor at all.
_TRAVIS_KEY = re.compile(r"^%s(?:-%s)?python%s:%s(.*)$" % (_H, _H, _H, _H),
                         re.I | re.M)
_TOX_KEY = re.compile(r"^\s*envlist\s*=\s*(.*)$", re.I | re.M)
_TOX_ENV = re.compile(r"\bpy(\d)(\d+)\b", re.I)
_BLOCK_ITEM = re.compile(r"^\s*-\s*(.+?)\s*$")


def _clean(tok: str) -> str:
    return tok.strip().strip("'\"").strip()


def _version(tok: str) -> Version | None:
    tok = _clean(tok)
    if not tok or "pypy" in tok.lower():
        return None               # a different interpreter; not our call to map
    m = _VER.match(tok)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _from_inline_list(value: str) -> list[Version]:
    inner = value.strip()
    if not (inner.startswith("[") and inner.endswith("]")):
        return []
    out = []
    for tok in inner[1:-1].split(","):
        v = _version(tok)
        if v:
            out.append(v)
    return out


def _from_block(text: str, start: int) -> list[Version]:
    """Items of a YAML block list beginning on the line after `start`."""
    out = []
    for line in text[start:].splitlines()[1:]:
        if not line.strip():
            continue
        m = _BLOCK_ITEM.match(line)
        if not m:
            break                 # the block ended
        v = _version(m.group(1))
        if v:
            out.append(v)
    return out


def ci_python_versions(text: str, *, travis: bool = False,
                       tox: bool = False) -> list[Version]:
    """Every concrete CPython version this config names, sorted and unique."""
    found: set[Version] = set()

    if tox:
        for m in _TOX_KEY.finditer(text):
            tail = text[m.start():]
            # envlist can be inline or an indented block; both are covered by
            # scanning forward to the next section header.
            chunk = tail.split("\n[", 1)[0]
            for em in _TOX_ENV.finditer(chunk):
                found.add((int(em.group(1)), int(em.group(2))))
        return sorted(found)

    keys = _TRAVIS_KEY if travis else _PY_KEY
    for m in keys.finditer(text):
        value = m.group(1).strip()
        if "${{" in value:
            continue              # a reference; its literals are found elsewhere
        if value.startswith("["):
            found.update(_from_inline_list(value))
        elif value in ("", "|", ">"):
            found.update(_from_block(text, m.start()))
        else:
            v = _version(value.split("#", 1)[0])
            if v:
                found.add(v)
    return sorted(found)
