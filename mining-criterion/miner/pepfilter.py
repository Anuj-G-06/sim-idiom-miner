"""Selecting the corpus FOR the question being asked.

Stages 1-6 are PEP-independent by design, which is what lets one corpus
serve many idiom selections. But the corpus that ships should still be able
to answer the question that was asked: ask about PEP 695, which needs
Python 3.12, against repositories pinned to 3.8, and the emptiness reads as
"no adoption" when it is really "no opportunity".

So the filter runs at the cut, not at the gates. By then the floor has been
measured from the clone, exactly, rather than guessed from an API response.

It is a DENOMINATOR filter and that is the only reason it is allowed: it
asks whether an idiom ever had a CHANCE to appear in this repository, never
whether it did. It reads the floor chain and nothing else.

Default is no filter -- with no PEPs selected every gated repository
survives, and the corpus stays the general-purpose one.
"""
from __future__ import annotations

from .version import RADIX


def reachable_floor(repo: dict) -> int | None:
    """The HIGHEST floor this repository ever declared, as a sort key.

    Not the floor at HEAD. A project that declared >=3.11 and later lowered
    it to >=3.9 genuinely had a window in which 3.11 idioms were available,
    and optiland really does this. Taking the last value would discard that
    window and the repository with it.
    """
    keys = [c["key"] for c in repo.get("floor_chain") or [] if c.get("key") is not None]
    return max(keys) if keys else None


def _label(key: int) -> str:
    major, minor = divmod(key, RADIX)
    return "%d.%d" % (major, minor)


def select_for_peps(repos: list[dict], required_key: int | None
                    ) -> tuple[list[dict], dict[str, str]]:
    """Keep repos that could ever have used the selection. Returns (kept, dropped).

    `dropped` maps full_name to a reason, and the two reasons are kept
    apart: a repository whose floor is simply too old is a different fact
    from one that declares no floor at all, where we cannot tell. Blaming
    the second on the first would misreport the funnel.
    """
    if required_key is None:
        return list(repos), {}

    kept, dropped = [], {}
    for r in repos:
        reach = reachable_floor(r)
        if reach is None:
            dropped[r["full_name"]] = "floor_undeclared"
        elif reach < required_key:
            dropped[r["full_name"]] = "floor_never_reaches_%s" % _label(required_key)
        else:
            kept.append(r)
    return kept, dropped
