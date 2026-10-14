"""The idiom taxonomy, read from two JSON files in dataset/python/idioms/.

    static.json    checkable from the source: mostly the typing PEPs
    dynamic.json   language constructs: f-strings, match, walrus, ...

Scope is Python 3 only. Edit the JSON to change the taxonomy; the file an
idiom is in sets its `kind`.
"""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel

from sim_miner import paths

DIR = paths.IDIOMS_DIR


class IdiomSpec(BaseModel):
    idiom_id: str
    pep: int
    title: str
    bucket: str
    kind: Literal["static", "dynamic"]
    introduced_in: str | None      # None = not version-bound (PEP 8)
    modern: str                    # the idiomatic form
    legacy: str | None = None      # the form it replaces; None = no counterpart
    superseded_by: int | None = None   # PEP that later makes this form legacy
    extra_peps: list[int] = []         # further PEPs documenting it, e.g. a tutorial
    notes: str = ""


def _load(kind: str) -> list[IdiomSpec]:
    rows = json.loads((DIR / f"{kind}.json").read_text(encoding="utf-8"))
    return [IdiomSpec(kind=kind, **row) for row in rows]


STATIC_IDIOMS = _load("static")
DYNAMIC_IDIOMS = _load("dynamic")
ALL_IDIOMS = STATIC_IDIOMS + DYNAMIC_IDIOMS
BY_ID = {i.idiom_id: i for i in ALL_IDIOMS}
