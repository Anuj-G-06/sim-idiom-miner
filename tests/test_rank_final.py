"""Stage 5 — the real ranking, over the file table.

Not the API metadata the prefilter saw. These are measured properties of the
code: how much of it there is, how structured it is, whether it parses. Every
term is still denominator-safe -- none can see whether an idiom is present.

No term depends on deduplication. Judging two files "the same" needs AST-level
comparison and belongs to the matching layer; what layer 1 can honestly say is
where a file sits, which is what `is_vendored` and `is_generated` record.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.rank_final import (FINAL_TERMS, exclude_unparseable,
                              repo_profiles, rank_repos)


def _f(name, path, sloc=100, comments=10, ast=400, parses=True,
       vendored=False, test=False):
    return {"full_name": name, "file_path": path, "sloc": sloc,
            "comment_lines": comments, "ast_nodes": ast, "parses": parses,
            "is_test": test, "is_vendored": vendored, "is_generated": False}


def test_a_profile_aggregates_the_file_rows_of_one_repo():
    rows = [_f("o/a", "x.py"), _f("o/a", "y.py", sloc=50), _f("o/b", "z.py")]
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 2
    assert p["o/a"]["sloc_total"] == 150
    assert p["o/b"]["files"] == 1


def test_vendored_copies_do_not_inflate_the_volume_a_repo_is_ranked_on():
    # A repo padded with a vendored copy of someone else's library must not
    # out-rank one holding the same amount of its own code. Layer 1 decides
    # this by PATH, which it can see; not by comparing content, which needs
    # AST-level judgement and belongs to the matching layer.
    rows = [_f("o/a", "x.py"), _f("o/a", "vendor/six.py", vendored=True)]
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 2            # both are real files
    assert p["o/a"]["sloc_total"] == 200     # and both are real lines
    assert p["o/a"]["excluded_files"] == 1
    assert p["o/a"]["sloc_original"] == 100  # but only one is this repo's work


def test_parse_failures_are_surfaced_as_a_rate():
    rows = [_f("o/a", "x.py"), _f("o/a", "y.py", parses=False)]
    assert repo_profiles(rows)["o/a"]["parse_failure_rate"] == 0.5


def test_ranking_returns_every_repo_scored_and_sorted():
    rows = ([_f("o/big", "f%d.py" % i) for i in range(20)]
            + [_f("o/small", "g.py")])
    ranked = rank_repos(rows)
    assert {r.full_name for r in ranked} == {"o/big", "o/small"}
    assert ranked == sorted(ranked, key=lambda r: -r.total)
    assert set(ranked[0].subscores) == set(FINAL_TERMS)


def test_no_term_can_see_whether_an_idiom_is_present():
    forbidden = {"idiom", "adoption", "modern", "legacy", "coverage", "pep"}
    for t in FINAL_TERMS:
        assert not any(f in t.lower() for f in forbidden), t


def test_a_file_appearing_at_many_commits_is_counted_once():
    # files.jsonl is one row per (file, commit). Summing sloc over rows
    # multiplies a repo's size by its commit depth, so the repos with the
    # longest histories -- the ones a temporal study most wants -- would score
    # highest for the wrong reason.
    rows = [_f("o/a", "x.py", sloc=100) for _ in range(5)]     # same file, 5 commits
    for i, r in enumerate(rows):
        r["commit_sha"] = "c%d" % i
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 1
    assert p["o/a"]["sloc_total"] == 100


def test_two_real_files_still_both_count():
    rows = [_f("o/a", "x.py", sloc=100), _f("o/a", "y.py", sloc=40)]
    for i, r in enumerate(rows):
        r["commit_sha"] = "c%d" % i
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 2 and p["o/a"]["sloc_total"] == 140


def test_no_profile_field_claims_a_duplicate_judgement():
    # Layer 1 emits content_sha256 and stops there. A field called
    # duplicate_rate would assert an equivalence it never actually tested.
    p = repo_profiles([_f("o/a", "x.py")])["o/a"]
    assert not [k for k in p if "duplicate" in k or "distinct" in k], sorted(p)


def test_health_is_not_a_ranking_term():
    # The 5 Oct 2026 audit: 16,148 of 16,151 rows parsed, so 18 of 20 repos
    # tied at a parse-failure rate of exactly 0 and shared one percentile.
    # For 90% of the pool the term contributed a CONSTANT, which is not a
    # ranking -- it diluted the three terms that do discriminate by 25%.
    assert "health" not in FINAL_TERMS


def test_parse_failure_rate_is_still_measured_and_reported():
    # Dropping the ranking term must not drop the measurement. It is the
    # evidence for the guard, and a repo that will not parse is invisible to
    # every AST count downstream.
    rows = [_f("o/a", "x.py"), _f("o/a", "y.py", parses=False)]
    assert repo_profiles(rows)["o/a"]["parse_failure_rate"] == 0.5


def test_unparseable_repos_are_excluded_as_a_guard_not_ranked_down():
    rows = ([_f("o/good", "a.py"), _f("o/good", "b.py")]
            + [_f("o/broken", "c.py", parses=False), _f("o/broken", "d.py", parses=False)])
    kept, dropped = exclude_unparseable(rows, max_rate=0.10)
    assert {r["full_name"] for r in kept} == {"o/good"}
    assert dropped == {"o/broken": 1.0}


def test_the_guard_keeps_a_repo_with_a_few_stray_python_2_files():
    rows = [_f("o/a", "f%d.py" % i) for i in range(99)] + [_f("o/a", "old.py", parses=False)]
    kept, dropped = exclude_unparseable(rows, max_rate=0.10)
    assert len(kept) == 100 and dropped == {}
