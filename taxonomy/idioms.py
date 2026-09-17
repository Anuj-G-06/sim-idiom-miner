"""The idiom taxonomy.

Each idiom is a (modern form, legacy form) pair wherever a genuine counterpart
exists, so we can report an *adoption rate* instead of a bare count. "898
f-strings" only means something next to "22 .format() calls".

Idioms with no detectable counterpart (`paired=False`) are reported as usage
counts only; their adoption column is left blank rather than faked as 100%.

TWO DETECTORS
-------------
`ast` - our own visitor in analyzers/static_ast.py. Used where the pattern is
        cleanly expressible as a node shape (f-strings, unions, except handlers).
`ruff` - `ruff_legacy_rules` names rules whose violations *are* the legacy form.
        Used where ruff's implementation is materially better than anything we
        would hand-roll: pathlib migration, append-in-loop detection,
        prefix-slice detection, timezone-naive datetimes.

The taxonomy was cross-checked against ruff's 951-rule catalog (the pyupgrade,
refurb, flake8-simplify, perflint, flake8-use-pathlib and flake8-return linters
are, between them, a curated index of legacy->modern Python idiom pairs) rather
than assembled from memory. Instances are deduplicated on
(file, line, idiom, verdict) so an idiom found by both detectors counts once.

`regex` is recorded for reference and cross-language portability, but is never
the detector - regex over Python source misses multi-line spans and fires
inside strings and comments.
"""

from __future__ import annotations

from dataclasses import dataclass

STATIC = "static"
DYNAMIC = "dynamic"


@dataclass(frozen=True)
class Idiom:
    id: str
    pep: int
    bucket: str
    idiom_type: str  # STATIC | DYNAMIC
    modern: str  # the idiomatic form
    legacy: str  # the form it replaced ("-" when none)
    paired: bool  # can an adoption rate be computed?
    regex: str  # reference pattern, not the detector
    note: str = ""
    ruff_legacy_rules: tuple[str, ...] = ()
    ruff_modern_rules: tuple[str, ...] = ()
    # True when only the LEGACY side is detectable. Ruff reports violations,
    # never correct usages, so an idiom with no modern-side detector would
    # otherwise show a structurally-false 0% adoption. These report a legacy
    # count with adoption left blank.
    legacy_only: bool = False
    # Python version in which the MODERN form became usable, when that differs
    # from the idiom's PEP version. Availability scoring needs "when could this
    # have been written", not "which PEP deprecated the old way" - collections.abc
    # has been importable since 3.3, but PEP 585 (3.9) is what deprecated the
    # typing aliases. Without this the tool reports impossible instances:
    # idiomatic code apparently written before its own idiom existed.
    modern_since: str | None = None

    @property
    def detector(self) -> str:
        if self.idiom_type == DYNAMIC:
            return "runtime introspection"
        if self.ruff_legacy_rules:
            return "ast + ruff" if self.regex else "ruff"
        return "ast"


# ---------------------------------------------------------------------------
# STATIC - paired. Both sides detectable, adoption% meaningful.
# ---------------------------------------------------------------------------
_STATIC_PAIRED = [
    Idiom(
        "string-formatting", 498, "strings", STATIC,
        "f-string", "%-format or str.format()", True,
        r'f["\']|%\s*\(|\.format\(',
        "PEP 498 f-strings replace both older interpolation styles.",
        ruff_legacy_rules=("UP031", "UP032", "UP030"),
    ),
    Idiom(
        "union-syntax", 604, "typing", STATIC,
        "X | None", "Optional[X] / Union[X, Y]", True,
        r"\|\s*None|Optional\[|Union\[",
        "PEP 604 unions; available from 3.10, the project floor.",
        ruff_legacy_rules=("UP007", "UP045", "UP038"),
    ),
    Idiom(
        "builtin-generics", 585, "typing", STATIC,
        "list[int], dict[str, int]", "typing.List, typing.Dict", True,
        r"\b(list|dict|tuple|set)\[|\b(List|Dict|Tuple|Set)\[",
        "PEP 585 generics in standard collections.",
        ruff_legacy_rules=("UP006",),
    ),
    Idiom(
        "abc-imports", 585, "imports", STATIC,
        "collections.abc.Callable", "typing.Callable", True,
        r"from collections\.abc import|from typing import.*Callable",
        "typing.Callable and friends are deprecated aliases. PEP 585 (3.9) deprecated "
        "them, but collections.abc itself dates to 3.3 - see modern_since.",
        modern_since="3.3",
        ruff_legacy_rules=(),  # UP035 removed: it also fires for typing.List/Dict, which is
        # builtin-generics evidence, not abc-imports. The AST covers the
        # collections.abc half completely, so dropping it is lossless.
    ),
    Idiom(
        "pathlib-usage", 428, "filesystem", STATIC,
        "pathlib.Path", "os.path.* / builtin open()", True,
        r"Path\(|os\.path\.",
        "PEP 428. The largest single idiom family in this codebase.",
        ruff_legacy_rules=(
            "PTH100", "PTH101", "PTH102", "PTH103", "PTH104", "PTH105", "PTH106",
            "PTH107", "PTH108", "PTH109", "PTH110", "PTH111", "PTH112", "PTH113",
            "PTH114", "PTH115", "PTH116", "PTH117", "PTH118", "PTH119", "PTH120",
            "PTH121", "PTH122", "PTH123", "PTH124", "PTH201", "PTH202", "PTH204",
            "PTH207", "PTH208",
        ),
    ),
    # One idiom, two legacy forms. Splitting them left each half with a
    # phantom denominator: the AST supplies the modern evidence (the
    # comprehensions themselves) and it cannot be attributed to both.
    Idiom(
        "comprehension", 202, "comprehensions", STATIC,
        "[f(x) for x in xs]", "append() in a loop, or list(map(...))", True,
        r"list\(map\(|list\(filter\(|\.append\(",
        "PEP 202. Legacy side covers both manual accumulation and map/filter.",
        ruff_legacy_rules=("PERF401", "PERF402", "FURB122", "C417"),
    ),
    Idiom(
        "collection-literals", 8, "collections", STATIC,
        "{} / [] / {1, 2}", "dict() / list() / set([...])", True,
        r"\b(dict|list|tuple|set)\(\)",
        "Literals are faster and clearer than the constructor call.",
        ruff_legacy_rules=("C400", "C401", "C402", "C403", "C404", "C405", "C406", "C408", "C418"),
        legacy_only=True,
    ),
    Idiom(
        "exception-chaining", 3134, "exceptions", STATIC,
        "raise ... from err", "bare raise inside except", True,
        r"raise\s+\w+.*\s+from\s+",
        "Losing __cause__ discards the original traceback.",
        ruff_legacy_rules=("B904",),
    ),
    Idiom(
        "exception-specificity", 8, "exceptions", STATIC,
        "except SpecificError", "bare except:", True,
        r"except\s*:",
        "PEP 8: never use a bare except clause.",
        ruff_legacy_rules=("E722",),
    ),
    Idiom(
        "verbose-raise", 3134, "exceptions", STATIC,
        "bare `raise` to re-raise", "raise e (re-binding the caught name)", True,
        r"raise\s+\w+\s*$",
        "A bare raise preserves the original traceback.",
        ruff_legacy_rules=("TRY201",),
    ),
    Idiom(
        "suppress-exception", 343, "exceptions", STATIC,
        "contextlib.suppress(Err)", "try/except/pass", True,
        r"contextlib\.suppress|suppress\(",
        "PEP 343 context manager expresses intent better than except: pass.",
        ruff_legacy_rules=("SIM105",),
    ),
    Idiom(
        "resource-management", 343, "resource-management", STATIC,
        "with open(...)", "open() without with", True,
        r"with\s+open\(|=\s*open\(",
        "PEP 343 guarantees the handle is closed on any exit path.",
        ruff_legacy_rules=("SIM115",),
    ),
    Idiom(
        "nested-with", 343, "resource-management", STATIC,
        "with a, b:", "nested with statements", True,
        r"with\s+.*:\s*$",
        "PEP 343 supports multiple context managers in one statement.",
        ruff_legacy_rules=("SIM117",),
    ),
    Idiom(
        "type-comparison", 8, "comparisons", STATIC,
        "isinstance(x, T)", "type(x) == T", True,
        r"type\([^)]*\)\s*[=!]=",
        "PEP 8: isinstance honours subclassing; == does not.",
        ruff_legacy_rules=("E721",),
    ),
    Idiom(
        "truth-testing", 8, "comparisons", STATIC,
        "if x: / if x is None:", "if x == True / == None", True,
        r"==\s*(True|False|None)",
        "PEP 8: use `is` for singletons, implicit truthiness for booleans.",
        ruff_legacy_rules=("E711", "E712"),
    ),
    Idiom(
        "dict-membership", 8, "collections", STATIC,
        "key in d", "key in d.keys()", True,
        r"in\s+\w+\.keys\(\)",
        ".keys() builds a view for nothing; `in` already tests keys.",
        ruff_legacy_rules=("SIM118",),
        legacy_only=True,
    ),
    Idiom(
        "dict-merge", 584, "collections", STATIC,
        "a | b", "{**a, **b}", True,
        r"\{\*\*.*\*\*.*\}",
        "PEP 584 dict union operator; available from 3.9.",
        ruff_legacy_rules=(),  # PIE800 detects an unnecessary spread inside a literal,
        # not the PEP 584 merge form. No ruff rule covers that; the AST owns it.
        legacy_only=True,
    ),
    Idiom(
        "str-affix-strip", 616, "strings", STATIC,
        "removeprefix / removesuffix", "startswith + slice", True,
        r"removeprefix\(|removesuffix\(",
        "PEP 616; the slice form silently mis-slices when the affix is absent.",
        ruff_legacy_rules=("FURB188",),
    ),
    Idiom(
        "zip-strict", 618, "iteration", STATIC,
        "zip(a, b, strict=True)", "zip(a, b)", True,
        r"zip\([^)]*strict\s*=",
        "PEP 618; without strict= a length mismatch is silently truncated.",
        ruff_legacy_rules=("B905",),
    ),
    Idiom(
        "early-return", 8, "control-flow", STATIC,
        "return early, no else", "else after return/raise", True,
        r"else:",
        "Removing the else de-indents the happy path.",
        ruff_legacy_rules=("RET505", "RET506", "RET507", "RET508"),
        legacy_only=True,
    ),
    Idiom(
        "ternary-expression", 308, "control-flow", STATIC,
        "x = a if cond else b", "4-line if/else assignment", True,
        r"\sif\s+.*\selse\s",
        "PEP 308 conditional expression.",
        ruff_legacy_rules=("SIM108",),
    ),
    Idiom(
        "collapsible-if", 8, "control-flow", STATIC,
        "if a and b:", "nested if statements", True,
        r"if\s+.*:\s*$",
        "Nested ifs with no else collapse to a single condition.",
        ruff_legacy_rules=("SIM102",),  # SIM103 (needless-bool) is a different idiom
        legacy_only=True,
    ),
    Idiom(
        "timezone-aware-datetime", 615, "datetime", STATIC,
        "datetime.now(tz=...)", "naive datetime.now()", True,
        r"datetime\.(now|utcnow)\(",
        "PEP 615 zoneinfo; naive datetimes silently assume local time.",
        ruff_legacy_rules=("DTZ001", "DTZ002", "DTZ003", "DTZ004", "DTZ005", "DTZ006", "DTZ007", "DTZ011", "DTZ012"),
    ),
    Idiom(
        "super-call", 3135, "classes", STATIC,
        "super().__init__()", "super(Cls, self).__init__()", True,
        r"super\(\s*\)",
        "PEP 3135 zero-argument super.",
        ruff_legacy_rules=("UP008",),
    ),
    Idiom(
        "open-modes", 8, "filesystem", STATIC,
        "open(p)", 'open(p, "r")', True,
        r'open\([^)]*["\']r["\']',
        "Text-read is the default mode.",
        ruff_legacy_rules=("UP015", "UP020"),
    ),
    Idiom(
        "yoda-conditions", 8, "comparisons", STATIC,
        "if age > 18:", "if 18 < age:", True,
        r"if\s+[\d\"']",
        "PEP 8 readability: put the subject on the left.",
        ruff_legacy_rules=("SIM300",),
        legacy_only=True,
    ),
    Idiom(
        "implicit-str-concat", 8, "strings", STATIC,
        "explicit + or one literal", "adjacent string literals", True,
        r'"\s*"',
        "Adjacent literals on one line usually mean a forgotten comma.",
        ruff_legacy_rules=("ISC001", "ISC002"),  # ISC003 removed: it flags explicit
        # concatenation, which is this idiom's MODERN form.
        legacy_only=True,
    ),
    Idiom(
        "lambda-assignment", 8, "functions", STATIC,
        "def f(...)", "f = lambda ...", True,
        r"^\s*\w+\s*=\s*lambda",
        "PEP 8: bind with def so tracebacks carry the name.",
        ruff_legacy_rules=("E731",),
        legacy_only=True,
    ),
]

# ---------------------------------------------------------------------------
# STATIC - usage-only. No detectable legacy counterpart; count feature adoption.
# adoption% is left blank for these rather than faked as 100%.
# ---------------------------------------------------------------------------
_STATIC_USAGE = [
    Idiom("pattern-matching", 634, "control-flow", STATIC,
          "match/case", "-", False, r"^\s*match\s+.*:", "Available at the 3.10 floor but unused here."),
    Idiom("walrus", 572, "control-flow", STATIC, "if (n := f()):", "-", False, r":=", ""),
    Idiom("dataclass", 557, "classes", STATIC, "@dataclass", "-", False, r"@dataclass", ""),
    Idiom("enum", 435, "classes", STATIC, "class C(Enum)", "-", False, r"\(\s*(Enum|IntEnum|StrEnum)\s*\)", ""),
    Idiom("protocol", 544, "typing", STATIC, "class P(Protocol)", "-", False, r"\(\s*Protocol\s*\)", ""),
    Idiom("typed-dict", 589, "typing", STATIC, "class T(TypedDict)", "-", False, r"\(\s*TypedDict\s*\)", ""),
    Idiom("variable-annotations", 526, "typing", STATIC, "x: int = 0", "-", False, r"^\s*\w+\s*:\s*[A-Za-z]", ""),
    Idiom("kw-only-args", 3102, "signatures", STATIC, "def f(*, key=...)", "-", False, r"def\s+\w+\([^)]*\*\s*,", ""),
    Idiom("pos-only-args", 570, "signatures", STATIC, "def f(a, /, b)", "-", False, r"def\s+\w+\([^)]*/\s*[,)]", ""),
    Idiom("async-await", 492, "async", STATIC, "async def / await", "-", False, r"async\s+def", ""),
    Idiom("context-manager-stmt", 343, "resource-management", STATIC, "with ...", "-", False, r"^\s*with\s+", ""),
    Idiom("generator-expression", 289, "comprehensions", STATIC, "(x for x in xs)", "-", False, r"\(\s*\w+\s+for\s+", ""),
    Idiom("future-annotations", 563, "typing", STATIC,
          "from __future__ import annotations", "-", False, r"from __future__ import annotations", ""),
    Idiom("numeric-underscores", 515, "literals", STATIC, "1_000_000", "-", False, r"\d_\d", ""),
    Idiom("slots-declaration", 8, "classes", STATIC,
          "__slots__ = (...)", "-", False, r"__slots__",
          "Static counterpart to the dynamic slots-adoption probe; kept as a "
          "separate id so the two detectors are not summed."),
]

# ---------------------------------------------------------------------------
# DYNAMIC - require importing the package and introspecting live objects.
# Invisible to a parser.
# ---------------------------------------------------------------------------
_DYNAMIC = [
    Idiom("all-accuracy", 8, "exports", DYNAMIC,
          "every __all__ name resolves", "__all__ lists a missing name", True,
          r"__all__", "A stale __all__ breaks `from mod import *` at runtime."),
    Idiom("annotation-resolvability", 484, "typing", DYNAMIC,
          "get_type_hints() succeeds", "annotation fails to resolve", True,
          r"", "Forward refs that never resolve break pydantic/dataclass machinery."),
    Idiom("eq-hash-contract", 8, "classes", DYNAMIC,
          "__eq__ and __hash__ consistent", "__eq__ alone (unhashable)", True,
          r"__eq__|__hash__", "Defining __eq__ sets __hash__ to None."),
    Idiom("runtime-checkable-protocol", 544, "typing", DYNAMIC,
          "@runtime_checkable", "-", False, r"runtime_checkable", ""),
    Idiom("context-manager-protocol", 343, "resource-management", DYNAMIC,
          "__enter__ + __exit__ both present", "only one half defined", True,
          r"__enter__|__exit__", "A half-implemented CM raises only when used in `with`."),
    Idiom("async-context-manager", 492, "async", DYNAMIC,
          "__aenter__ + __aexit__", "only one half defined", True, r"__aenter__", ""),
    Idiom("slots-adoption", 8, "classes", DYNAMIC, "__slots__ defined", "-", False, r"__slots__", ""),
    Idiom("descriptor-properties", 8, "classes", DYNAMIC, "property / descriptor", "-", False, r"@property", ""),
    Idiom("coroutine-functions", 492, "async", DYNAMIC,
          "iscoroutinefunction() is True", "-", False, r"async\s+def", ""),
    Idiom("import-warnings", 8, "runtime", DYNAMIC,
          "clean import", "Deprecation/Future warning at import", True,
          r"", "Warnings raised at import leak into every consumer."),
    Idiom("module-importability", 8, "runtime", DYNAMIC,
          "module imports", "ImportError at import", True,
          r"", "Modules behind optional extras are invisible to dynamic analysis."),
]

ALL_IDIOMS: list[Idiom] = _STATIC_PAIRED + _STATIC_USAGE + _DYNAMIC
BY_ID: dict[str, Idiom] = {i.id: i for i in ALL_IDIOMS}

STATIC_IDIOMS = [i for i in ALL_IDIOMS if i.idiom_type == STATIC]
DYNAMIC_IDIOMS = [i for i in ALL_IDIOMS if i.idiom_type == DYNAMIC]

# ruff rule code -> (idiom_id, verdict) for the ruff-backed detector
RUFF_RULE_TO_IDIOM: dict[str, tuple[str, str]] = {}
for _i in ALL_IDIOMS:
    for _r in _i.ruff_legacy_rules:
        RUFF_RULE_TO_IDIOM[_r] = (_i.id, "legacy")
    for _r in _i.ruff_modern_rules:
        RUFF_RULE_TO_IDIOM[_r] = (_i.id, "idiomatic")

# Every ruff rule the idiom detector needs. Passed to `ruff check --select`.
RUFF_SELECT: tuple[str, ...] = tuple(sorted(RUFF_RULE_TO_IDIOM))


def get(idiom_id: str) -> Idiom | None:
    return BY_ID.get(idiom_id)
