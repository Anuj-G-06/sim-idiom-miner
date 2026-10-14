"""Selecting the corpus FOR the question being asked.

Until now the pipeline chose repositories by stars, file count, committers
and licence, and never looked at which PEPs were being studied. Ask about
PEP 695 (Python 3.12) and you could get a corpus of repositories pinned to
3.8: a perfectly good corpus that cannot answer the question, and the
emptiness would read as "no adoption" rather than "no opportunity".

The filter is a DENOMINATOR filter, which is why it is allowed. It asks
whether a repository's declared floor ever reaches the version the selected
idioms need -- whether the idiom had a chance to appear -- never whether it
did appear. A numerator filter here would guarantee the study's own result.

Default is no filter: pass no --peps and every gated repository survives.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.pep_filter import reachable_floor, select_for_peps


def _repo(name, chain_keys):
    return {
        "full_name": name,
        "floor_chain": [{"version": "x", "key": k} for k in chain_keys],
        "floor_last_key": chain_keys[-1] if chain_keys else None,
    }


REPOS = [
    _repo("o/old", [2007, 3006]),  # never past 3.6
    _repo("o/mid", [3006, 3008, 3010]),  # reaches 3.10
    _repo("o/new", [3010, 3012]),  # reaches 3.12
    _repo("o/none", []),  # declares nothing
    _repo("o/dropped", [3012, 3009]),  # reached 3.12, then LOWERED to 3.9
]


def test_the_highest_floor_a_repo_ever_declared_is_what_counts():
    # Not the floor at HEAD. optiland really did declare >=3.11 and later
    # lower it to >=3.9; the window where 3.11 idioms were available to it
    # is real and the corpus should keep it.
    assert reachable_floor(_repo("o/dropped", [3012, 3009])) == 3012


def test_a_repo_declaring_nothing_has_no_reachable_floor():
    assert reachable_floor(_repo("o/none", [])) is None


def test_no_peps_selected_means_no_filtering():
    kept, dropped = select_for_peps(REPOS, required_key=None)
    assert len(kept) == len(REPOS) and dropped == {}


def test_repos_that_never_reach_the_required_version_are_dropped():
    kept, dropped = select_for_peps(REPOS, required_key=3010)
    assert {r["full_name"] for r in kept} == {"o/mid", "o/new", "o/dropped"}
    assert "o/old" in dropped


def test_a_repo_that_reached_the_version_and_later_lowered_is_kept():
    kept, _ = select_for_peps(REPOS, required_key=3012)
    assert "o/dropped" in {r["full_name"] for r in kept}


def test_a_repo_with_no_declared_floor_is_dropped_but_for_its_own_reason():
    # It is not "too old" -- we simply cannot tell. Reported separately so
    # the funnel does not blame the wrong thing.
    _kept, dropped = select_for_peps(REPOS, required_key=3010)
    assert dropped["o/none"] == "floor_undeclared"
    assert dropped["o/old"] == "floor_never_reaches_3.10"


def test_dropping_is_reported_per_repo_rather_than_as_a_count():
    _kept, dropped = select_for_peps(REPOS, required_key=3012)
    assert set(dropped) == {"o/old", "o/mid", "o/none"}


def test_the_filter_reads_the_floor_chain_and_nothing_else():
    # Standing rule 3, checked against the CODE rather than the prose: the
    # docstring is allowed to discuss idioms, the logic is not allowed to
    # read them. Every dict key this module touches must be floor-related.
    import ast, inspect
    from sim_miner.corpus import pep_filter as pepfilter

    tree = ast.parse(inspect.getsource(pepfilter))
    keys = {
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    # string constants used as lookups, minus the human-readable labels
    looked_up = {
        k
        for k in keys
        if k
        in (
            "floor_chain",
            "key",
            "full_name",
            "floor_last_key",
            "ast_nodes",
            "content",
            "sloc",
            "idiom_count",
            "instances",
        )
    }
    assert looked_up <= {"floor_chain", "key", "full_name", "floor_last_key"}, looked_up
