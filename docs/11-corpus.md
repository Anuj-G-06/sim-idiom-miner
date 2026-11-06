# The corpus: one run, designed before the draw

Written on 6 November 2026, before anything was drawn (#57). It fixes the population, the licence
rule, the draw, the pin and the download, so that which repositories are studied follows from the
procedure and not from looking at them. Runs 1 and 2 are not part of it (docs/10). Run 1 stays the
pilot, reported on its own. Block 1, described here, ends when every drawn repository is on disk at
its pin. Nothing downstream starts before that.

`sim_miner/scripts/corpus_run.py` carries it out, in four stages: `enumerate`, `draw`, `pin` and
`acquire`. Everything it decides is written to `data/raw/corpus/`. That folder is not in git, so the
numbers below are the record. The pinned manifest is committed when block 1 ends.

## What the corpus is

Popular, permissively licensed Python projects active since 2020. That means repositories on GitHub
that:

- GitHub labels as Python;
- are not forks or mirrors;
- have 500 or more stars;
- were pushed to on or after 1 January 2020;
- have a licence GitHub identifies as permissive.

Findings describe that population and nothing wider.

## Licences: what we work with, and what is only counted

**Worked with.** Permissive licences approved by the OSI, and public-domain dedications:

> MIT, MIT-0, Apache-2.0, BSD-2-Clause, BSD-3-Clause, BSD-3-Clause-Clear, BSD-2-Clause-Patent,
> 0BSD, ISC, Zlib, PostgreSQL, NCSA, BSL-1.0, UPL-1.0, AFL-3.0, MulanPSL-2.0, PSF-2.0, CC0-1.0,
> Unlicense.

Only these repositories are drawn, cloned, measured and analysed. Code from them may be published,
for example in IdiomBench, with its licence and attribution kept.

**Counted only.** Every other repository in the frame appears in the funnel as a count for its
group, and is never cloned, measured or analysed. The groups are:

- **Copyleft:** GPL, AGPL, LGPL, MPL, EPL, EUPL, OSL, CeCILL, Artistic. Their licences allow use,
  but code published from them would have to carry the same licence.
- **Unidentified:** GitHub reports `NOASSERTION`, which means a custom, modified or dual licence.
  pytorch/pytorch is among them.
- **No licence:** all rights reserved.
- **Other:**
  - licences not written for software: Creative Commons BY and BY-SA, and the font, data,
    documentation and hardware licences;
  - two the OSI has not approved: WTFPL and BSD-4-Clause.

**Where the licence comes from.** The licence is GitHub's own detection. It is read from the search
results at enumeration and again at the pin. A repository whose licence is no longer permissive at
the pin is skipped and recorded.

**What this changes elsewhere.** The tier 3 model of docs/09 was trained on the pilot and run 2
without regard to licence. It is retrained on the corpus's repositories when labelling reaches the
corpus.

## Frame

**The query.** The frame was enumerated on 6 November 2026, between 06:16 and 06:50 UTC, with
`language:Python fork:false stars:<band> pushed:>=2020-01-01`, in four star bands.

**How every result was read.** GitHub's search shows at most 1,000 results for a query, so each
band is read in star ranges.

- A range is read whole only when its first page holds fewer than 100 results.
- A full page means more results lie beyond it, so the range is split in half and each half is
  read the same way.
- GitHub's counts decide nothing.
- Results GitHub marks incomplete (a search that timed out on its side) are asked for again.

A first attempt let the counts decide, and it lost about 2,200 repositories. One count, returned
after a server error, made the 1,750 to 2,499 star range look smaller than a page.

| stars | GitHub reported | read | ranges |
| --- | ---: | ---: | ---: |
| 500 to 999 | 10,673 | 10,673 | 154 |
| 1,000 to 2,499 | 6,912 | 6,912 | 102 |
| 2,500 to 9,999 | 3,751 | 3,751 | 54 |
| 10,000 and up | 1,056 | 1,056 | 15 |
| total | 22,392 | 22,392 | 325 |

**Checked against 4 November (docs/10).** 22,359 repositories are on both lists, and every
difference is explained:

- **Only on 4 November (15).** Since then, 6 have changed language label, 4 have been deleted or
  made private, 4 have fallen under 500 stars, and 1 has been renamed.
- **Only on 6 November (33).** All meet every rule. Most have 500 to 503 stars, so they crossed the
  line in between.

Wherever a 250-star range holds 100 or more repositories, the two lists' counts for it agree within
1%.

**Checked against an independent crawl.** SEART GitHub Search (Dabić et al., MSR 2021) was compared
with the 4 November list.

- **Repositories SEART listed and the 4 November list lacked: 2,332.** All but one were renamed
  (1,720), relabelled (450), gone (75), under 500 stars (65) or forks (18). The exception,
  feder-cr/Jobs_Applier_AI_Agent, is on this list.
- **Repositories the 4 November list held that SEART lacked, even at 300 stars: 1,083.** On
  6 November, 1,082 of them met every rule on GitHub. SEART's crawl trails GitHub.

**Licences in the frame:**

| stars | permissive | copyleft | unidentified | no licence | other |
| --- | ---: | ---: | ---: | ---: | ---: |
| 500 to 999 | 6,484 | 1,255 | 1,207 | 1,667 | 60 |
| 1,000 to 2,499 | 4,347 | 858 | 837 | 823 | 47 |
| 2,500 to 9,999 | 2,423 | 481 | 484 | 335 | 28 |
| 10,000 and up | 717 | 124 | 149 | 54 | 12 |
| total | 13,971 | 2,718 | 2,677 | 2,879 | 147 |

No permissive repository is a mirror, so 13,971 are eligible.

## Draw

- **Seed:** 20261106.
- **Size:** 2,000 repositories.
- **Eligible:** permissive and not a mirror.
- **Order:** each star band's eligible repositories are sorted by name, then shuffled with the seed.
- **Draws per band:** in proportion to the band's eligible size, rounded by largest remainder so
  they sum to 2,000.

Every eligible repository therefore has the same chance of selection, about 2,000 in the number
eligible. Figures need no weights. The star bands are kept as strata only so that each band's share
of the sample matches its share of the population.

| stars | eligible | draws | chance |
| --- | ---: | ---: | ---: |
| 500 to 999 | 6,484 | 928 | 14.31% |
| 1,000 to 2,499 | 4,347 | 622 | 14.31% |
| 2,500 to 9,999 | 2,423 | 347 | 14.32% |
| 10,000 and up | 717 | 103 | 14.37% |
| total | 13,971 | 2,000 | 14.32% |

## Pin

Each band's shuffle is read in order, and a repository is kept while its band still needs draws.
To be kept it must be:

- reachable;
- still permissive;
- not empty;
- not a renamed copy of one already kept.

A repository skipped for any of these reasons is recorded with its reason, and the walk goes on to
the next. That is the same as a random draw from the repositories that pass. Every pin is the HEAD
of the default branch, read on one day, 50 repositories to a GraphQL query.

## Download

Each repository is cloned at its pin into `data/external/repos/`, and then every blob is downloaded.
Each clone holds the full history and every file version, so later blocks need no network.

- **Clones already on disk:** those from runs 1 and 2 are reused and fetched to the new pin.
- **Disk:** by GitHub's sizes, a 2,000-repository draw comes to about 160 GB, against 219 GB free.
  A few large repositories carry the mean; the median is 7 MB. Cloning pauses when free space
  falls under 30 GB.
- **Clones:** four at a time, through git, which draws on no API budget.
- **Failures:** recorded, and retried on the next run.

## Recorded, not used to select

After cloning, each repository's values are recorded so that later filters can use them:

- committers;
- packaging manifest;
- template;
- archived;
- number of `.py` files;
- notebook share;
- commits since 2020.

A filter applied later appears in the funnel with its count, and can be relaxed without drawing
again.

## Sensitivity analyses, fixed now

- **Repositories with 1,000 or more stars:** every result is also reported for this subset of the
  same draw: the 1,072 repositories drawn from the three upper bands. Agreement between the two is the evidence that the star threshold
  does not drive the findings.
- **Star band:** whether PEP adoption and the AI share change across the four bands.

## What the corpus does not claim

- **It leans on stars.** Stars set who is eligible and how the list is read. The threshold of 500
  comes from run 1. It is kept because at that size the whole list can be read and checked, and
  the two analyses above test whether it matters. Nothing after the frame uses stars.
- **Licence detection is imperfect.** GitHub's detection misses custom and dual licences, so some
  permissive projects are counted as unidentified and left out.
- **"Python" is GitHub's language label**, which goes by bytes of code.
- **"Pushed since 2020" is the last push**, so it shows some activity since 2020, not activity
  throughout.
- **The frame is a snapshot of one day.** Stars, names and licences change after it.

## Result, 6 November 2026: block 1 is done

**Pins.** All 2,000 drawn repositories were pinned on 6 November, between 06:53 and 06:55 UTC.
Each band's draws came from the first repositories of its shuffle, and nothing was skipped: no
repository was unreachable, none had changed licence, and none was a renamed copy of another.

**Download.** All 2,000 are cloned with full history and every file version: 161 GB in
`data/external/repos/`. 162 clones made for runs 1 and 2 were reused. `corpus_run verify` then
checked each one separately:

- git accepts the folder as a repository;
- its HEAD is its pin;
- no clone setting is left part-way;
- no object reachable from the pin is missing.

All 2,000 pass.

**Two faults, found and fixed during the download.** Neither changed what was drawn.

- **Half-made clones read as finished ones.** Pausing the download cut three clones short. That
  left `.git` folders that git does not accept as repositories. The resume took them for
  finished clones, and git, finding no repository there, searched upwards into this repository.
  The pin fetch failed there before anything was written; this repository's settings and HEAD
  were checked and are unchanged. Two fixes:
  - `acquire` now removes a folder git does not accept, and clones it again;
  - the corpus stages run with `GIT_CEILING_DIRECTORIES`, so git cannot look above a clone.
- **A check that read errors as "no".** Five reused clones passed the download's own check:
  - four still configured as blob-filtered, though every object was present;
  - one, huggingface/trl, missing 13 objects.
  The check had taken any git error for "no filter". `verify` caught all five, and they were
  cloned again from scratch.

**Manifests.** The pins are in `data/external/corpus-manifest.jsonl`, the file `measure` and
the collectors read by default. Run 1's moved to `data/external/pilot-manifest.jsonl`.

**Old clones deleted.** The 1,351 clones from runs 1 and 2 that are not in the corpus (113 GB)
were deleted. Both runs' pins are kept, so any of them can be cloned again exactly:
`data/external/pilot-manifest.jsonl` and `data/archive/corpus-manifest-run2.jsonl`.

## Result, 6 November 2026: block 2 is done

Every number below is read from the clones on disk, with no network.

**Measure.** `measure` read every first-parent commit of all 2,000 repositories, and every `.py`
file at each commit that changed it:

- 1,704,654 commits, the number block 1 counted;
- 4,086,744 file versions;
- 361,845 files deleted or renamed away;
- 1,069,872 commits that main-line merges brought in.

Two repositories, 0xacb/viewgen and shengxinjing/it-roadmap, have no `.py` file anywhere in their
main line, though GitHub lists them as Python. They stay in the corpus with no file rows.

One git call may take 30 minutes. 1,998 repositories fit in that. In the other two, reading the
whole history with line counts and rename detection took longer:

- bitwire-it/ipblocklist rewrites lists of millions of lines in its commits;
- Jman-Github/Patch-Bundle-Registry has commits of thousands of files for rename detection to pair
  up.

Both were measured again alone, by the same code with a 12-hour limit (`--timeout`).

**A fault, found and fixed (#40).** git quotes a path that holds non-ASCII characters, as in
`"caf\303\251.py"`. `measure` then read the quoted path, which ends in `.py"`, as a file that is
not Python, and skipped it. The pilot had no such path, but the corpus does:

- 22 repositories have one in their main line, 2,385 paths in all;
- at the pins they hold 2,250 of the 451,228 `.py` files;
- in walkingddd/TgtoDrive (14 of 14 paths) and NiuTrans/Classical-Modern (6 of 6) every `.py`
  file was invisible, and in makelove/OpenCV-Python-Tutorial (305 of 366) and
  mouredev/retos-programacion-2023 (1,930 of 3,079) most were.

git now gives `measure` and both collectors every path as UTF-8 (`core.quotePath=false`), which
leaves ASCII paths exactly as they were. The 22 were measured and collected again:

- their file versions went from 94,904 to 97,663;
- the same 31,199 commits, and those marked as changing Python went from 15,909 to 18,449;
- their line counts were counted again.

Only one of the 22, 2025Emma/vibe-coding-cn, had been scanned with the old tables. It was scanned
again.

**Known, and left as they are.**

- **Symbolic links (#41).** 75 `.py` files at the pins, in 20 repositories, are symbolic links.
  Their text is the path they point to, so they never match a rule and only add to file counts.
- **Line endings (#43).** Tables written on Windows end their lines with CRLF. That matters only
  for byte-level checksums.

**Who wrote each commit.** `collect_authorship` wrote the raw rows of every non-merge commit
reachable from each pin: 2,526,327 commits in 2,000 repositories, with no failures. No label is
stored; docs/09's tiers are applied where the rows are read.

**Lines and files per commit.** `collect_churn` counts every non-merge commit's lines and files,
for the tier 3 model of docs/09. Its first pass counted 1,999 repositories, and the 22 of #40 were
counted again after the fix. bitwire-it/ipblocklist needs more than 30 minutes here too: on
6 November it was still being counted, with the 12-hour limit.

## Result, 6 November 2026: block 3

**Rule scan.** `hits --since 2020-01-01` ran the 784 rules of the nine runs over every file version
the window needs (docs/12): 3,125,921 versions in 1,996 repositories. The two long repositories of
block 2 joined the tables after the scan, and are scanned next.

**Baseline tools.** Ruff, pyupgrade and vermin read all 451,228 `.py` files at the 2,000 pins.

**A fault, found and fixed (#64).** Windows Defender took files of security projects for malware,
such as exploits and hacking tools, and blocked every read of them:

- the scan read such a file as having no matches;
- the baseline tools failed for the whole repository. Ten did, and were run again with the fix,
  which marks 15 files at their pins as unread.

Every tool now reads its files back and marks a file it cannot read, and docs/12 leaves its path
out. The tools keep their copies in `data/interim/tmp`. Once that folder is excluded from
Defender, the repositories where the scan lost a version are scanned again, and their files are
read like any other.
