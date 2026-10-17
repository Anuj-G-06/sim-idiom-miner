"""Ruff miner: ruff's parser tests and lint fixtures, as per-version validation examples.

    dataset/python/ruff_tests/<version>/<idiom>/modern_NN.py      uses the idiom
    dataset/python/ruff_tests/<version>/<idiom>/unchanged_NN.py   looks like it, but is not it
    dataset/python/ruff_tests/<version>/manifest.json             provenance

The source is ruff's parser test suite in baselines/ruff
(crates/ruff_python_parser/resources): `inline/ok` and `valid/` hold code ruff
must accept, `inline/err` and `invalid/` code it must reject, often only
because the syntax is too new for the version in the file's `parse_options`
header. These are validation cases only: written after each PEP shipped, they
are never shown to the rule writer.

Which idiom a file shows, and whether it uses it or only resembles it (`match`
or `lazy` used as a plain name), was decided by reading each file, and is the
MAPPING below. A file is placed in every version folder where its idiom exists
and the file is valid Python for that version: for ok/ and valid/ files, the
version's own parser accepts it (ruff's parser tests put `await` and `return`
at module level on purpose, which only the compiler rejects); for err/ and
invalid/ files, the version compiles it, so only those whose error was the
version itself are kept.

Lint-rule fixtures (crates/ruff_linter/resources/test/fixtures) are added for
idioms the parser tests cannot show, where a whole fixture uses the construct
throughout (LINT_MAPPING); they are placed where the version's parser accepts
them. Fixtures mixing an idiom's old and new forms in one file (T100 for
breakpoint, S202 for tarfile filters) are left out.

    python -m sim_miner.mining.ruff_miner
"""

from __future__ import annotations

import json
import shutil
import subprocess

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS, interpreter
from sim_miner.schemas.taxonomy import BY_ID

RUFF = paths.REPO / "baselines" / "ruff"
SOURCE = RUFF / "crates" / "ruff_python_parser" / "resources"
FIXTURES = RUFF / "crates" / "ruff_linter" / "resources" / "test" / "fixtures"
OUT = paths.LANGUAGE_DIR / "ruff_tests"

# idiom -> {"modern": [...], "unchanged": [...]}, paths relative to SOURCE
MAPPING = {
    "walrus": {
        "modern": [
            "inline/err/decorator_named_expression_py37.py",
            "inline/err/invalid_annotation_py314.py",
            "inline/err/invalid_annotation_function_py314.py",
            "inline/err/unparenthesized_named_expr_index_py38.py",
            "inline/err/unparenthesized_named_expr_set_comp_py38.py",
            "inline/err/unparenthesized_named_expr_set_literal_py38.py",
            "inline/err/walrus_py37.py",
            "inline/ok/decorator_expression_py39.py",
            "inline/ok/match_stmt_subject_expr.py",
            "inline/ok/match_stmt_valid_guard_expr.py",
            "inline/ok/non_rebound_comprehension_variable.py",
            "inline/ok/parenthesized_named_expr_index_py38.py",
            "inline/ok/parenthesized_named_expr_py38.py",
            "inline/ok/unparenthesized_named_expr_index_py39.py",
            "inline/ok/unparenthesized_named_expr_py39.py",
            "inline/ok/valid_annotation_class.py",
            "inline/ok/valid_annotation_function_py313.py",
            "inline/ok/valid_annotation_py313.py",
            "inline/ok/walrus_py38.py",
            "valid/expressions/arguments.py",
            "valid/expressions/dictionary.py",
            "valid/expressions/generator.py",
            "valid/expressions/list.py",
            "valid/expressions/named.py",
            "valid/expressions/parenthesized.py",
            "valid/expressions/set.py",
            "valid/expressions/slice.py",
            "valid/expressions/subscript.py",
            "valid/expressions/tuple.py",
            "valid/expressions/unary_op.py",
            "valid/expressions/yield.py",
            "valid/expressions/yield_from.py",
            "valid/other/decorator.py",
            "valid/statement/ambiguous_lpar_with_items.py",
            "valid/statement/if.py",
            "valid/statement/match.py",
            "valid/statement/return.py",
            "valid/statement/type.py",
            "valid/statement/while.py",
        ],
    },
    "positional-only-params": {
        "modern": [
            "inline/ok/pos_only_py38.py",
            "valid/expressions/lambda.py",
            "valid/statement/function.py",
        ],
    },
    "pattern-matching": {
        "modern": [
            "inline/err/match_before_py310.py",
            "inline/err/unary_plus_py314.py",
            "inline/ok/class_keyword_in_case_pattern.py",
            "inline/ok/different_match_pattern_bindings.py",
            "inline/ok/duplicate_match_key_attr.py",
            "inline/ok/irrefutable_case_pattern_at_end.py",
            "inline/ok/match_after_py310.py",
            "inline/ok/match_as_pattern.py",
            "inline/ok/match_as_pattern_soft_keyword.py",
            "inline/ok/match_attr_pattern_soft_keyword.py",
            "inline/ok/match_classify_as_keyword_1.py",
            "inline/ok/match_classify_as_keyword_2.py",
            "inline/ok/match_classify_as_keyword_or_identifier.py",
            "inline/ok/match_sequence_pattern_parentheses_terminator.py",
            "inline/ok/match_sequence_pattern_terminator.py",
            "inline/ok/match_stmt_subject_expr.py",
            "inline/ok/match_stmt_valid_guard_expr.py",
            "inline/ok/multiple_assignment_in_case_pattern.py",
            "inline/ok/nested_alternative_patterns.py",
            "inline/ok/unary_plus_py315.py",
            "invalid/statements/match/unary_add_usage.py",
            "valid/expressions/f_string.py",
            "valid/expressions/t_string.py",
            "valid/statement/match.py",
        ],
        "unchanged": [  # `match` / `case` as plain names
            "inline/ok/match_annotated_assignment.py",
            "inline/ok/match_classify_as_identifier_1.py",
            "inline/ok/match_classify_as_identifier_2.py",
            "valid/expressions/name.py",
        ],
    },
    "exception-groups": {
        "modern": [
            "inline/err/except_star_py310.py",
            "inline/err/except_stmt_unparenthesized_tuple_no_as_py313.py",
            "inline/ok/except_star_py311.py",
            "inline/ok/except_stmt_unparenthesized_tuple_no_as_py314.py",
        ],
    },
    "variadic-generics": {
        "modern": [
            "inline/err/param_with_star_annotation_py310.py",
            "inline/err/star_index_py310.py",
            "inline/ok/param_with_star_annotation.py",
            "inline/ok/param_with_star_annotation_py311.py",
            "inline/ok/star_index_py311.py",
            "valid/expressions/starred.py",
            "valid/expressions/subscript.py",
            "valid/statement/function.py",
            "valid/statement/type.py",
        ],
        "unchanged": [  # x[(*a, b)]: a parenthesized tuple, valid before PEP 646
            "inline/ok/parenthesized_star_index_py310.py",
        ],
    },
    "type-param-syntax": {
        "modern": [
            "inline/err/type_param_default_py312.py",
            "inline/err/type_stmt_py311.py",
            "inline/ok/class_type_params_py312.py",
            "inline/ok/function_type_params_py312.py",
            "inline/ok/non_duplicate_type_parameter_names.py",
            "inline/ok/simple_stmts_with_semicolons.py",
            "inline/ok/type_param_default_py313.py",
            "inline/ok/type_param_param_spec.py",
            "inline/ok/type_param_type_var.py",
            "inline/ok/type_param_type_var_tuple.py",
            "inline/ok/type_stmt_py312.py",
            "valid/statement/class.py",
            "valid/statement/function.py",
            "valid/statement/type.py",
        ],
        "unchanged": [  # `type` as a plain name
            "valid/expressions/name.py",
        ],
    },
    "type-param-defaults": {
        "modern": [
            "inline/err/type_param_default_py312.py",
            "inline/ok/non_duplicate_type_parameter_names.py",
            "inline/ok/type_param_default_py313.py",
            "inline/ok/type_param_param_spec.py",
            "inline/ok/type_param_type_var.py",
            "inline/ok/type_param_type_var_tuple.py",
            "valid/statement/class.py",
            "valid/statement/type.py",
        ],
    },
    "fstring-grammar": {
        "modern": [
            "inline/err/pep701_f_string_py311.py",
            "inline/err/pep701_nested_interpolation_py311.py",
            "inline/ok/pep701_f_string_py312.py",
            "valid/expressions/f_string.py",
        ],
        "unchanged": [  # f-strings that were already valid before PEP 701
            "inline/ok/fstring_format_spec_terminator.py",
            "inline/ok/non_nested_quote_in_format_spec_py311.py",
            "inline/ok/pep701_f_string_py311.py",
        ],
    },
    "template-strings": {
        "modern": [
            "inline/err/template_strings_py313.py",
            "inline/ok/pep750_t_string_py314.py",
            "inline/ok/template_strings_py314.py",
            "valid/expressions/t_string.py",
        ],
    },
    "except-without-parens": {
        "modern": [
            "inline/err/except_stmt_unparenthesized_tuple_no_as_py313.py",
            "inline/ok/except_stmt_unparenthesized_tuple_no_as_py314.py",
        ],
    },
    "lazy-imports": {
        "modern": [
            "inline/err/lazy_import_stmt_py314.py",
            "inline/ok/lazy_import_relative_py315.py",
            "inline/ok/lazy_import_semantic_ok_py315.py",
            "inline/ok/lazy_import_stmt_py315.py",
        ],
        "unchanged": [  # `lazy` on its own line, then an ordinary import
            "inline/ok/lazy_import_soft_keyword_split_py315.py",
        ],
    },
    "comprehension-unpacking": {
        "modern": [
            "inline/err/pep_798_unpacking_comprehensions_py314.py",
            "inline/err/starred_list_comp_py314.py",
            "inline/ok/pep_798_unpacking_comprehensions_py315.py",
            "inline/ok/starred_list_comp_py315.py",
        ],
    },
}

# idiom -> {"modern": [...]}, lint fixtures relative to FIXTURES
LINT_MAPPING = {
    "dataclasses": {  # RUF008, RUF009, RUF045, RUF049; not the attrs variants
        "modern": [
            "ruff/RUF008.py",
            "ruff/RUF008_deferred.py",
            "ruff/RUF009.py",
            "ruff/RUF009_deferred.py",
            "ruff/RUF045.py",
            "ruff/RUF049.py",
        ],
    },
    "context-vars": {  # B039: mutable ContextVar defaults
        "modern": ["flake8_bugbear/B039.py", "flake8_bugbear/B039_extended.py"],
    },
    "literal-types": {  # PYI030, PYI051, PYI062
        "modern": [
            "flake8_pyi/PYI030.py",
            "flake8_pyi/PYI051.py",
            "flake8_pyi/PYI062.py",
        ],
    },
}

# ast.parse with feature_version, so 3.6 and 3.7 (checked with the 3.8
# interpreter) still get their own grammar, as far as CPython supports it.
_PARSE = "import ast, sys; ast.parse(sys.stdin.read(), feature_version=({v}))"
_COMPILE = "import sys; compile(sys.stdin.read(), 'x', 'exec')"


def _accepts(check: str, code: str, python: str) -> bool:
    return (
        subprocess.run(
            [python, "-I", "-c", check],
            input=code,
            capture_output=True,
            text=True,
            timeout=10,
        ).returncode
        == 0
    )


def parses(code: str, version: str, python: str) -> bool:
    """This version's parser accepts it (the compiler's later checks are not run)."""
    return _accepts(_PARSE.format(v=version.replace(".", ", ")), code, python)


def valid(code: str, rel: str, version: str, python: str) -> bool:
    """ok/ and valid/: the parser accepts it. err/ and invalid/: it compiles."""
    if rel.startswith(("inline/err/", "invalid/")):
        return _accepts(_COMPILE, code, python)
    return parses(code, version, python)


def target_version(code: str) -> str | None:
    """The version from the file's `# parse_options` header, if any."""
    first = code.splitlines()[0] if code else ""
    if first.startswith("# parse_options:"):
        return json.loads(first.split(":", 1)[1]).get("target-version")
    return None


def export(version: str, commit: str) -> dict:
    python, out = interpreter(version), OUT / version
    v = tuple(map(int, version.split(".")))
    idioms = {}
    for idiom in dict.fromkeys([*MAPPING, *LINT_MAPPING]):
        spec = BY_ID[idiom]
        if spec.introduced_in and tuple(map(int, spec.introduced_in.split("."))) > v:
            continue
        files, n = [], {}
        for root, mapping in ((SOURCE, MAPPING), (FIXTURES, LINT_MAPPING)):
            for kind, rels in mapping.get(idiom, {}).items():
                for rel in rels:
                    code = (root / rel).read_text()
                    ok = (
                        valid(code, rel, version, python)
                        if root == SOURCE
                        else parses(code, version, python)
                    )
                    if not ok:
                        continue
                    n[kind] = n.get(kind, 0) + 1
                    name = f"{kind}_{n[kind]:02d}.py"
                    (out / idiom).mkdir(parents=True, exist_ok=True)
                    (out / idiom / name).write_text(code)
                    files.append(
                        {
                            "file": f"{idiom}/{name}",
                            "kind": kind,
                            "source": str((root / rel).relative_to(RUFF)),
                            "ruff_target_version": target_version(code),
                        }
                    )
        if files:
            idioms[idiom] = files
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": version,
        "source": "https://github.com/astral-sh/ruff",
        "commit": commit,
        "how": "ruff's parser tests and lint fixtures, verbatim; source is the path in the ruff checkout. modern: uses the idiom; unchanged: looks like it but is "
        "not it (e.g. `match` as a plain name). Placed where the idiom exists and the file is valid "
        "Python for this version. ruff_target_version is the version ruff's test uses, if it sets one.",
        "idioms": idioms,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    commit = subprocess.run(
        ["git", "-C", str(RUFF), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    shutil.rmtree(OUT, ignore_errors=True)
    for version in VERSIONS:
        m = export(version, commit)
        counts = {i: len(fs) for i, fs in m["idioms"].items()}
        print(f"Python {version}: {sum(counts.values())} files, {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
