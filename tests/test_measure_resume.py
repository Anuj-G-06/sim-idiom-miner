"""Measuring must not destroy the measurement it is replacing.

`measure.main` opened all three outputs in "w" mode, so the file was
truncated the moment the run started and a crash at repo 180 of 188 left
nothing behind. That is not hypothetical: a one-repo smoke run on 6 October
overwrote a full measurement, and issue #13's "67 of 142 unmeasured" was
stale from that moment because the real figure became 141 of 142.

A run over 188 repositories clones gigabytes and takes hours, so the chance
of an interruption is high and the cost of losing the whole thing is the
entire run.
"""
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sim_miner.corpus.measure import already_measured


def _write(p, names):
    p.write_text("\n".join(json.dumps({"full_name": n}) for n in names) + "\n",
                 encoding="utf-8")


def test_a_missing_file_means_nothing_is_done_yet(tmp_path):
    assert already_measured(tmp_path / "nope.jsonl") == set()


def test_repositories_already_in_the_output_are_reported_as_done(tmp_path):
    p = tmp_path / "repos.jsonl"
    _write(p, ["a/one", "b/two"])
    assert already_measured(p) == {"a/one", "b/two"}


def test_a_truncated_last_line_does_not_abort_the_resume(tmp_path):
    # A run killed mid-write leaves a partial JSON line. Refusing to parse it
    # would make the crash that resume exists for also break resume.
    p = tmp_path / "repos.jsonl"
    p.write_text('{"full_name": "a/one"}\n{"full_name": "b/tw',
                 encoding="utf-8")
    assert already_measured(p) == {"a/one"}


def test_an_empty_file_is_not_an_error(tmp_path):
    p = tmp_path / "repos.jsonl"
    p.write_text("", encoding="utf-8")
    assert already_measured(p) == set()
