"""Stage 7 — deduplicate before anything is counted or ranked.

70% of files on GitHub are clones (DejaVu, OOPSLA 2017), and the rate varies
enormously by language: 6% distinct in JavaScript against 60% in Java. No
Python figure exists, which is why ours gets measured and published.

This is the stage that fails silently: a duplicated corpus produces a
perfectly plausible table.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from miner.dedup import exact_groups, jaccard, minhash, near_duplicate_pairs, dedup_report

A = "def add(a, b):\n    return a + b\n"
B = "def add(x, y):\n    return x + y\n"          # same shape, renamed
C = "class Parser:\n    def parse(self, text):\n        return text.split()\n"


def _row(name, path, content, tokens=40):
    import hashlib
    return {"full_name": name, "file_path": path, "content": content,
            "content_sha256": hashlib.sha256(content.encode()).hexdigest(),
            "identifier_literal_tokens": tokens}


def test_identical_content_groups_even_across_different_repos():
    rows = [_row("o/one", "a.py", A), _row("o/two", "vendor/a.py", A), _row("o/one", "b.py", C)]
    groups = exact_groups(rows)
    assert len(groups) == 1
    assert {r["full_name"] for r in groups[0]} == {"o/one", "o/two"}


def test_jaccard_is_one_for_identical_token_sets_and_zero_for_disjoint():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert jaccard({"a"}, {"b"}) == 0.0


A_REFORMATTED = "def add(a, b):\n\n    # sum them\n    return a + b\n"


def test_minhash_catches_the_same_code_reformatted_or_recommented():
    sa, sr, sc = minhash(A), minhash(A_REFORMATTED), minhash(C)
    agree_reformatted = sum(1 for x, y in zip(sa, sr) if x == y)
    agree_different = sum(1 for x, y in zip(sa, sc) if x == y)
    assert agree_reformatted > agree_different


def test_token_shingles_do_NOT_catch_renamed_identifiers():
    # A and B are the same function with every identifier renamed. They share
    # no 5-token shingle, so token-level MinHash scores them 0. This is a real
    # limitation of the method, recorded rather than papered over: we catch
    # reformatting and comment edits, not type-2 clones. Catching those needs
    # identifier-normalised comparison (Allamanis' 0.8-on-identifiers variant).
    assert jaccard(__import__("miner.dedup", fromlist=["shingles"]).shingles(A),
                   __import__("miner.dedup", fromlist=["shingles"]).shingles(B)) == 0.0


def test_tiny_files_are_excluded_before_comparison():
    # Allamanis excludes files under 20 identifier+literal tokens, so trivial
    # files cannot look like duplicates of one another.
    rows = [_row("o/a", "x.py", "x = 1\n", tokens=2),
            _row("o/b", "y.py", "y = 1\n", tokens=2)]
    assert near_duplicate_pairs(rows, min_tokens=20) == []


def test_the_report_states_the_rate_rather_than_just_removing_rows():
    rows = [_row("o/one", "a.py", A), _row("o/two", "a.py", A), _row("o/one", "c.py", C)]
    rep = dedup_report(rows)
    assert rep["total"] == 3
    assert rep["exact_duplicate_rows"] == 1      # one of the two A's is a copy
    assert 0.0 < rep["duplicate_rate"] < 1.0


from miner.dedup import dedup_file_rows


def test_chain_entries_of_one_file_are_not_duplicates_of_each_other():
    # files.jsonl is one row per (file, commit). The same file at five commits
    # is five rows with identical content, which naive dedup scores as 80%
    # duplication. Dedup must compare DISTINCT FILES, then propagate the
    # verdict to that file's whole chain.
    rows = [{"full_name": "o/a", "file_path": "x.py", "commit_sha": s,
             "content_sha256": "same", "identifier_literal_tokens": 50}
            for s in ("c1", "c2", "c3", "c4", "c5")]
    rep = dedup_file_rows(rows)
    assert rep["distinct_files"] == 1
    assert rep["exact_duplicate_files"] == 0
    assert rep["duplicate_rate"] == 0.0
    assert not any(rows[i]["is_duplicate"] for i in range(len(rows)))


def test_the_same_content_in_two_different_files_is_a_duplicate():
    rows = [{"full_name": "o/a", "file_path": "x.py", "commit_sha": "c1",
             "content_sha256": "same", "identifier_literal_tokens": 50},
            {"full_name": "o/b", "file_path": "vendor/x.py", "commit_sha": "c9",
             "content_sha256": "same", "identifier_literal_tokens": 50}]
    rep = dedup_file_rows(rows)
    assert rep["distinct_files"] == 1
    assert rep["exact_duplicate_files"] == 1
    assert sum(r["is_duplicate"] for r in rows) == 1       # one kept, one marked


def test_marking_propagates_to_every_chain_entry_of_a_duplicated_file():
    rows = ([{"full_name": "o/a", "file_path": "x.py", "commit_sha": s,
              "content_sha256": "same", "identifier_literal_tokens": 50}
             for s in ("c1", "c2")]
            + [{"full_name": "o/b", "file_path": "x.py", "commit_sha": s,
                "content_sha256": "same", "identifier_literal_tokens": 50}
               for s in ("d1", "d2")])
    dedup_file_rows(rows)
    marked = {r["full_name"] for r in rows if r["is_duplicate"]}
    assert len(marked) == 1                                 # a whole repo's chain
    assert sum(r["is_duplicate"] for r in rows) == 2        # both its entries
