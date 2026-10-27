"""Reading file contents AT a past commit, in bulk.

Until now every file row carried content read at HEAD. The row knew its own
commit and date, so the floor was resolved correctly, but `loc`, `sloc`,
`ast_nodes` and `content_sha256` all described the file as it is TODAY. For
an evolving benchmark that is the wrong measurement: the whole question is
what the code looked like when the commit was made.

Doing it one `git show` at a time costs 225 ms per read on a blobless clone,
60 minutes for a 20-repo sample, because each missing blob is its own network
round trip. Two changes make it ~0.1 ms:

  1. backfill the blobs once per repo (unset the partial-clone filter, then
     `fetch --refetch`): 3 s and about 20 MB per repo
  2. read them through ONE `git cat-file --batch` process per repo

This file tests the parser for that process's output, which is a binary
stream and cannot be split on newlines: a blob's own bytes may contain
anything, so the declared length is the only safe delimiter.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.content import parse_batch


def _rec(oid, body: bytes) -> bytes:
    return b"%s blob %d\n%s\n" % (oid.encode(), len(body), body)


def test_one_blob_comes_back_decoded():
    raw = _rec("a" * 40, b"x = 1\n")
    assert parse_batch(raw, ["sha:f.py"]) == {"sha:f.py": "x = 1\n"}


def test_several_blobs_map_to_their_requests_in_order():
    raw = _rec("a" * 40, b"one") + _rec("b" * 40, b"two") + _rec("c" * 40, b"three")
    got = parse_batch(raw, ["s1:a.py", "s2:b.py", "s3:c.py"])
    assert got == {"s1:a.py": "one", "s2:b.py": "two", "s3:c.py": "three"}


def test_a_blob_containing_newlines_is_not_split_on_them():
    # The reason the declared length is the delimiter and not the newline.
    body = b"def f():\n    return 1\n\n\nclass C:\n    pass\n"
    raw = _rec("a" * 40, body) + _rec("b" * 40, b"after")
    got = parse_batch(raw, ["s1:a.py", "s2:b.py"])
    assert got["s1:a.py"] == body.decode()
    assert got["s2:b.py"] == "after"  # the next record still lines up


def test_a_blob_whose_body_looks_like_a_header_does_not_confuse_the_parser():
    body = b"0123456789abcdef0123456789abcdef01234567 blob 99\nnot a header\n"
    raw = _rec("a" * 40, body) + _rec("b" * 40, b"real")
    got = parse_batch(raw, ["s1:a.py", "s2:b.py"])
    assert got["s1:a.py"] == body.decode()
    assert got["s2:b.py"] == "real"


def test_a_missing_object_is_skipped_and_the_rest_still_line_up():
    # git emits "<request> missing" for a path that did not exist at that
    # commit -- which happens constantly, because a file is added partway
    # through a repo's history.
    raw = _rec("a" * 40, b"one") + b"s2:gone.py missing\n" + _rec("c" * 40, b"three")
    got = parse_batch(raw, ["s1:a.py", "s2:gone.py", "s3:c.py"])
    assert "s2:gone.py" not in got
    assert got["s1:a.py"] == "one"
    assert got["s3:c.py"] == "three"  # alignment survives the gap


def test_an_empty_file_is_a_blob_of_length_zero_not_a_missing_one():
    raw = _rec("a" * 40, b"") + _rec("b" * 40, b"next")
    got = parse_batch(raw, ["s1:__init__.py", "s2:b.py"])
    assert got["s1:__init__.py"] == ""  # present, and empty
    assert got["s2:b.py"] == "next"


def test_invalid_utf8_is_replaced_rather_than_raising():
    raw = _rec("a" * 40, b"# \xff\xfe caf\xc3\xa9\n")
    got = parse_batch(raw, ["s1:a.py"])
    assert "caf\u00e9" in got["s1:a.py"]


def test_a_tree_or_commit_object_is_not_returned_as_a_file():
    # "<sha>:" with no path resolves to a tree. We only want blobs.
    raw = b"%s tree 12\n%s\n" % (b"a" * 40, b"x" * 12) + _rec("b" * 40, b"real")
    got = parse_batch(raw, ["s1:", "s2:b.py"])
    assert "s1:" not in got
    assert got["s2:b.py"] == "real"


def test_an_empty_request_list_reads_nothing():
    assert parse_batch(b"", []) == {}


def test_the_file_list_comes_from_the_tree_not_the_index():
    # Clones are --no-checkout, so there is no working tree and the index is
    # EMPTY. `git ls-files` reads the index and returned nothing, so four
    # repositories cloned successfully and produced zero file rows -- a
    # silent emptiness that looked exactly like a repo with no Python in it.
    # `git ls-tree -r HEAD` reads the commit's tree and needs no index.
    from sim_miner.corpus.measure import PY_FILES_ARGS

    assert PY_FILES_ARGS[0] == "ls-tree", PY_FILES_ARGS
    assert "ls-files" not in PY_FILES_ARGS
    assert "-r" in PY_FILES_ARGS and "--name-only" in PY_FILES_ARGS


def _config_git(config, failures):
    """A git that keeps config in a dict and fails the next fetch per entry in `failures`."""
    def git(repo, *args, timeout=None):
        if args[:2] == ("config", "--get"):
            if args[2] not in config:
                raise RuntimeError("")
            return config[args[2]] + "\n"
        if args[:2] == ("config", "--unset"):
            config.pop(args[2], None)
            return ""
        if args[0] == "config":
            config[args[1]] = args[2]
            return ""
        if args[0] == "fetch":
            if failures:
                failures.pop()
                raise RuntimeError("interrupted")
            return ""
        raise AssertionError(args)
    return git


def test_an_interrupted_backfill_is_fetched_again_next_time(tmp_path):
    # The filter came off before the refetch, so a refetch cut short left a
    # clone that looked full: the next run skipped the backfill and fetched
    # every missing blob as its own round trip. Run 1 hit this on
    # LMCache/LMCache when its measurement was stopped mid-fetch.
    from sim_miner.corpus.content import backfill
    config = {"remote.origin.partialclonefilter": "blob:none"}
    git = _config_git(config, [True])
    assert backfill(tmp_path, git) is False      # interrupted
    assert backfill(tmp_path, git) is True       # so fetched again
    assert config == {}
    assert backfill(tmp_path, git) is False      # and a full clone is left alone
