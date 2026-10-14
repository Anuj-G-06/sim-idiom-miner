"""Versions must survive serialisation with their ORDER intact.

The bug this file exists to prevent, found in the 5 Oct 2026 table audit:
`python_floor_at_commit` was written as the string "3.10", and

    "3.10" < "3.5"   is True
    "3.9"  > "3.13"  is True

because string comparison is lexicographic over CHARACTERS. A version is a
tuple of integers and must compare as one. JSON has no tuple type and no
version type, so the table carries an ORDER-PRESERVING ENCODING: an integer
key with the property

    pack(a) < pack(b)  <==>  a < b

for every pair of versions. That is the whole contract, and the test below
checks it exhaustively over the real domain rather than on examples.
"""

import sys, pathlib, itertools, json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from sim_miner.corpus.version import RADIX, fmt, pack, parse, unpack

# Every Python version that has ever existed or plausibly will, plus the
# pathological neighbours that broke string ordering.
DOMAIN = [(major, minor) for major in range(0, 6) for minor in range(0, 60)]


def test_pack_preserves_order_over_the_whole_domain():
    # The defining property. Exhaustive, not sampled: 300 versions, 44,850
    # unordered pairs, every one checked both ways.
    for a, b in itertools.combinations(DOMAIN, 2):
        assert (pack(a) < pack(b)) == (a < b), (a, b)
        assert (pack(a) > pack(b)) == (a > b), (a, b)


def test_pack_is_injective():
    # Two versions must never collide on one key, or the encoding loses data.
    keys = [pack(v) for v in DOMAIN]
    assert len(set(keys)) == len(keys)


def test_pack_round_trips_through_unpack():
    for v in DOMAIN:
        assert unpack(pack(v)) == v


def test_the_pairs_that_broke_string_ordering():
    # Named explicitly so a regression names itself.
    assert pack((3, 5)) < pack((3, 10)), "3.5 must precede 3.10"
    assert pack((3, 9)) < pack((3, 13)), "3.9 must precede 3.13"
    assert pack((2, 7)) < pack((3, 0)), "2.7 must precede 3.0"
    # and the string form really is wrong, which is why the key exists
    assert "3.10" < "3.5"
    assert "3.9" > "3.13"


def test_sorting_the_real_floors_from_the_audit():
    observed = [
        "3.11",
        "3.10",
        "3.9",
        "3.8",
        "3.7",
        "3.5",
        "2.6",
        "3.13",
        "3.12",
        "2.5",
        "2.7",
        "3.6",
    ]
    want = [
        "2.5",
        "2.6",
        "2.7",
        "3.5",
        "3.6",
        "3.7",
        "3.8",
        "3.9",
        "3.10",
        "3.11",
        "3.12",
        "3.13",
    ]
    assert sorted(observed, key=lambda s: pack(parse(s))) == want
    assert sorted(observed) != want  # the naive sort really is wrong


def test_parse_and_fmt_round_trip():
    for v in DOMAIN:
        assert parse(fmt(v)) == v


def test_parse_rejects_what_is_not_a_version():
    for bad in ("", "3", "x.y", None, "latest"):
        assert parse(bad) is None, bad


def test_a_component_at_the_radix_is_refused_rather_than_silently_wrapping():
    # If a component could reach RADIX the encoding would stop being monotonic:
    # (3, RADIX) and (4, 0) would collide. Refuse instead of corrupting.
    try:
        pack((3, RADIX))
    except ValueError:
        return
    raise AssertionError("pack must refuse a component >= RADIX")


def test_the_key_survives_a_json_round_trip_as_a_number():
    # It has to stay a JSON number, not become a string, or we are back where
    # we started: json.dumps of a string key would re-introduce the bug.
    k = pack((3, 10))
    assert isinstance(json.loads(json.dumps(k)), int)
    assert json.loads(json.dumps(k)) > json.loads(json.dumps(pack((3, 5))))
