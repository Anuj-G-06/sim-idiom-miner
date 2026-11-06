"""What evaluate.py counts: modern recall, legacy recall and precision, and lookalikes."""

from sim_miner.idiombench.evaluate import evaluate, load_rules, main, score
from sim_miner.schemas.idiombench import Example, Manifest

WALRUS = "id: walrus\nlanguage: python\nmetadata:\n  idiom_id: walrus\n  pep: '572'\n  modern_from: '3.8'\nrule: {kind: named_expression}\n"
ASSIGN = ("id: assign\nlanguage: python\nmetadata:\n  idiom_id: walrus\n  pep: '572'\n  modern_from: '3.0'\n"
          "  legacy_from: '3.8'\nrule: {kind: assignment}\n")


def ex(form, n, code, source):
    return Example(cut="val", version="3.10", idiom_id="walrus", pep="572", introduced_in="3.8", form=form,
                   file=f"walrus/{form}_{n:02d}.py", code=code, source=source, origin="t", origin_revision="r",
                   license="MIT")


CUT = Manifest(cut="val", version="3.10", examples=[
    ex("modern", 1, "if (n := f()):\n    pass\n", "ruff_tests"),  # found
    ex("modern", 2, "print(1)\n", "typing_tests"),  # missed
    ex("modern", 3, "if (n := f()):\n    pass\n", "pyupgrade_tests"),  # not counted for modern recall
    ex("legacy", 1, "n = f()\nif n:\n    pass\n", "pyupgrade_tests"),  # found by the legacy rule
    ex("legacy", 2, "print(1)\n", "pyupgrade_tests"),  # missed
    ex("unchanged", 1, "x = 1\n", "pyupgrade_tests"),  # a false alarm of the legacy rule
    ex("unchanged", 2, "walrus = 1\n", "ruff_tests"),  # a ruff lookalike, outside the legacy pool
])


def rules(tmp_path):
    folder = tmp_path / "run" / "3.10"
    folder.mkdir(parents=True)
    (folder / "walrus.yml").write_text(WALRUS)
    (folder / "assign.yml").write_text(ASSIGN)
    return tmp_path / "run"


def test_the_metrics_count_what_the_docstring_says(tmp_path):
    s = score(CUT, load_rules(rules(tmp_path) / "3.10"))
    assert s["modern"] == [1, 2]  # pyupgrade's modern case is left out
    # the legacy pool is pyupgrade's walrus cases (ruff has none): legacy_01 found, legacy_02
    # missed, unchanged_01 a false alarm; modern_03 has no plain assignment, so it is not flagged
    assert s["legacy"] == [1, 1, 2]
    assert s["lookalikes"] == [0, 2]  # neither unchanged case has a named expression


def test_evaluate_reads_a_cut_folder_and_a_run(tmp_path, capsys):
    run = rules(tmp_path)
    folder = tmp_path / "IdiomBench" / "Python" / "val" / "3.10"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(CUT.model_dump_json())
    scores = evaluate("val", [run], ["3.10"], root=tmp_path / "IdiomBench")
    assert scores == {"run": {"3.10": score(CUT, load_rules(run / "3.10"))}}
    main(["--cut", "val", "--rules", str(run), "--python", "3.10", "--root", str(tmp_path / "IdiomBench")])
    assert "modern 1/2" in capsys.readouterr().out
