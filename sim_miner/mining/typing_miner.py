"""Typing miner: the typing conformance suite, as per-version validation examples.

    dataset/python/typing_tests/<version>/<idiom>/modern_NN.py    uses the idiom
    dataset/python/typing_tests/<version>/manifest.json           provenance

The source is python/typing's conformance suite in baselines/typing
(conformance/tests): one file per typing feature, written by the typing
council and type-checker maintainers to show what every checker must accept
or reject (`# E` marks lines a checker must flag; they are still valid Python).
These are validation cases only: never shown to the rule writer.

Which idiom a file shows was decided by reading its docstring and code, and
is the MAPPING below. A whole file is one example. It is placed in every
version folder where its idiom exists and the version's parser accepts it.

Left out: `historical_positional.py` mixes the pre-3.8 `__x` convention with a
real `/`, so no single label fits it.

    python -m sim_miner.mining.typing_miner
"""

from __future__ import annotations

import json
import shutil
import subprocess

from sim_miner import paths
from sim_miner.mining.doc_miner import VERSIONS, interpreter
from sim_miner.mining.ruff_miner import parses
from sim_miner.schemas.taxonomy import BY_ID

TYPING = paths.REPO / "baselines" / "typing"
SOURCE = TYPING / "conformance" / "tests"
OUT = paths.LANGUAGE_DIR / "typing_tests"

# idiom -> conformance files that use it
MAPPING = {
    "type-hints": [
        "aliases_implicit.py",
        "aliases_newtype.py",
        "annotations_coroutines.py",
        "annotations_generators.py",
        "annotations_methods.py",
        "annotations_typeexpr.py",
        "callables_annotation.py",
        "callables_subtyping.py",
        "classes_classvar.py",
        "directives_cast.py",
        "directives_no_type_check.py",
        "directives_type_checking.py",
        "generics_base_class.py",
        "generics_basic.py",
        "generics_scoping.py",
        "generics_type_erasure.py",
        "generics_upper_bound.py",
        "generics_variance.py",
        "overloads_basic.py",
        "overloads_consistency.py",
        "overloads_definitions.py",
        "overloads_evaluation.py",
        "specialtypes_any.py",
        "specialtypes_none.py",
        "specialtypes_promotions.py",
    ],
    "protocol": [
        "callables_protocol.py",
        "protocols_class_objects.py",
        "protocols_definition.py",
        "protocols_explicit.py",
        "protocols_generic.py",
        "protocols_merging.py",
        "protocols_modules.py",
        "protocols_recursive.py",
        "protocols_runtime_checkable.py",
        "protocols_self.py",
        "protocols_subtyping.py",
        "protocols_variance.py",
    ],
    "builtin-generics": ["specialtypes_type.py", "tuples_type_form.py"],
    "literal-types": [
        "literals_interactions.py",
        "literals_parameterizations.py",
        "literals_semantics.py",
    ],
    "typed-dict": [
        "typeddicts_alt_syntax.py",
        "typeddicts_class_syntax.py",
        "typeddicts_inheritance.py",
        "typeddicts_operations.py",
        "typeddicts_type_consistency.py",
        "typeddicts_usage.py",
    ],
    "final-qualifier": [
        "dataclasses_final.py",
        "qualifiers_final_annotation.py",
        "qualifiers_final_decorator.py",
        "typeddicts_final.py",
    ],
    "annotated": ["qualifiers_annotated.py"],
    "param-spec": [
        "generics_paramspec_basic.py",
        "generics_paramspec_components.py",
        "generics_paramspec_semantics.py",
        "generics_paramspec_specialization.py",
        "generics_paramspec_variance.py",
    ],
    "type-alias": ["aliases_explicit.py", "aliases_recursive.py"],
    "variadic-generics": [
        "generics_typevartuple_args.py",
        "generics_typevartuple_basic.py",
        "generics_typevartuple_callable.py",
        "generics_typevartuple_concat.py",
        "generics_typevartuple_overloads.py",
        "generics_typevartuple_specialization.py",
        "generics_typevartuple_unpack.py",
        "generics_typevartuple_variance.py",
        "tuples_unpacked.py",
    ],
    "type-guard": ["narrowing_typeguard.py"],
    "required-notrequired": ["typeddicts_required.py"],
    "self-type": [
        "generics_self_advanced.py",
        "generics_self_attributes.py",
        "generics_self_basic.py",
        "generics_self_protocols.py",
        "generics_self_usage.py",
    ],
    "literal-string": ["literals_literalstring.py"],
    "dataclass-transform": [
        "dataclasses_transform_class.py",
        "dataclasses_transform_converter.py",
        "dataclasses_transform_field.py",
        "dataclasses_transform_func.py",
        "dataclasses_transform_meta.py",
    ],
    "typed-kwargs": ["callables_kwargs.py", "typeddicts_readonly_kwargs.py"],
    "type-param-syntax": [
        "aliases_type_statement.py",
        "aliases_typealiastype.py",
        "generics_syntax_compatibility.py",
        "generics_syntax_declarations.py",
        "generics_syntax_infer_variance.py",
        "generics_syntax_scoping.py",
    ],
    "type-param-defaults": [
        "generics_defaults.py",
        "generics_defaults_referential.py",
        "generics_defaults_specialization.py",
    ],
    "override-decorator": ["classes_override.py"],
    "deprecated-decorator": ["directives_deprecated.py"],
    "readonly-items": [
        "typeddicts_readonly.py",
        "typeddicts_readonly_consistency.py",
        "typeddicts_readonly_inheritance.py",
        "typeddicts_readonly_kwargs.py",
        "typeddicts_readonly_update.py",
    ],
    "typeddict-extra-items": ["typeddicts_extra_items.py"],
    "type-is": ["narrowing_typeis.py"],
    "type-form": ["typeforms_typeform.py"],
    "disjoint-base": ["directives_disjoint_base.py"],
    # typing_extensions.Sentinel, the backport's spelling of PEP 661's sentinel()
    "sentinel": ["specialtypes_sentinels.py"],
    "dataclasses": [
        "dataclasses_descriptors.py",
        "dataclasses_frozen.py",
        "dataclasses_hash.py",
        "dataclasses_inheritance.py",
        "dataclasses_kwonly.py",
        "dataclasses_match_args.py",
        "dataclasses_order.py",
        "dataclasses_postinit.py",
        "dataclasses_slots.py",
        "dataclasses_usage.py",
    ],
}


def export(version: str, commit: str) -> dict:
    python, out = interpreter(version), OUT / version
    v = tuple(map(int, version.split(".")))
    idioms = {}
    for idiom, rels in MAPPING.items():
        spec = BY_ID[idiom]
        if spec.introduced_in and tuple(map(int, spec.introduced_in.split("."))) > v:
            continue
        files = []
        for rel in rels:
            code = (SOURCE / rel).read_text()
            if not parses(code, version, python):
                continue
            name = f"modern_{len(files) + 1:02d}.py"
            (out / idiom).mkdir(parents=True, exist_ok=True)
            (out / idiom / name).write_text(code)
            files.append({"file": f"{idiom}/{name}", "kind": "modern", "source": rel})
        if files:
            idioms[idiom] = files
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": version,
        "source": "https://github.com/python/typing",
        "commit": commit,
        "path": str(SOURCE.relative_to(TYPING)),
        "how": "The typing conformance suite, verbatim: one feature per file, each file a modern use of "
        "its idiom. Placed where the idiom exists and this version's parser accepts the file.",
        "idioms": idioms,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    commit = subprocess.run(
        ["git", "-C", str(TYPING), "rev-parse", "--short", "HEAD"],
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
