"""The dataset: find every idiom occurrence and attribute it to a PEP.

    detect(source_text, rules)   -> [Match]   pure: text in, spans out
    python -m sim_miner.benchmark.build       over layer 1's tables

Detection and attribution are one stage, because the rules make them one:
a rule file names its PEP, its idiom and its `side`, so finding a block
and saying what it is are the same lookup. Splitting them meant two CLIs
and an intermediate file to describe one thing.

WHAT IS NOT HERE. Pairing a modern block with the legacy one it replaced
lives in `sim_miner.evaluation`. "This is the legacy form of PEP 604" is
a fact about one file and stays here as `side`; pairing two sides into a
question is a task, and tasks are the eval's.

`detect` is a pure function with no git and no corpus, so it can be
exercised against a curated fixture. `build` is the only part that knows
layer 1 exists.
"""

from .detect import Match, Rule, detect, load_rules

__all__ = ["Match", "Rule", "detect", "load_rules"]
