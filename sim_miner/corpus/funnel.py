"""Standing rule 5 — report what the filters throw away, with counts.

A criterion that reports only its survivors is unfalsifiable: you cannot tell a
careful gate from an accidental one. Every rejection is counted by gate and a
sample of the repositories dropped is kept, so any single decision can be
audited after the fact.
"""

from __future__ import annotations

from collections import Counter, defaultdict

MAX_EXAMPLES = 10


class Funnel:
    def __init__(self, framed: int) -> None:
        self.framed = framed
        self.removed_by: Counter[str] = Counter()
        self.examples: dict[str, list[str]] = defaultdict(list)
        self._survived = 0

    def rejected(self, gate: str, full_name: str) -> None:
        self.removed_by[gate] += 1
        if len(self.examples[gate]) < MAX_EXAMPLES:
            self.examples[gate].append(full_name)

    def survived(self, n: int) -> None:
        self._survived = n

    def report(self) -> dict:
        return {
            "framed": self.framed,
            "removed_by_gate": dict(self.removed_by),
            "removed_total": sum(self.removed_by.values()),
            "survived": self._survived,
            "examples": {k: list(v) for k, v in self.examples.items()},
        }
