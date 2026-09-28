# Vendored reference data

Two tables the criterion depends on, vendored here so the mining layer does not
reach into another layer's internals. Regenerate with `python scripts/refresh_reference_data.py`;
verify with `python scripts/verify_reference.py` (13 checks, no network).

| file | what | rows |
|---|---|---|
| `peps_index.json` | PEP metadata, slimmed from `peps.python.org/api/peps.json` | 738 PEPs, 522 with a Python version |
| `python_releases.json` | version → release date, from `peps.python.org/api/python-releases.json`, cross-checked against endoflife.date | 26 versions, 1.6 – 3.16 |

## Why they live here

They used to be read from `taxonomy/` by relative path, from a directory that was not
under version control at all. That coupling breaks the moment SIM restructures — PR #1
replaces `analyzers/` and `taxonomy/` with `sim_miner/`, deleting both files.

The dependency also pointed the wrong way: the detection layer needs an idiom's Python
*version* (`introduced_in`), never its release *date*. Only the mining layer is temporal.
So the tables belong here, and they are refreshed from `peps.python.org` — a public,
documented source — rather than from another layer's working files.

## The PEP 361 bug, and why `verify_reference.py` exists

The first builder scraped "Python X.Y Release Schedule" PEP pages **by title**.
PEP 361 is titled *"Python 2.6 and 3.0 Release Schedule"*, so 2.6 and 3.0 silently
got `release_date: null` — and so did 2.0 through 2.5. Age-fair scoring trusts this
table, so any idiom whose version had no date was unscorable.

The builder now reads the official JSON feed, takes the `X.Y.0 final` stage and its
state, and cross-checks against endoflife.date **without averaging disagreements
away**. Current state: 26 of 26 dated, 17 agree with the cross-check, 0 disagree,
3.15 and 3.16 marked `expected` rather than `actual`.

## `python_version` is free text, not a key

This bites anything that treats it as one. Of 33 distinct version strings the index
names, 7 are not `X.Y` keys:

| string | why |
|---|---|
| `2.4, 2.5, 2.6` · `2.6, 3.0` | **19 PEPs name several versions at once**, comma-separated |
| `2.7.9`, `2.7.12`, `3.4.3` | patch versions; the table is keyed by `X.Y` |
| `2.x`, `3.x` | placeholders |
| `2.8` | never existed — PEP 404 is the Python 2.8 **Un-release** Schedule |
| `3.26` | hypothetical; PEP 2026 proposes calendar versioning |

Split on commas before lookup, and expect misses that are upstream's shape rather
than a defect. None of the 27 idioms under study is affected — all name a single
`X.Y` version — but the schedule builder would silently drop any that did.

## Related gotcha: never compare versions as floats

`3.10` as a float is `3.1`, which sorts **below** `3.5`. Use tuples. This produced a
wrong gate-lag table once already, and it is the same class of error as the `3.1`/
`3.10` truncation found in the supplied idiom table.
