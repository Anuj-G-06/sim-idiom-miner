"""Stage 3 of the criterion: rank survivors, cut to the corpus.

Every term here must be a DENOMINATOR term - it may depend on whether a repo
gives an idiom a chance to appear, never on whether it did.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.score import percentile_rank


def test_percentile_rank_puts_the_smallest_value_at_zero_and_largest_at_one():
    assert percentile_rank([10, 20, 30, 40, 50]) == [0.0, 0.25, 0.5, 0.75, 1.0]


def test_equal_values_get_equal_rank():
    # Real corpora are full of ties - many repos share a py_files count or a
    # star count. Breaking a tie by list position would make the ranking depend
    # on the order the API happened to return.
    assert percentile_rank([10, 20, 20, 30]) == [0.0, 0.5, 0.5, 1.0]


def test_a_single_repo_ranks_at_the_top_rather_than_dividing_by_zero():
    assert percentile_rank([42]) == [1.0]


def test_no_repos_is_not_an_error():
    assert percentile_rank([]) == []


from sim_miner.corpus.score import target_band


def test_target_band_peaks_at_the_median():
    # pydantic is ~35x the size of requests. Under a monotonic size term the
    # corpus average would be pydantic's number wearing a trenchcoat, so size
    # scores toward the MIDDLE of the distribution, not the top.
    assert target_band(0.5) == 1.0


def test_target_band_falls_to_zero_at_both_tails():
    assert target_band(0.0) == 0.0
    assert target_band(1.0) == 0.0


def test_target_band_is_symmetric_either_side_of_the_median():
    assert target_band(0.25) == target_band(0.75)
