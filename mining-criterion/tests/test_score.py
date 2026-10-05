"""Stage 3 of the criterion: rank survivors, cut to the corpus.

Every term here must be a DENOMINATOR term - it may depend on whether a repo
gives an idiom a chance to appear, never on whether it did.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from miner.score import percentile_rank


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


from miner.score import target_band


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


import datetime as dt
from miner.score import RepoMetrics, score_repos, TERMS


def _repo(name, stars=1000, commits=500, committers=20, py_files=200,
          first="2018-01-01", last="2026-01-01"):
    return RepoMetrics(full_name=name, stars=stars, commits_total=commits,
                       committers_total=committers, py_files_total=py_files,
                       first_commit=dt.date.fromisoformat(first),
                       last_commit=dt.date.fromisoformat(last))


def test_more_stars_ranks_higher_when_all_else_is_equal():
    ranked = score_repos([_repo("quiet", stars=600), _repo("famous", stars=90000)])
    assert [r.full_name for r in ranked] == ["famous", "quiet"]


def test_total_is_the_mean_of_the_five_subscores():
    ranked = score_repos([_repo("a", stars=600), _repo("b", stars=90000)])
    for r in ranked:
        assert len(r.subscores) == 5
        assert r.total == sum(r.subscores.values()) / 5


def test_every_term_is_a_denominator_term():
    # Standing rule 3, enforced mechanically rather than by comment. A term that
    # could see whether an idiom is PRESENT would guarantee our own result.
    forbidden = {"idiom", "adoption", "modern", "legacy", "coverage", "typed", "annotated"}
    for name in TERMS:
        assert not any(f in name.lower() for f in forbidden), name
    for field in RepoMetrics.__dataclass_fields__:
        assert not any(f in field.lower() for f in forbidden), field
