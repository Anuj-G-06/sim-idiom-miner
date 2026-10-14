"""Evaluation: turning the dataset's facts into tasks a model can be scored on.

The dataset stops at identification -- every idiom occurrence, located,
attributed to a PEP, at a commit, under the interpreter floor that applied.
Everything that turns those facts into a question belongs here.

    pair(instances, commits)    -> [dict]    legacy <-> modern counterparts

STANDING RULE 3 INVERTS HERE. In mining, a filter may use the DENOMINATOR
(did the idiom have a chance to appear) and never the NUMERATOR (did it
appear) -- selecting on the outcome would guarantee the result. On the
evaluation side the same instinct produces the opposite failure: if every
task is a place where the modern form belongs, a model that always emits
the modern form scores 100%. An honest eval needs cases where the answer
is "leave it alone" -- below the floor, or idiomatic already.

Nothing in `sim_miner.benchmark` imports this, and that direction is the
point: the dataset must be buildable and checkable without an eval.
"""

from .pairing import PAIRING_COLUMNS, pair

__all__ = ["PAIRING_COLUMNS", "pair"]
