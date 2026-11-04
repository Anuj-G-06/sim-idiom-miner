"""Run 2's draw (docs/10-run-2.md): the parts that decide who is drawn, tested without the network."""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.scripts.run2_select import band_of, general_draws, inclusion, strict_floor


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
