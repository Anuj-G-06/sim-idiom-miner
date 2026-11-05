"""Run 2's draw (docs/10-run-2.md): the parts that decide who is drawn, tested without the network."""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.scripts.run2_select import (band_of, chance, gate_is_off, general_draws, inclusion, latest,
                                           newer_read, strict_floor)


def test_the_general_draw_is_one_fraction_of_every_band():
    # Proportional to band size, so every repository has the same chance of
    # being drawn; the fraction is set by the expected number passing the gates.
    sizes = {"a": 10_000, "b": 1_000}
    rates = {"a": 0.25, "b": 0.5}
    f, draws = general_draws(sizes, rates, target=300)
    assert abs(f - 300 / (10_000 * 0.25 + 1_000 * 0.5)) < 1e-12
    assert draws == {"a": round(f * 10_000), "b": round(f * 1_000)}
    assert abs(draws["a"] / sizes["a"] - draws["b"] / sizes["b"]) < 1e-3


def test_a_newer_floor_repository_adds_the_chance_of_being_read_later():
    # Drawn in the general sample with D/N; otherwise read in the pooled
    # remainder with k/R, the share of the remainder read before stopping.
    assert inclusion(drawn=90, size=1_000, read=0, remainder=9_000) == 0.09
    p = inclusion(drawn=90, size=1_000, read=900, remainder=9_000)
    assert abs(p - (0.09 + 0.91 * 0.1)) < 1e-12


def test_the_screen_reads_only_strict_declarations_with_measures_precedence():
    texts = {
        "pyproject.toml": '[project]\nrequires-python = ">=3.12"\n',
        "setup.py": 'setup(python_requires=">=3.8")\n',
    }
    assert strict_floor(texts) == (3012, "pyproject.toml")
    # Classifiers alone are a hint, not a strict declaration.
    labels = {"setup.py": 'classifiers=["Programming Language :: Python :: 3.13"]\n'}
    assert strict_floor(labels) == (None, None)
    poetry = {"pyproject.toml": '[tool.poetry.dependencies]\npython = "^3.13"\n'}
    assert strict_floor(poetry) == (3013, "pyproject.toml")
    assert strict_floor({}) == (None, None)


def test_star_bands_match_run_1():
    assert [band_of(s) for s in (500, 999, 1000, 2499, 2500, 9999, 10000)] == [
        "500..999", "500..999", "1000..2499", "1000..2499", "2500..9999", "2500..9999", ">=10000"]


def test_a_draw_is_gated_again_only_if_the_gate_it_failed_is_now_off():
    # The file minimum went off on 4 November 2026; a repository that failed
    # it is gated again, one that failed a gate still in force is not.
    cfg = {"min_py_files": None, "min_committers": 2, "require_packaging_manifest": True}
    assert gate_is_off("min_py_files", cfg)
    assert not gate_is_off("min_committers", cfg)
    assert not gate_is_off("require_packaging_manifest", cfg)
    assert not gate_is_off("min_py_files", dict(cfg, min_py_files=30))
    # Verdicts that are not gates are never re-gated.
    for verdict in ("passed", "unreachable", "floor below 3.12"):
        assert not gate_is_off(verdict, cfg)


def test_the_last_record_of_a_repository_is_its_verdict():
    log = [{"full_name": "a/x", "verdict": "min_py_files"}, {"full_name": "b/y", "verdict": "passed"},
           {"full_name": "a/x", "verdict": "passed", "verdict_before": "min_py_files"}]
    assert [d["verdict"] for d in latest(log)] == ["passed", "passed"]
    assert latest(log)[0]["verdict_before"] == "min_py_files"


def test_the_newer_floor_sample_keeps_everything_read_before_the_stop():
    # The user kept every repository read (4 November 2026), so the share
    # read is fixed by the last position read, not by a count of passes.
    log = [{"sample": "newer floor", "position": p} for p in (0, 1, 5, 9_256)] + [
        {"sample": "general", "position": 20_000}]
    assert newer_read(log) == 9_257
    assert newer_read([]) == 0


def test_a_repositorys_chance_depends_on_its_floor_not_on_the_path_that_found_it():
    # A general-sample repository declaring 3.12 or later could also have been
    # found by the newer-floor reading, so it carries both chances.
    kw = dict(drawn=90, size=1_000, read=900, remainder=9_000)
    both = 0.09 + 0.91 * 0.1
    assert abs(chance(floor_at_head=3012, **kw) - both) < 1e-12
    assert abs(chance(floor_at_head=3013, **kw) - both) < 1e-12
    assert chance(floor_at_head=3011, **kw) == 0.09
    assert chance(floor_at_head=None, **kw) == 0.09
