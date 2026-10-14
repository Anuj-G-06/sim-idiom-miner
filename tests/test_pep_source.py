"""Parse PEPs from the official python/peps repo rather than scraped HTML.

Why the repo and not peps.python.org: the rendered markup changed twice during
one working session, while the .rst headers are RFC-822 and have been stable
for twenty years. It is also git -- so the registry can be pinned to a SHA for
reproducibility and advanced with `git pull`, which is what an evolving
benchmark needs.
"""

import sys, pathlib, datetime as dt

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.pep_source import parse_pep_headers

# verbatim from python/peps/peps/pep-0604.rst
PEP604 = """\
PEP: 604
Title: Allow writing union types as ``X | Y``
Author: Philippe PRADOS <python@prados.fr>, Maggie Moss <maggiebmoss@gmail.com>
Sponsor: Chris Angelico <rosuav@gmail.com>
Discussions-To: typing-sig@python.org
Status: Final
Type: Standards Track
Topic: Typing
Created: 28-Aug-2019
Python-Version: 3.10
Post-History: 28-Aug-2019, 05-Aug-2020

Abstract
========

This PEP proposes...
"""


def test_reads_the_rfc822_header_block():
    h = parse_pep_headers(PEP604)
    assert h["PEP"] == "604"
    assert h["Status"] == "Final"
    assert h["Python-Version"] == "3.10"
    assert h["Type"] == "Standards Track"


def test_stops_at_the_blank_line_so_body_text_is_not_mistaken_for_a_header():
    h = parse_pep_headers(PEP604)
    assert "Abstract" not in h
    assert "========" not in h


def test_title_keeps_its_rst_markup_rather_than_being_mangled():
    assert (
        parse_pep_headers(PEP604)["Title"] == "Allow writing union types as ``X | Y``"
    )


def test_a_pep_with_no_python_version_simply_lacks_the_key():
    h = parse_pep_headers("PEP: 8\nTitle: Style Guide\nStatus: Active\n\nbody\n")
    assert "Python-Version" not in h
    assert h["Status"] == "Active"


def test_continuation_lines_are_folded_into_the_previous_value():
    src = "PEP: 1\nAuthor: A <a@x>,\n        B <b@x>\nStatus: Active\n\nbody\n"
    assert parse_pep_headers(src)["Author"] == "A <a@x>, B <b@x>"
