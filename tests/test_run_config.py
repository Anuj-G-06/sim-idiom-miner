"""Every tunable lives in config.yaml, with a reason beside it.

Thresholds were scattered across module constants and argparse defaults,
which meant tuning one required editing Python and nobody could see the
set of them at once. Several turned out to be values nobody chose -- a
per-file history cap of 20, a parse-failure threshold that never fired --
and they survived precisely because they were invisible.

Precedence: CLI flag > config.yaml > built-in default. A published result
can then name the config that produced it.
"""
import sys, pathlib, textwrap

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.runconfig import DEFAULTS, load_config, merge


def test_the_shipped_config_parses():
    cfg = load_config(ROOT / "config.yaml")
    assert cfg["gates"]["min_py_files"] == 30
    assert cfg["gates"]["min_committers"] == 2
    assert cfg["frame"]["star_bands"][0][0] == 500


def test_a_missing_config_falls_back_to_defaults():
    cfg = load_config(ROOT / "does-not-exist.yaml")
    assert cfg == DEFAULTS


def test_a_partial_config_keeps_the_defaults_it_does_not_mention(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("gates:\n  min_stars: 1000\n", encoding="utf-8")
    cfg = load_config(p)
    assert cfg["gates"]["min_stars"] == 1000              # overridden
    assert cfg["gates"]["min_py_files"] == DEFAULTS["gates"]["min_py_files"]


def test_a_cli_value_beats_the_config_file():
    cfg = merge(DEFAULTS, {"gates": {"min_stars": 250}})
    assert cfg["gates"]["min_stars"] == 250


def test_none_from_a_cli_flag_does_not_clobber_the_config():
    # argparse hands None for a flag the user did not pass. That must mean
    # "no opinion", not "set it to nothing".
    cfg = merge({"gates": {"min_stars": 500}}, {"gates": {"min_stars": None}})
    assert cfg["gates"]["min_stars"] == 500


def test_the_three_knobs_asked_for_are_tunable():
    # min files and min contributors are gates; the star floor is the
    # bottom of the first frame band, since the frame query is where stars
    # are actually filtered.
    for key in ("min_py_files", "min_committers"):
        assert key in DEFAULTS["gates"], key
    assert DEFAULTS["frame"]["star_bands"][0][0] == 500


def test_license_and_notebook_gates_default_OFF():
    # require_license removed 61 of 440 repositories for a reason the
    # reference design invalidated: the benchmark ships no source, so no
    # mined licence propagates. The licence is still recorded per repo.
    assert DEFAULTS["gates"]["require_license"] is False
    assert DEFAULTS["gates"]["max_notebook_share"] is None


def test_archived_repositories_are_kept_by_default():
    # An archived project still contains code that was written. Dropping
    # them biases toward currently-active projects, which is backwards for
    # a historical study.
    assert DEFAULTS["gates"]["exclude_archived"] is False


def test_the_frame_samples_randomly_within_a_band_by_default():
    # Taking the most-starred N of a band biases toward older repositories,
    # whose conservative interpreter floors hide recent PEPs.
    assert DEFAULTS["frame"]["sample"] == "random"
    assert DEFAULTS["frame"]["seed"] is not None


def test_star_bands_exist_because_of_the_api_cap_not_a_preference():
    # GitHub returns at most 1,000 results for any one query against 23,008
    # matching repositories, so the star range has to be partitioned.
    bands = DEFAULTS["frame"]["star_bands"]
    assert len(bands) >= 2
    assert bands[0][0] == 500
    assert bands[-1][1] is None                 # open-ended top band


def test_no_parse_failure_threshold_survives():
    # It never fired -- worst repo was 0.0185 against 0.10 -- and the one
    # thing it could do was drop a repo for containing Python 2 in its
    # early history, which is the era the study cares about.
    import inspect
    from sim_miner.corpus import rank
    assert "MAX_PARSE_FAILURE_RATE" not in inspect.getsource(rank)
    assert "max_parse_failure" not in str(DEFAULTS)


def test_every_default_appears_in_the_shipped_config():
    # So the file is the readable record of what is tunable, not a subset.
    shipped = load_config(ROOT / "config.yaml")
    def keys(d, p=""):
        for k, v in d.items():
            yield p + k
            if isinstance(v, dict):
                yield from keys(v, p + k + ".")
    assert set(keys(DEFAULTS)) <= set(keys(shipped))
