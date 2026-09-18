"""The idiom taxonomy — single source of truth for the auto-miner.

One `IdiomSpec` per idiom from the two research tables (static = checkable by
linting / rule-based analysis, mostly the typing ecosystem; runtime = language
constructs). Scope: Python 3 only — idioms introduced in 2.x (list
comprehensions, generator expressions, the with statement) are excluded. Every downstream stage is parameterized by this registry:

    golden-source miner   uses `doc_hint` to find canonical examples
    detectors             implement `detector` (+ `linter_rules`), tested
                          against the golden fixtures
    paired miner          only runs for `paired=True`; the down-transformer
                          only for `migratable=True`
    schema                `idiom_id`, `pep`, `bucket`, `idiom_kind`,
                          `introduced_in` are foreign keys into this file

Field semantics that matter:

    paired      an adoption RATE is measurable: both a modern and a legacy
                form exist and are detectable. Gates the paired cut.
    migratable  a mechanical legacy -> modern rewrite exists, so the idiom is
                eligible for migration-commit mining and down-transforms.
                migratable implies paired.
    superseded_by  the PEP that made THIS idiom's modern form legacy in turn
                (e.g. TypeAlias -> PEP 695). The supersession chain is itself
                a finding: an idiom can be both modern and outdated.

Run `python -m benchmark.taxonomy` to validate and print the summary table.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, model_validator

Kind = Literal["static", "runtime"]
Detector = Literal["ast", "linter", "runtime_probe", "repo_meta", "none"]


class IdiomSpec(BaseModel):
    idiom_id: str
    pep: int
    title: str
    bucket: str
    kind: Kind
    introduced_in: str | None       # None = not version-bound (PEP 8)
    modern: str                     # the idiomatic form, in one line
    legacy: str | None = None       # the form it replaces; None = no counterpart
    paired: bool = False
    migratable: bool = False
    detector: Detector = "ast"
    linter_rules: tuple[str, ...] = ()   # candidate ruff codes for the LEGACY side
    superseded_by: int | None = None     # PEP that outdates this idiom's modern form
    notes: str = ""

    @model_validator(mode="after")
    def _consistent(self) -> "IdiomSpec":
        if self.paired and not self.legacy:
            raise ValueError(f"{self.idiom_id}: paired requires a legacy form")
        if self.migratable and not self.paired:
            raise ValueError(f"{self.idiom_id}: migratable implies paired")
        return self


def _s(**kw) -> IdiomSpec:
    return IdiomSpec(kind="static", **kw)


def _r(**kw) -> IdiomSpec:
    return IdiomSpec(kind="runtime", **kw)


# ---------------------------------------------------------------------------
# STATIC idioms — checkable by linting / rule-based analysis
# ---------------------------------------------------------------------------

STATIC_IDIOMS: list[IdiomSpec] = [
    _s(idiom_id="pep8-style", pep=8, title="Style Guide for Python Code",
       bucket="style", introduced_in=None,
       modern="PEP 8-conformant naming/layout", legacy="non-conformant style",
       paired=False, detector="linter", linter_rules=("E", "W", "N"),
       notes="Compliance score, not a modern/legacy pair; reported separately "
             "from adoption. Prior work: TypyBench."),

    _s(idiom_id="type-hints", pep=484, title="Type Hints",
       bucket="typing", introduced_in="3.5",
       modern="annotated function signatures",
       legacy="untyped signatures or '# type:' comments",
       paired=True, migratable=False, detector="ast", linter_rules=("ANN",),
       notes="Adoption measured per function-with-annotatable-signature. ANN "
             "rules flag the legacy side (missing annotations); modern side "
             "counted by AST. Migration needs inferring types, not syntax."),

    _s(idiom_id="variable-annotations", pep=526, title="Syntax for Variable Annotations",
       bucket="typing", introduced_in="3.6",
       modern="x: int = 0", legacy="x = 0  # type: int",
       paired=True, migratable=True, detector="ast",
       notes="Legacy type comments are invisible to a plain parse; detect via "
             "ast.parse(source, type_comments=True)."),

    _s(idiom_id="protocol", pep=544, title="Protocols: Structural subtyping",
       bucket="typing", introduced_in="3.8",
       modern="class X(Protocol)", legacy="abc.ABC interface classes",
       paired=True, migratable=False, detector="ast",
       notes="ABC->Protocol migration is real but a judgement call; pair is "
             "measurable, rewrite is not mechanical."),

    _s(idiom_id="class-getitem", pep=560, title="Core support for typing module and generic types",
       bucket="typing", introduced_in="3.7",
       modern="__class_getitem__ / __mro_entries__",
       paired=False, detector="ast",
       notes="Language plumbing; user-facing occurrences are rare. Usage count only."),

    _s(idiom_id="py-typed", pep=561, title="Distributing and Packaging Type Information",
       bucket="packaging", introduced_in="3.7",
       modern="py.typed marker / stub package shipped",
       paired=False, detector="repo_meta",
       notes="REPO-level, not file-level: detector is a file-presence check. "
             "Excluded from instance mining; reported per repo."),

    _s(idiom_id="typed-dict", pep=589, title="TypedDict",
       bucket="typing", introduced_in="3.8",
       modern="class M(TypedDict)", legacy="dict[str, Any] for heterogeneous dicts",
       paired=True, migratable=False, detector="ast",
       notes="Legacy side detectable but noisy: not every dict[str, Any] wants "
             "a TypedDict. Low-confidence pairing."),

    _s(idiom_id="final-qualifier", pep=591, title="Adding a final qualifier to typing",
       bucket="typing", introduced_in="3.8",
       modern="typing.Final / @final", paired=False, detector="ast"),

    _s(idiom_id="annotated", pep=593, title="Flexible function and variable annotations",
       bucket="typing", introduced_in="3.9",
       modern="Annotated[X, meta]", paired=False, detector="ast"),

    _s(idiom_id="union-syntax", pep=604, title="Allow writing union types as X | Y",
       bucket="typing", introduced_in="3.10",
       modern="X | Y, X | None", legacy="Union[X, Y], Optional[X]",
       paired=True, migratable=True, detector="linter",
       linter_rules=("UP007", "UP045")),

    _s(idiom_id="param-spec", pep=612, title="Parameter Specification Variables",
       bucket="typing", introduced_in="3.10",
       modern="ParamSpec-typed decorators", legacy="Callable[..., T] losing the signature",
       paired=True, migratable=False, detector="ast",
       notes="Legacy side (`Callable[..., X]`) detectable; rewrite not mechanical."),

    _s(idiom_id="type-alias", pep=613, title="Explicit Type Aliases",
       bucket="typing", introduced_in="3.10",
       modern="X: TypeAlias = ...", legacy="bare-assignment alias",
       paired=True, migratable=True, detector="ast", superseded_by=695,
       notes="Its modern form is itself legacy under PEP 695 — supersession chain."),

    _s(idiom_id="variadic-generics", pep=646, title="Variadic Generics",
       bucket="typing", introduced_in="3.11",
       modern="TypeVarTuple / Unpack", paired=False, detector="ast"),

    _s(idiom_id="type-guard", pep=647, title="User-Defined Type Guards",
       bucket="typing", introduced_in="3.10",
       modern="-> TypeGuard[X]", paired=False, detector="ast", superseded_by=742,
       notes="Legacy (bool-returning narrowing fns) not reliably detectable."),

    _s(idiom_id="required-notrequired", pep=655,
       title="Marking individual TypedDict items as required or not-required",
       bucket="typing", introduced_in="3.11",
       modern="Required[X] / NotRequired[X]", legacy="TypedDict(..., total=False)",
       paired=True, migratable=True, detector="ast"),

    _s(idiom_id="self-type", pep=673, title="Self Type",
       bucket="typing", introduced_in="3.11",
       modern="-> Self", legacy='TypeVar("T", bound=Cls) self-typing',
       paired=True, migratable=True, detector="ast", linter_rules=("PYI019",),
       notes="PYI019 flags the legacy TypeVar trick; stub-oriented, verify on .py."),

    _s(idiom_id="literal-string", pep=675, title="Arbitrary Literal String Type",
       bucket="typing", introduced_in="3.11",
       modern="LiteralString", paired=False, detector="ast"),

    _s(idiom_id="dataclass-transform", pep=681, title="Data Class Transforms",
       bucket="typing", introduced_in="3.11",
       modern="@dataclass_transform()", paired=False, detector="ast",
       notes="Library-author idiom; expect low frequency."),

    _s(idiom_id="buffer-protocol", pep=688, title="Making the buffer protocol accessible in Python",
       bucket="typing", introduced_in="3.12",
       modern="collections.abc.Buffer", paired=False, detector="ast",
       notes="Pairing against ad-hoc bytes|bytearray|memoryview unions is too fuzzy."),

    _s(idiom_id="typed-kwargs", pep=692, title="Using TypedDict for more precise **kwargs typing",
       bucket="typing", introduced_in="3.12",
       modern="**kwargs: Unpack[M]", legacy="**kwargs: Any / untyped kwargs",
       paired=True, migratable=False, detector="ast",
       notes="Migration requires inventing the TypedDict — not mechanical."),

    _s(idiom_id="type-param-syntax", pep=695, title="Type Parameter Syntax",
       bucket="typing", introduced_in="3.12",
       modern="class C[T] / def f[T]() / type X = ...",
       legacy="TypeVar + Generic[T] / TypeAlias",
       paired=True, migratable=True, detector="linter",
       linter_rules=("UP040", "UP046", "UP047")),

    _s(idiom_id="type-param-defaults", pep=696, title="Type Defaults for Type Parameters",
       bucket="typing", introduced_in="3.13",
       modern="class C[T = int]", paired=False, detector="ast"),

    _s(idiom_id="override-decorator", pep=698, title="Override Decorator for Static Typing",
       bucket="typing", introduced_in="3.12",
       modern="@override on overriding methods",
       legacy="overriding method without @override",
       paired=True, migratable=True, detector="ast",
       notes="Legacy side needs class-hierarchy analysis — a type-checker "
             "capability (pyright reportImplicitOverride / mypy "
             "explicit-override), not a linter's. Statically: same-file bases "
             "only, medium confidence."),

    _s(idiom_id="deprecated-decorator", pep=702, title="Marking deprecations using the type system",
       bucket="typing", introduced_in="3.13",
       modern="@warnings.deprecated(...)",
       legacy="warnings.warn(DeprecationWarning) in the body",
       paired=True, migratable=True, detector="ast"),

    _s(idiom_id="readonly-items", pep=705, title="TypedDict: Read-only items",
       bucket="typing", introduced_in="3.13",
       modern="ReadOnly[X]", paired=False, detector="ast"),

    _s(idiom_id="type-is", pep=742, title="Narrowing types with TypeIs",
       bucket="typing", introduced_in="3.13",
       modern="-> TypeIs[X]", legacy="-> TypeGuard[X] where two-way narrowing is intended",
       paired=True, migratable=True, detector="ast",
       notes="Rewrite is mechanical syntactically; semantic caveat (TypeIs "
             "narrows both branches) noted in the down-transformer."),

    _s(idiom_id="deferred-annotations", pep=749, title="Implementing PEP 649 (deferred annotations)",
       bucket="typing", introduced_in="3.14",
       modern="bare annotations under deferred evaluation",
       legacy='from __future__ import annotations / "quoted" annotations',
       paired=False, detector="ast", linter_rules=("UP037",),
       notes="Modern form is the ABSENCE of workarounds — only the legacy side "
             "is minable (UP037 covers quoted annotations; the __future__ "
             "import is trivial AST). Adoption blank, legacy count reported."),
]

# ---------------------------------------------------------------------------
# RUNTIME idioms — language constructs
# ---------------------------------------------------------------------------

RUNTIME_IDIOMS: list[IdiomSpec] = [
    _r(idiom_id="dict-comprehension", pep=274, title="Dict Comprehensions",
       bucket="comprehensions", introduced_in="3.0",
       modern="{k: v for ...}", legacy="loop-assign into dict / dict([(k, v) ...])",
       paired=True, migratable=True, detector="linter",
       linter_rules=("C402", "C404", "PERF403"),
       notes="Prior work: RIdiom."),

    _r(idiom_id="fstring", pep=498, title="Literal String Interpolation",
       bucket="strings", introduced_in="3.6",
       modern='f"{x}"', legacy='"%s" % x / "{}".format(x)',
       paired=True, migratable=True, detector="linter",
       linter_rules=("UP031", "UP032"),
       notes="Prior work: RIdiom."),

    _r(idiom_id="walrus", pep=572, title="Assignment Expressions",
       bucket="control-flow", introduced_in="3.8",
       modern="if (n := f()) is not None:", legacy="assign, then test on the next line",
       paired=True, migratable=False, detector="ast",
       notes="Legacy side heuristic; whether the rewrite improves the code is "
             "a judgement call, so no down-transform."),

    _r(idiom_id="pattern-matching", pep=634, title="Structural Pattern Matching",
       bucket="control-flow", introduced_in="3.10",
       modern="match/case", legacy="if/elif isinstance chains",
       paired=True, migratable=False, detector="ast",
       notes="Legacy detection heuristic (>=2-arm isinstance ladder)."),

    _r(idiom_id="dict-union", pep=584, title="Add Union Operators To dict",
       bucket="collections", introduced_in="3.9",
       modern="a | b / a |= b", legacy="{**a, **b} / copy-then-update",
       paired=True, migratable=True, detector="ast"),

    _r(idiom_id="unpacking-generalizations", pep=448, title="Additional Unpacking Generalizations",
       bucket="collections", introduced_in="3.5",
       modern="[*a, *b] / {**a, **b} / f(*a, *b)",
       legacy="list(a) + list(b) / dict(a); d.update(b)",
       paired=True, migratable=True, detector="ast",
       notes="Prior work: RIdiom."),

    _r(idiom_id="extended-unpacking", pep=3132, title="Extended Iterable Unpacking",
       bucket="collections", introduced_in="3.0",
       modern="first, *rest = xs", legacy="first = xs[0]; rest = xs[1:]",
       paired=True, migratable=True, detector="ast"),

    _r(idiom_id="exception-chaining", pep=3134, title="Exception Chaining and Embedded Tracebacks",
       bucket="exceptions", introduced_in="3.0",
       modern="raise New(...) from err", legacy="raise New(...) inside except, no from",
       paired=True, migratable=True, detector="linter", linter_rules=("B904",)),

    _r(idiom_id="exception-groups", pep=654, title="Exception Groups and except*",
       bucket="exceptions", introduced_in="3.11",
       modern="ExceptionGroup / except*", paired=False, detector="ast",
       notes="Manual multi-error aggregation too varied to pair against."),

    _r(idiom_id="async-await", pep=492, title="Coroutines with async and await syntax",
       bucket="async", introduced_in="3.5",
       modern="async def / await", paired=False, detector="ast",
       notes="The legacy form (@asyncio.coroutine + yield from) was removed in "
             "3.11; effectively extinct, so usage count only."),

    _r(idiom_id="async-generators", pep=525, title="Asynchronous Generators",
       bucket="async", introduced_in="3.6",
       modern="async def with yield", legacy="hand-written __aiter__/__anext__ classes",
       paired=True, migratable=False, detector="ast"),

    _r(idiom_id="async-comprehensions", pep=530, title="Asynchronous Comprehensions",
       bucket="async", introduced_in="3.6",
       modern="[x async for x in aiter]", legacy="append loop inside async def",
       paired=True, migratable=True, detector="ast"),

    _r(idiom_id="context-vars", pep=567, title="Context Variables",
       bucket="async", introduced_in="3.7",
       modern="contextvars.ContextVar", legacy="threading.local in async code",
       paired=True, migratable=False, detector="ast",
       notes="Pair only meaningful in async-using files; scope the denominator."),

    _r(idiom_id="matmul-operator", pep=465, title="Dedicated matrix multiplication operator",
       bucket="operators", introduced_in="3.5",
       modern="a @ b", legacy="np.dot(a, b) / a.dot(b)",
       paired=True, migratable=True, detector="ast",
       notes="Receiver type unknowable statically; medium confidence, numeric "
             "repos only."),

    _r(idiom_id="breakpoint", pep=553, title="Built-in breakpoint()",
       bucket="debugging", introduced_in="3.7",
       modern="breakpoint()", legacy="import pdb; pdb.set_trace()",
       paired=True, migratable=True, detector="linter", linter_rules=("T100",)),

    _r(idiom_id="str-affix-removal", pep=616,
       title="String methods to remove prefixes and suffixes",
       bucket="strings", introduced_in="3.9",
       modern="s.removeprefix(p)", legacy="if s.startswith(p): s = s[len(p):]",
       paired=True, migratable=True, detector="linter", linter_rules=("FURB188",)),

    _r(idiom_id="zip-strict", pep=618, title="Add Optional Length-Checking To zip",
       bucket="control-flow", introduced_in="3.10",
       modern="zip(a, b, strict=True)", legacy="bare zip(a, b)",
       paired=True, migratable=True, detector="linter", linter_rules=("B905",),
       notes="Legacy is only wrong when equal lengths are assumed — strictly a "
             "conservative pair."),

    _r(idiom_id="exception-notes", pep=678, title="Enriching Exceptions with Notes",
       bucket="exceptions", introduced_in="3.11",
       modern="err.add_note(...)", paired=False, detector="ast",
       notes="Legacy (message munging on re-raise) too varied to pair."),

    _r(idiom_id="inlined-comprehensions", pep=709, title="Inlined Comprehensions",
       bucket="comprehensions", introduced_in="3.12",
       modern="(no surface syntax — interpreter optimization)",
       paired=False, detector="none",
       notes="NOT MINABLE: changes comprehension semantics/performance, not "
             "source form. Kept for taxonomy completeness; excluded from mining."),

    _r(idiom_id="template-strings", pep=750, title="Template Strings",
       bucket="strings", introduced_in="3.14",
       modern='t"..." template literals', paired=False, detector="ast",
       notes="Too new to pair against ad-hoc escaping patterns; usage count, "
             "prime post-cutoff test cell."),
]

ALL_IDIOMS: list[IdiomSpec] = STATIC_IDIOMS + RUNTIME_IDIOMS
BY_ID: dict[str, IdiomSpec] = {i.idiom_id: i for i in ALL_IDIOMS}
BY_PEP: dict[int, IdiomSpec] = {i.pep: i for i in ALL_IDIOMS}


def validate() -> None:
    assert len(BY_ID) == len(ALL_IDIOMS), "duplicate idiom_id"
    assert len(BY_PEP) == len(ALL_IDIOMS), "duplicate pep"
    for i in ALL_IDIOMS:
        if i.superseded_by is not None:
            assert i.superseded_by in BY_PEP, f"{i.idiom_id}: superseded_by PEP not in taxonomy"
        if i.detector == "linter":
            assert i.linter_rules, f"{i.idiom_id}: linter detector needs rules"


if __name__ == "__main__":
    validate()
    for kind, group in (("STATIC", STATIC_IDIOMS), ("RUNTIME", RUNTIME_IDIOMS)):
        paired = sum(i.paired for i in group)
        migr = sum(i.migratable for i in group)
        print(f"\n{kind}: {len(group)} idioms ({paired} paired, {migr} migratable)")
        for i in group:
            flags = ("P" if i.paired else "-") + ("M" if i.migratable else "-")
            ver = i.introduced_in or "-"
            print(f"  PEP {i.pep:>4}  {ver:>4}  [{flags}] {i.detector:<13} {i.idiom_id}")
    print(f"\nTOTAL: {len(ALL_IDIOMS)} idioms, "
          f"{sum(i.paired for i in ALL_IDIOMS)} paired, "
          f"{sum(i.migratable for i in ALL_IDIOMS)} migratable")
