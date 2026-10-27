"""Drawing a sample of repositories that actually spans a star band.

`config.yaml` has said `frame.sample: random` since the gates were reworked,
and nothing read it. `search_repos` hardcodes `sort=stars&order=desc` and
returns `got[:want]`, so each band contributed its most-starred N. The 2026-10-05
corpus shows the effect exactly: all 31 survivors from the 500-999 band sit
between 988 and 999 stars, and all 26 from 1000-2499 sit between 2445 and 2494.
Four bands, four narrow slices hugging each ceiling.

That matters beyond tidiness. Popularity correlates with age, age correlates
with a conservative `requires-python`, and a conservative floor is exactly what
makes a recent PEP ineligible. Sampling the top of each band therefore
suppresses the idioms the benchmark exists to measure.

One query cannot fix it: GitHub returns at most 1,000 results for any search,
and the 500-999 band holds 11,282 repositories. So the band is split into
sub-ranges small enough to be seen whole, and the sample is drawn across them.
"""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus.sampling import CAP, choose_pages, split_band


# ------------------------------------------------------------------ splitting
def _counts(density):
    """A fake total_count: `density` repositories per star step."""
    def count_of(lo, hi):
        hi = hi if hi is not None else lo + 99
        return (hi - lo + 1) * density
    return count_of


def test_a_band_that_already_fits_is_left_alone():
    # One query sees it whole, so splitting would only cost API calls.
    assert split_band(500, 999, _counts(1)) == [(500, 999, 500)]


def test_a_band_over_the_cap_is_split_until_every_piece_fits():
    pieces = split_band(500, 999, _counts(40))        # 20,000 repositories
    assert len(pieces) > 1
    for lo, hi, n in pieces:
        assert n < CAP, (lo, hi, n)


def test_the_pieces_cover_the_band_exactly_once():
    # A gap silently excludes repositories; an overlap double-counts them and
    # skews the draw toward whatever sits in the seam.
    pieces = split_band(500, 999, _counts(40))
    covered = []
    for lo, hi, _ in pieces:
        covered.extend(range(lo, hi + 1))
    assert sorted(covered) == list(range(500, 1000))


def test_an_open_ended_top_band_still_terminates():
    # ">=10000" has no upper bound to bisect against.
    pieces = split_band(10000, None, _counts(3))
    assert pieces
    assert pieces[-1][1] is None                      # still open at the top


def test_a_single_star_value_denser_than_the_cap_stops_rather_than_recursing():
    # Thousands of repositories can share one star count. The range cannot be
    # split further, so the piece is returned over-cap and the caller sees it.
    pieces = split_band(500, 500, _counts(5000))
    assert pieces == [(500, 500, 5000)]


# ------------------------------------------------------------------- sampling
PIECES = [(500, 599, 900), (600, 699, 800), (700, 799, 400), (800, 999, 200)]


def test_pages_are_drawn_from_more_than_one_piece():
    # The whole point. Every page from one piece reproduces the bias with
    # extra steps.
    pages = choose_pages(PIECES, want=110, seed=1)
    assert len({p[0] for p in pages}) > 1


def test_the_draw_is_deterministic_for_a_seed():
    # A corpus nobody can redraw is a corpus nobody can check.
    assert choose_pages(PIECES, want=110, seed=7) == choose_pages(PIECES, want=110, seed=7)


def test_a_different_seed_draws_differently():
    assert choose_pages(PIECES, want=110, seed=1) != choose_pages(PIECES, want=110, seed=2)


def test_no_page_beyond_the_thousand_result_cap_is_ever_requested():
    # Page 11 returns nothing; asking for it burns a search call and silently
    # shrinks the draw.
    for piece, page in choose_pages([(500, 599, 50000)], want=110, seed=3):
        assert 1 <= page <= CAP // 100


def test_a_page_is_never_requested_twice():
    pages = choose_pages(PIECES, want=110, seed=5)
    assert len(pages) == len(set(pages))


def test_enough_pages_are_drawn_to_fill_the_request():
    # 110 wanted at 100 per page needs at least two, and oversampling leaves
    # room for the gates to reject without starving the band.
    assert len(choose_pages(PIECES, want=110, seed=11)) >= 2


def test_a_piece_is_never_asked_for_more_pages_than_it_holds():
    # An 80-repo piece has exactly one page of results. Asking for its page 2
    # spends a search call and returns nothing.
    small = [(500, 599, 80), (600, 699, 900)]
    for piece, page in choose_pages(small, want=50, seed=4):
        _, _, count = small[piece]
        assert page <= -(-min(count, CAP) // 100), (piece, page, count)


# ------------------------------------------------------------ band notation
def test_a_closed_band_round_trips():
    from sim_miner.corpus.sampling import band_expr, parse_band
    assert parse_band("500..999") == (500, 999)
    assert band_expr(500, 999) == "500..999"


def test_an_open_ended_band_round_trips():
    # ">=10000" has no ceiling, and None must survive the round trip or the
    # top band silently becomes a closed range and loses every repo above it.
    from sim_miner.corpus.sampling import band_expr, parse_band
    assert parse_band(">=10000") == (10000, None)
    assert band_expr(10000, None) == ">=10000"


def test_every_piece_contributes_at_least_one_page():
    # Weighting pages by piece size is unbiased in expectation but leaves
    # coverage to luck: splitting 500-999 yields a dozen or more sub-ranges,
    # and drawing six pages means most star values are never looked at. Since
    # a sub-range IS a star interval, a missed piece is a missed slice of the
    # band, which is the exact failure this module exists to prevent.
    many = [(500 + i * 10, 509 + i * 10, 900) for i in range(14)]
    pages = choose_pages(many, want=110, seed=9)
    assert {p[0] for p in pages} == set(range(len(many)))


def test_coverage_does_not_override_the_cap_or_the_page_count():
    thin = [(500, 509, 40), (510, 519, 900)]      # first piece holds one page
    for piece, page in choose_pages(thin, want=110, seed=2):
        assert page <= -(-min(thin[piece][2], CAP) // 100)
