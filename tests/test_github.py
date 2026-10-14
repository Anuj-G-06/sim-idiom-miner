"""Counting contributors correctly.

The contributors endpoint pages at 100. Taking len(page 1) reports exactly 100
for every repo with 100 or more, which saturates the collaboration term and
makes it unable to tell a 100-committer project from a 2,000-committer one.
This is the same class of defect as TypyBench's screener walking only one
directory level.
"""

import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.github import committers_from_link_header


def test_reads_the_true_total_from_the_last_page_link():
    link = (
        '<https://api.github.com/repositories/1/contributors?per_page=1&page=2>; rel="next", '
        '<https://api.github.com/repositories/1/contributors?per_page=1&page=2047>; rel="last"'
    )
    assert committers_from_link_header(link, fallback=1) == 2047


def test_no_link_header_means_the_single_page_was_the_whole_answer():
    assert committers_from_link_header("", fallback=7) == 7
