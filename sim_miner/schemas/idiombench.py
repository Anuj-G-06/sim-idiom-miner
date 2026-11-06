"""IdiomBench: idiom examples per Python release, laid out the way the rule writer saw them.

    IdiomBench/Python/train/<version>/<idiom_id>/<form>_NN.py    an example's code
    IdiomBench/Python/train/<version>/manifest.json              the release's examples, as `Manifest`
    IdiomBench/Python/val/<version>/...                          the same, from independent test suites

The layout is the agent's /pydocs at that release: an idiom's folder exists only from the
release that introduced it, and an example sits in every release where it is valid Python.
So the agent's rules, or any other detector, run on a cut as they ran on /pydocs.

train holds only pydocs, the PEP code blocks the agent was given. val holds cases from
test suites the agent never saw. One `Example` is one file at one release.
"""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, model_validator

from sim_miner.schemas.rule import Pep, PythonVersion
from sim_miner.schemas.taxonomy import BY_ID


class Cut(StrEnum):
    TRAIN = "train"  # pydocs: what the rule writer was given
    VAL = "val"  # independent test suites, never shown to the rule writer


class Form(StrEnum):
    MODERN = "modern"  # the form the idiom's PEP introduces
    LEGACY = "legacy"  # an older form the idiom replaces
    UNCHANGED = "unchanged"  # looks like the idiom but is not it


class Source(StrEnum):
    PYDOCS = "pydocs"
    PYUPGRADE_TESTS = "pyupgrade_tests"
    RUFF_TESTS = "ruff_tests"
    TYPING_TESTS = "typing_tests"
    CPYTHON_TESTS = "cpython_tests"
    VERMIN_TESTS = "vermin_tests"


class Example(BaseModel):
    cut: Cut
    version: PythonVersion  # the release this example is for
    idiom_id: str
    pep: Pep
    introduced_in: PythonVersion  # the release that introduced the idiom
    form: Form
    file: str  # <idiom_id>/<form>_NN.py, relative to the release's folder
    code: str
    source: Source
    origin: str  # where in the source, e.g. "pep-0604.rst:52" or a test's id
    origin_revision: str  # the source's commit or tag
    license: str  # the source's licence

    @model_validator(mode="after")
    def _consistent(self) -> "Example":
        spec = BY_ID.get(self.idiom_id)
        if spec is None:
            raise ValueError(f"{self.idiom_id} is not an idiom in the taxonomy")
        if int(self.pep) not in [spec.pep, *spec.extra_peps]:
            raise ValueError(f"{self.idiom_id} is PEP {spec.pep}, not PEP {self.pep}")
        if self.introduced_in != spec.introduced_in:
            raise ValueError(f"{self.idiom_id} was introduced in {spec.introduced_in}, not {self.introduced_in}")
        if _ver(self.version) < _ver(self.introduced_in):
            raise ValueError(f"{self.idiom_id} does not exist yet at {self.version}")
        if not re.fullmatch(rf"{re.escape(self.idiom_id)}/{self.form}_\d{{2}}\.py", self.file):
            raise ValueError(f"{self.file} is not {self.idiom_id}/{self.form}_NN.py")
        if (self.cut == Cut.TRAIN) != (self.source == Source.PYDOCS):
            raise ValueError("train holds pydocs and only pydocs")
        if self.form == Form.UNCHANGED and self.cut == Cut.TRAIN:
            raise ValueError("unchanged examples are only in val")
        if not self.code.strip():
            raise ValueError(f"{self.file} has no code")
        return self


class Manifest(BaseModel):
    """One release folder of a cut: IdiomBench/Python/<cut>/<version>/manifest.json."""

    cut: Cut
    version: PythonVersion
    examples: list[Example]

    @model_validator(mode="after")
    def _one_release(self) -> "Manifest":
        for e in self.examples:
            if (e.cut, e.version) != (self.cut, self.version):
                raise ValueError(f"{e.file} is {e.cut} {e.version}, not {self.cut} {self.version}")
        files = [e.file for e in self.examples]
        if len(files) != len(set(files)):
            raise ValueError("an example file is listed twice")
        return self


def _ver(v: PythonVersion | str) -> tuple[int, ...]:
    return tuple(int(p) for p in PythonVersion(v).value.split("."))
