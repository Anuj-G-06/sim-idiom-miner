# Vendored reference data

Two tables the criterion depends on, vendored here so the mining layer does not
reach into another layer's internals. Regenerate with `python scripts/refresh_reference_data.py` (releases) and
`python scripts/build_pep_registry.py` (PEPs);
verify with `python scripts/verify_reference.py` (13 checks, no network).

| file | what | rows |
|---|---|---|
| `pep_registry.json` | PEP metadata + per-idiom git history, from the official **github.com/python/peps** repo, pinned to an upstream SHA | 744 PEPs, 528 with a Python version |
| `python_releases.json` | version → release date, from `peps.python.org/api/python-releases.json`, cross-checked against endoflife.date | 26 versions, 1.6 – 3.16 |
| `corpus-manifest.jsonl` | the corpus of `docs/11-corpus.md` as **references pinned to a commit SHA**, so anyone can fetch exactly what was measured: permissively licensed, drawn with equal chance, pinned on 6 November 2026 | 2,000 repos |
| `pilot-manifest.jsonl` | run 1, the pilot (`docs/08-run-1.md`), reported on its own | 188 repos |

## Fetching the corpus

The manifest is a list of **references, never a copy**. Resolving one fetches code
from the project that published it, under that project's terms, which is what keeps
this repository free of any mined licence.

Every row is pinned, so a checkout is reproducible. Without a SHA you get whatever
HEAD happens to be that day, two people measure different code, and neither can tell.
`docs/01-literature.md` §7 item 5 pre-registers the requirement.

This file pins. It does not choose. Which repositories to work on is a decision for
whoever is writing rules against them, and it depends on the idiom, so the manifest
carries all 2,000 and any further selection happens downstream.

```bash
uv run sim manifest                   # regenerate

# fetch at exactly the pinned commits
python - <<'PY'
import json, pathlib, subprocess
rows = [json.loads(l) for l in open("data/external/corpus-manifest.jsonl")]
for r in rows:                        # slice or filter `rows` to take a subset
    d = pathlib.Path("data/external/repos") / r["full_name"].replace("/", "__")
    if not d.exists():
        subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout",
                        r["repo_url"], str(d)], check=True)
    subprocess.run(["git", "-C", str(d), "checkout", "--detach", r["commit_sha"]],
                   check=True)
PY
```

All 2,000 with full history and contents came to 161 GB on 6 November 2026. `--filter=blob:none` keeps each clone small,
and file contents are backfilled on demand by `sim_miner/corpus/content.py`.

Pinning costs one `git ls-remote` per repository and never clones, so regenerating the
manifest takes seconds. Where a clone already exists its own HEAD wins, because that is
the commit this machine actually measured.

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

## Why the PEP registry comes from the repo, not the website

`peps_index.json` used to be scraped from `peps.python.org/api/peps.json`. It was
replaced because the scrape had **already drifted**, with no way to notice:

| PEP | scraped said | upstream says |
|---|---|---|
| 619 | Active | **Final** — and it is Python 3.10's own release-schedule PEP |
| 818 | 3.15 | **3.16** |
| 825 | Draft | **Provisional** |
| 401 | Rejected | `April Fool!` — the scrape had normalised it |

plus seven PEPs missing entirely (823, 824, 845–849). None touched the 27 idioms
under study, but that was luck.

The registry is now built from the official `.rst` sources, which are RFC-822 and
have been stable for twenty years, where the rendered HTML changed twice during a
single working session. Because it is git, the build pins an upstream SHA, and
advancing the benchmark is `git diff data/pep_registry.json` — a reviewable change
rather than a silent re-scrape. The 62 MB checkout is gitignored; only the 350 KB
derived file is committed, so nobody needs a clone to use it.

It also carries each idiom PEP's own commit history, which is the only
machine-readable source of acceptance dates — the `Resolution` header is usually a
mailing-list link. PEP 604 was marked Final on 2024-02-16.

## Current behaviour: always the latest upstream

`scripts/build_pep_registry.py` fetches `python/peps` HEAD and records the SHA it
landed on. Every build is therefore grounded in upstream as it stands at build
time, and `upstream_sha` in the output says exactly which "now" that was.

## Idea, not yet built: sample the registry as of a past date

Because the registry comes from git rather than a scrape, we could reconstruct it
**as it stood at any earlier point** — letting a user ask what the idiom set looked
like in, say, 2023, and build a corpus against the knowledge available then.

Why it is worth doing eventually: this is a temporal study, and a registry pinned
to today quietly imports hindsight. A PEP that was `Draft` in 2023 and is `Final`
now would be treated as settled for the whole period. Sampling as-of removes that,
and makes a 2023 slice reproducible by someone who was not there.

**Half of it already exists.** `clone_or_update(dest, pin=SHA)` and
`build_pep_registry.py --pin SHA` both take an upstream commit, so building at an
old point works today if you know the SHA. What is missing is the convenience of
resolving a date to one:

```
git -C .peps-checkout rev-list -1 --before=2023-01-01 main
```

So the work is roughly: add `--as-of DATE`, resolve it that way, and record both
the date and the resolved SHA in the output. Status changes and new PEPs would
then both roll back correctly, since each is just a commit.

One caveat to handle if it is built: PEP *files* move. PEPs migrated from the repo
root into `peps/` in September 2023 (commit `08d688fd`), so a checkout older than
that needs the pre-move path. `read_all()` currently globs `peps/pep-*.rst` only.

## Related gotcha: never compare versions as floats

`3.10` as a float is `3.1`, which sorts **below** `3.5`. Use tuples. This produced a
wrong gate-lag table once already, and it is the same class of error as the `3.1`/
`3.10` truncation found in the supplied idiom table.
