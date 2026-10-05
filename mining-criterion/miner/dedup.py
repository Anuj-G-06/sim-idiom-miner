"""Stage 7 — deduplicate, before anything is counted or ranked.

DejaVu (OOPSLA 2017) measured 4.5M projects and 428M files: **70% of files on
GitHub are clones**, and the rate varies enormously by language — 6% distinct
in JavaScript against 60% in Java. No Python figure exists, so ours is measured
and published rather than assumed.

This is the stage that fails silently. A duplicated corpus produces a perfectly
plausible table: three repos vendoring the same module that uses `Optional[X]`
count the legacy form three times, PEP 604 adoption reads low, and nothing in
the output looks wrong.

Two passes, per criterion-v1.yaml:

  exact   sha256 over content. Catches vendored copies and re-uploads.
  near    MinHash-LSH over token shingles, Jaccard 0.7. Catches the same file
          with renamed identifiers or reformatting.

Files under 20 identifier+literal tokens are excluded first (Allamanis,
Onward! 2019), so trivial files cannot look like duplicates of one another.
"""
from __future__ import annotations

import hashlib
import io
import re
import tokenize
from collections import defaultdict

PERMUTATIONS = 256          # The Stack (TMLR 2023)
JACCARD_TOKENS = 0.7        # Allamanis (Onward! 2019)
MIN_TOKENS = 20             # Allamanis
SHINGLE = 5

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|\d+")
_MASK = (1 << 64) - 1


def tokens(text: str) -> list[str]:
    """Code tokens only — comments excluded.

    A regex over raw text treats comment words as identifiers, so adding
    `# sum them` changes the shingles and a recommented file stops matching its
    original. That defeats the purpose: near-duplicate detection is meant to
    survive edits that do not change the code.

    Falls back to the regex when the file does not tokenise (Python 2 under a
    3.x parser), where some signal beats none.
    """
    out: list[str] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in (tokenize.NAME, tokenize.NUMBER, tokenize.OP):
                out.append(tok.string)
            elif tok.type == tokenize.STRING:
                out.append("<str>")          # literal text is not structure
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return _TOKEN.findall(text)
    return out


def shingles(text: str, k: int = SHINGLE) -> set[str]:
    t = tokens(text)
    if len(t) < k:
        return {" ".join(t)} if t else set()
    return {" ".join(t[i:i + k]) for i in range(len(t) - k + 1)}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _h(value: str, seed: int) -> int:
    d = hashlib.blake2b(value.encode("utf-8", "replace"),
                        digest_size=8, salt=seed.to_bytes(8, "little")).digest()
    return int.from_bytes(d, "little") & _MASK


def minhash(text: str, permutations: int = PERMUTATIONS) -> tuple[int, ...]:
    """Signature whose matching positions estimate Jaccard similarity."""
    sh = shingles(text)
    if not sh:
        return tuple([0] * permutations)
    return tuple(min(_h(s, seed) for s in sh) for seed in range(permutations))


def exact_groups(rows: list[dict]) -> list[list[dict]]:
    """Groups of rows sharing byte-identical content. Singletons omitted."""
    by_hash: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_hash[r["content_sha256"]].append(r)
    return [g for g in by_hash.values() if len(g) > 1]


def near_duplicate_pairs(rows: list[dict], *, min_tokens: int = MIN_TOKENS,
                         threshold: float = JACCARD_TOKENS,
                         bands: int = 32) -> list[tuple[int, int, float]]:
    """(i, j, similarity) for pairs above the threshold.

    Banded LSH first so this is not O(n^2): signatures are split into bands and
    only rows colliding in some band are compared properly.
    """
    idx = [i for i, r in enumerate(rows)
           if r.get("identifier_literal_tokens", 0) >= min_tokens]
    if len(idx) < 2:
        return []

    sigs = {i: minhash(rows[i]["content"]) for i in idx}
    rows_per_band = max(1, PERMUTATIONS // bands)
    buckets: dict[tuple, list[int]] = defaultdict(list)
    for i in idx:
        sig = sigs[i]
        for b in range(bands):
            buckets[(b,) + sig[b * rows_per_band:(b + 1) * rows_per_band]].append(i)

    seen: set[tuple[int, int]] = set()
    out: list[tuple[int, int, float]] = []
    for members in buckets.values():
        if len(members) < 2:
            continue
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                pair = (members[a], members[b])
                if pair in seen:
                    continue
                seen.add(pair)
                sim = jaccard(shingles(rows[pair[0]]["content"]),
                              shingles(rows[pair[1]]["content"]))
                if sim >= threshold:
                    out.append((pair[0], pair[1], round(sim, 4)))
    return sorted(out)


def dedup_report(rows: list[dict], *, min_tokens: int = MIN_TOKENS) -> dict:
    """Counts, a rate, and the keeper of each group — published, not just applied.

    Most idiom studies do not report deduplicating at all, so the rate is part
    of the result rather than an implementation detail.
    """
    groups = exact_groups(rows)
    exact_dupes = sum(len(g) - 1 for g in groups)
    pairs = near_duplicate_pairs(rows, min_tokens=min_tokens)

    # Keep one row per exact group: the shortest path, so the choice is stable
    # across runs rather than dependent on input order.
    drop: set[int] = set()
    ident = {id(r): i for i, r in enumerate(rows)}
    for g in groups:
        keeper = min(g, key=lambda r: (len(r["file_path"]), r["file_path"]))
        for r in g:
            if r is not keeper:
                drop.add(ident[id(r)])

    total = len(rows)
    return {
        "total": total,
        "exact_groups": len(groups),
        "exact_duplicate_rows": exact_dupes,
        "near_duplicate_pairs": len(pairs),
        "below_token_threshold": sum(
            1 for r in rows if r.get("identifier_literal_tokens", 0) < min_tokens),
        "distinct_after_exact": total - exact_dupes,
        "duplicate_rate": round(exact_dupes / total, 4) if total else 0.0,
        "drop_indices": sorted(drop),
        "thresholds": {"permutations": PERMUTATIONS, "jaccard_tokens": JACCARD_TOKENS,
                       "min_tokens": min_tokens, "shingle": SHINGLE},
    }


def dedup_file_rows(rows: list[dict], *, min_tokens: int = MIN_TOKENS) -> dict:
    """Dedup a (file, commit) table by comparing DISTINCT FILES.

    files.jsonl holds one row per file per commit. The same file at five
    commits is five rows with the same content, and comparing rows directly
    scores that as 80% duplication — an artifact of the table's grain, not a
    property of the corpus. It would then feed the `survival` ranking term and
    quietly penalise repositories with long histories.

    So: collapse to one entry per (repo, file), compare those, and propagate
    each verdict back across that file's whole chain. Every row gets
    `is_duplicate` and `duplicate_of`.
    """
    first: dict[tuple[str, str], dict] = {}
    chains: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        key = (r["full_name"], r["file_path"])
        chains[key].append(r)
        first.setdefault(key, r)

    by_hash: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key, rep in first.items():
        by_hash[rep["content_sha256"]].append(key)

    dup_files = 0
    for _hash, keys in by_hash.items():
        if len(keys) < 2:
            continue
        # keep the shortest path, so the choice is stable across runs
        keeper = min(keys, key=lambda k: (len(k[1]), k[0], k[1]))
        for key in keys:
            is_dup = key != keeper
            if is_dup:
                dup_files += 1
            for row in chains[key]:
                row["is_duplicate"] = is_dup
                row["duplicate_of"] = ("%s:%s" % keeper) if is_dup else None

    for key, members in chains.items():
        for row in members:
            row.setdefault("is_duplicate", False)
            row.setdefault("duplicate_of", None)

    files = len(chains)
    return {
        "rows": len(rows),
        "files": files,
        "distinct_files": files - dup_files,
        "exact_duplicate_files": dup_files,
        "duplicate_rate": round(dup_files / files, 4) if files else 0.0,
        "below_token_threshold": sum(
            1 for rep in first.values()
            if rep.get("identifier_literal_tokens", 0) < min_tokens),
        "thresholds": {"min_tokens": min_tokens},
    }
