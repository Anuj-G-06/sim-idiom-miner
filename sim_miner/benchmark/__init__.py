"""Detection and matching — one stage, because the rules make them one.

Splitting these was a mistake of mine. The rule files already carry
`side: modern | legacy`, so the information that decides a pair lives
inside the detection rules; and the shared `BenchmarkInstance` schema
carries `detector`/`detector_rule` alongside `pair_source`/`non_idiomatic`
in a single model. Two packages meant two CLIs and an intermediate file to
describe one thing.

    detect(source_text, rules)        -> [Match]      pure: text in, spans out
    annotate(instances, commits)      -> [dict]       pure: adds cut + counterpart

    python -m sim_miner.benchmark.build                 both, over layer 1's tables

Both halves stay pure functions with no git and no corpus, so each can be
exercised against a curated fixture. `build` is the only part that knows
layer 1 exists.
"""
from .annotate import ANNOTATION_COLUMNS, annotate
from .detect import Match, Rule, detect, load_rules

__all__ = ["ANNOTATION_COLUMNS", "Match", "Rule", "annotate", "detect", "load_rules"]
