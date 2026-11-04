"""IdiomBench on the Hugging Face Hub (#53): the parts that decide what a row is, without the network."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.benchmark.publish import (
    FIELDS,
    assign_splits,
    card,
    curated_rows,
    idiom_rows,
    parse_github_matches,
    repository_rows,
    rule_forms,
    span_rows,
)


def _names(config):
    return [n for n, _, _ in FIELDS[config]]


def test_the_cli_report_gives_each_match_its_rule_and_lines():
    out = "\n".join([
        "::notice file=C:/tmp/sim-hf-1/3.py,line=12,endLine=14,title=kimi/pep604-legacy::Union",
        "::notice file=/tmp/sim-hf-1/3.py,line=20,endLine=20,title=glm/pep498-modern::f-string",
        "not a match line",
    ])
    assert parse_github_matches(out) == {"3.py": [("kimi/pep604-legacy", 12, 14), ("glm/pep498-modern", 20, 20)]}


def test_one_row_per_span_idiom_and_form_listing_every_run_that_found_it():
    meta = {"a/r1": ("union-syntax", 604, "legacy"), "b/r9": ("union-syntax", 604, "legacy"),
            "a/r2": ("fstring", 498, "modern")}
    covering = {("union-syntax", "legacy"): {"a", "b", "c"}, ("fstring", "modern"): {"a"}}
    introduced = {"union-syntax": "3.10", "fstring": "3.6"}
    matches = [("a/r1", 3, 4), ("b/r9", 3, 4), ("a/r2", 3, 4), ("a/r1", 9, 9)]
    rows = span_rows("o/r", "abc123", "pkg/m.py", matches, meta, covering, introduced, floor=3008)
    assert all(list(r) == _names("wild") for r in rows)
    by = {(r["line_start"], r["idiom_id"]): r for r in rows}
    assert len(rows) == 3
    union = by[(3, "union-syntax")]
    assert union["rule_runs"] == ["a", "b"] and union["runs_covering"] == 3 and union["consensus"] is True
    assert union["rule_ids"] == ["a/r1", "b/r9"] and union["form"] == "legacy" and union["pep"] == 604
    # One run of three is not most of them.
    assert by[(9, "union-syntax")]["rule_runs"] == ["a"] and by[(9, "union-syntax")]["consensus"] is False
    # A 3.8 floor allows f-strings (3.6) but not the | union (3.10).
    assert by[(3, "fstring")]["allowed_at_pin"] is True and union["allowed_at_pin"] is False
    assert union["introduced_in"] == "3.10"
    unknown = span_rows("o/r", "abc123", "pkg/m.py", matches, meta, covering, introduced, floor=None)
    assert {r["allowed_at_pin"] for r in unknown} == {None}
    # The id is stable: the same span, idiom and form always get the same one.
    again = span_rows("o/r", "abc123", "pkg/m.py", list(reversed(matches)), meta, covering, introduced, 3008)
    assert sorted(r["instance_id"] for r in rows) == sorted(r["instance_id"] for r in again)


def test_a_rules_form_is_read_against_the_catalogue_not_a_default():
    # The profile reads a rule's form from modern_from and legacy_from against the release
    # that introduced its idiom (profile/run.py). Optional[X] is union-syntax's old form.
    from sim_miner.profile.timeline import RuleMeta

    by_run = {"kimi": {"pep604-optional": RuleMeta("union-syntax", "604", 3005, 3010, "old"),
                       "pep604-pipe": RuleMeta("union-syntax", "604", 3010, None, "new")},
              "glm": {"odd": RuleMeta("type-alias", 613, None, None, "other")}}
    assert rule_forms(by_run) == {"kimi/pep604-optional": ("union-syntax", 604, "legacy"),
                                  "kimi/pep604-pipe": ("union-syntax", 604, "modern"),
                                  "glm/odd": ("type-alias", 613, "other")}


def test_the_split_is_by_repository_within_each_band_and_does_not_depend_on_order():
    repos = [{"repo": "o/r%03d" % i, "band": "500..999" if i < 100 else ">=10000"} for i in range(140)]
    a = assign_splits(repos, seed=53, fractions=(0.7, 0.15, 0.15))
    b = assign_splits(list(reversed(repos)), seed=53, fractions=(0.7, 0.15, 0.15))
    assert a == b and set(a) == {r["repo"] for r in repos}
    for band, n in (("500..999", 100), (">=10000", 40)):
        got = [a[r["repo"]] for r in repos if r["band"] == band]
        assert got.count("train") == round(0.7 * n) and got.count("validation") == round(0.15 * n)
        assert got.count("test") == n - round(0.7 * n) - round(0.15 * n)
    assert assign_splits(repos, seed=54, fractions=(0.7, 0.15, 0.15)) != a


def test_repository_rows_carry_their_band_and_split_in_the_shared_vocabulary():
    raw = [{"full_name": "o/r%d" % i, "repo_url": "https://github.com/o/r%d" % i, "commit_sha": "c%d" % i,
            "snapshot_date": "2026-10-21T18:38:31+00:00", "stars": 600 + 5000 * i, "first_commit_date": "2020-01-01",
            "floor_last": "3.9", "py_files_at_head": 40, "committers_per_project": 3, "license": "MIT"}
           for i in range(4)]
    rows = repository_rows(raw)
    assert all(list(r) == _names("repositories") for r in rows)
    assert [r["band"] for r in rows] == ["500..999", "2500..9999", ">=10000", ">=10000"]
    assert {r["split"] for r in rows} <= {"train", "validation", "test"} and rows[0]["repo"] == "o/r0"


def _write(root, source, version, manifest, files):
    d = root / source / version
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps(dict(manifest, version=version)), encoding="utf-8")


def _catalogue(root):
    (root / "idioms").mkdir()
    (root / "idioms" / "static.json").write_text(json.dumps([
        {"idiom_id": "fstring", "pep": 498, "title": "Literal String Interpolation", "bucket": "strings",
         "introduced_in": "3.6", "modern": "f", "legacy": "%", "superseded_by": None, "notes": ""}]), encoding="utf-8")
    (root / "idioms" / "dynamic.json").write_text("[]", encoding="utf-8")


def test_curated_examples_appear_once_with_every_version_and_pyupgrade_rewrites_are_linked(tmp_path):
    _catalogue(tmp_path)
    docs = {"source": "https://github.com/python/cpython (Doc/)", "idioms": {"fstring": {"pep": 498, "examples": [
        {"file": "fstring/modern_01.py", "kind": "modern", "source": "pep-0498.txt:40", "runs": True,
         "repaired": False, "note": "an f-string"},
        {"file": "fstring/legacy_01.py", "kind": "legacy", "source": "pep-0498.txt:9", "runs": True,
         "repaired": False, "note": "percent formatting"}]}}}
    for v in ("3.6", "3.7"):
        _write(tmp_path, "pydocs", v, docs, {"fstring/modern_01.py": "f'{x}'\n", "fstring/legacy_01.py": "'%s' % x\n"})
    up = {"source": "https://github.com/asottile/pyupgrade", "commit": "9c75025", "idioms": {"fstring": [
        {"file": "fstring/legacy_01.py", "kind": "legacy", "test": "t.py::a", "tested_at": "3.6", "extended": False},
        {"file": "fstring/modern_01.py", "kind": "modern", "test": "t.py::a", "tested_at": "3.6", "extended": False},
        {"file": "fstring/unchanged_01.py", "kind": "unchanged", "test": "t.py::b", "tested_at": "3.6",
         "extended": False}]}}
    _write(tmp_path, "pyupgrade_tests", "3.6", up, {"fstring/legacy_01.py": "'{}'.format(x)\n",
                                                   "fstring/modern_01.py": "f'{x}'\n",
                                                   "fstring/unchanged_01.py": "'{}'.format(*a)\n"})
    rows = curated_rows(tmp_path)
    train, val = rows["train"], rows["validation"]
    assert all(list(r) == _names("curated") for r in train + val)
    assert len(train) == 2 and {r["python_versions"] == ["3.6", "3.7"] for r in train} == {True}
    pep = next(r for r in train if r["form"] == "modern")
    assert pep["license"] == "public domain or CC0-1.0" and pep["origin"] == "pep-0498.txt:40"
    assert pep["introduced_in"] == "3.6" and pep["pep"] == 498 and pep["code"] == "f'{x}'\n"
    legacy = next(r for r in val if r["form"] == "legacy")
    modern = next(r for r in val if r["form"] == "modern")
    unchanged = next(r for r in val if r["form"] == "unchanged")
    # A legacy case names the example pyupgrade rewrites it to; two cases may share one.
    assert legacy["rewrites_to"] == modern["example_id"]
    assert modern["rewrites_to"] is None and unchanged["rewrites_to"] is None
    assert legacy["license"] == "MIT" and legacy["upstream"] == "https://github.com/asottile/pyupgrade@9c75025"
    assert legacy["tool_target_version"] == "3.6" and legacy["source"] == "pyupgrade"
    assert len({r["example_id"] for r in train + val}) == len(train + val)


def test_the_catalogue_has_every_column_and_marks_static_or_dynamic(tmp_path):
    (tmp_path / "static.json").write_text(json.dumps([{"idiom_id": "a", "pep": 1, "introduced_in": "3.6"}]),
                                          encoding="utf-8")
    (tmp_path / "dynamic.json").write_text(json.dumps([{"idiom_id": "b", "pep": 2, "introduced_in": "3.8",
                                                        "extra_peps": [3]}]), encoding="utf-8")
    rows = idiom_rows(tmp_path)
    assert all(list(r) == _names("idioms") for r in rows)
    assert [(r["idiom_id"], r["kind"], r["extra_peps"]) for r in rows] == [("a", "static", []), ("b", "dynamic", [3])]


def test_the_card_fills_every_count_and_field_table_and_keeps_the_hub_id_for_push():
    counts = {"idioms": 53, "curated/train": 931, "curated/validation": 846, "repositories": 188,
              "wild/train": 1200, "wild/validation": 300, "wild/test": 310,
              "wild_consensus/train": 600, "wild_consensus/validation": 150, "wild_consensus/test": 155,
              "repositories_by_split": {"train": 131, "validation": 28, "test": 29},
              "curated_by_source": {"train": {"pydocs": 931}, "validation": {"cpython": 220, "ruff": 140}}}
    text = card(counts)
    assert "{" not in text and "}" not in text
    assert "| 1,200 |" in text and "131, 28 and 29 repositories" in text and "220 from cpython" in text
    assert 'load_dataset("REPO_ID", "curated")' in text
    for config in FIELDS:
        for name, _, _ in FIELDS[config]:
            assert "| `%s` |" % name in text


def test_parquet_keeps_every_type_and_refuses_a_row_with_other_columns(tmp_path):
    pq = pytest.importorskip("pyarrow.parquet")
    from sim_miner.benchmark.publish import write_parquet

    meta = {"a/r1": ("fstring", 498, "modern")}
    rows = span_rows("o/r", "abc", "m.py", [("a/r1", 1, 2)], meta, {("fstring", "modern"): {"a"}},
                     {"fstring": "3.6"}, None)
    assert write_parquet(tmp_path / "w.parquet", "wild", rows) == 1
    table = pq.read_table(tmp_path / "w.parquet")
    assert table.schema.names == _names("wild")
    assert str(table.schema.field("rule_runs").type) == "list<element: string>"
    assert table.to_pylist() == rows
    with pytest.raises(ValueError):
        write_parquet(tmp_path / "x.parquet", "wild", [{**rows[0], "extra": 1}])
