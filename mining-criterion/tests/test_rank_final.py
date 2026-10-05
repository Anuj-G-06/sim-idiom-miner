"""Stage 8 — the real ranking, over the file table, after dedup.

Not the API metadata the prefilter saw. These are measured properties of the
code: how much of it there is, how much survives deduplication, whether it
parses. Every term is still denominator-safe -- none can see whether an idiom
is present.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from miner.rank_final import FINAL_TERMS, repo_profiles, rank_repos


def _f(name, path, sloc=100, comments=10, ast=400, parses=True, dup=False, test=False):
    return {"full_name": name, "file_path": path, "sloc": sloc,
            "comment_lines": comments, "ast_nodes": ast, "parses": parses,
            "is_duplicate": dup, "is_test": test, "is_vendored": False,
            "is_generated": False}


def test_a_profile_aggregates_the_file_rows_of_one_repo():
    rows = [_f("o/a", "x.py"), _f("o/a", "y.py", sloc=50), _f("o/b", "z.py")]
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 2
    assert p["o/a"]["sloc_total"] == 150
    assert p["o/b"]["files"] == 1


def test_duplicate_rows_do_not_inflate_a_repo_s_size():
    # The whole reason dedup runs before ranking. A repo padded with vendored
    # copies must not out-rank one with the same amount of original code.
    rows = [_f("o/a", "x.py"), _f("o/a", "vendor/x.py", dup=True)]
    p = repo_profiles(rows)
    assert p["o/a"]["distinct_files"] == 1
    assert p["o/a"]["sloc_distinct"] == 100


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
    assert p["o/a"]["distinct_files"] == 1


def test_two_real_files_still_both_count():
    rows = [_f("o/a", "x.py", sloc=100), _f("o/a", "y.py", sloc=40)]
    for i, r in enumerate(rows):
        r["commit_sha"] = "c%d" % i
    p = repo_profiles(rows)
    assert p["o/a"]["files"] == 2 and p["o/a"]["sloc_total"] == 140
