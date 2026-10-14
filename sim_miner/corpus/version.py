"""Order-preserving encoding for interpreter versions.

A version is a tuple of integers. JSON has no tuple type, so writing one to
the table means choosing how to encode it, and the obvious choice is wrong:

    "3.10" < "3.5"    is True      string compare is lexicographic over chars
    3.10  < 3.5       is True      float compare: 3.10 IS 3.1
    (3,10) < (3,5)    is False     correct

Both wrong forms have already shipped in this project once. This module fixes
the class rather than the instance, by carrying a key with the property

    pack(a) < pack(b)   <==>   a < b                                  (*)

so the order survives into any consumer, in any language, through any tool
that can sort a number -- pandas, SQL, jq, a spreadsheet. The table emits the
key beside the human-readable string, and (*) is what tests/test_version.py
checks exhaustively over the whole domain.

The encoding is positional in a fixed radix, exactly like reading a two-digit
numeral: `major * RADIX + minor`. Monotonicity holds for the same reason it
holds for numerals -- a difference in the high component outweighs any
possible difference in the low one -- and that reason is also the constraint:
every component must stay below RADIX, or the places overlap and the order
breaks. `pack` refuses rather than silently wrapping.

RADIX is 1000 against a largest minor so far of 14, which is three orders of
headroom. CPython would have to ship 986 more minor releases in the 3.x line
to reach it.
"""

from __future__ import annotations

import re

Version = tuple[int, int]

RADIX = 1000

_VER = re.compile(r"^\s*(\d+)\.(\d+)\s*$")


def parse(text: str | None) -> Version | None:
    """ "3.10" -> (3, 10). None for anything that is not major.minor."""
    if not isinstance(text, str):
        return None
    m = _VER.match(text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def fmt(v: Version) -> str:
    """(3, 10) -> "3.10". For humans reading the table, never for comparing."""
    return "%d.%d" % v


def pack(v: Version) -> int:
    """(3, 10) -> 3010. The sort key. See (*) in the module docstring."""
    major, minor = v
    if not (0 <= minor < RADIX) or major < 0:
        raise ValueError(
            "version component out of range for radix %d: %r -- packing it "
            "would collide with a neighbouring major and break the ordering"
            % (RADIX, (major, minor))
        )
    return major * RADIX + minor


def unpack(key: int) -> Version:
    """3010 -> (3, 10)."""
    return divmod(key, RADIX)


def pack_or_none(v: Version | None) -> int | None:
    """pack(), but None stays None.

    An absent floor is NOT a floor of zero. The project declared nothing, so
    eligibility is unknown rather than permissive, and the column has to be
    able to say so.
    """
    return None if v is None else pack(v)
