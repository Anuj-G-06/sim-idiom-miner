"""Run 2's draw: enumerate the population, sample it, screen floors, gate, and list every link.

docs/10-run-2.md fixes the procedure before anything is drawn; this carries it out.

    python -m sim_miner.scripts.run2_select enumerate   # the whole population, every search page
    python -m sim_miner.scripts.run2_select select      # the general sample, then the newer-floor sample
    python -m sim_miner.scripts.run2_select regate      # gate again draws rejected by a gate now off
    python -m sim_miner.scripts.run2_select review      # data/raw/run2/review.md: every link, for approval

Everything is written to data/raw/run2/ as it is decided, and a decided
repository is skipped on a rerun, so an interrupted run resumes where it
stopped. Nothing is cloned here: the gates read GitHub's metadata and the floor
screen reads three root files from raw.githubusercontent.com.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .. import paths
from ..corpus.floor import effective_floor
from ..corpus.gates import apply_gates, gate_config
from ..corpus.github import GhError, count_repos, gh_api, search_page, to_candidate
from ..corpus.measure import declared_requires_python
from ..corpus.sampling import CAP, band_expr, parse_band, split_band
from ..runconfig import load_config

OUT = paths.RAW / "run2"
BANDS = ["500..999", "1000..2499", "2500..9999", ">=10000"]
WINDOW = "pushed:>=2020-01-01"
SEED = 20261104
GENERAL_TARGET = 700
NEWER_FLOOR = 3012  # 3.12, packed as measure packs it
NEWER_TARGET = 300
REGATED = "2026-11-04"  # the file minimum turned off (docs/10-run-2.md, amendment)
# Run 1's gate pass rate in each band: survivors of the 110 drawn from it.
RUN1_PASS = {"500..999": 30 / 110, "1000..2499": 41 / 110, "2500..9999": 51 / 110, ">=10000": 66 / 110}
# The declared manifests in measure's order of precedence (floor.py, _MANIFEST_RANK).
MANIFESTS = ("pyproject.toml", "setup.cfg", "setup.py")
KEEP = ("full_name", "html_url", "default_branch", "stargazers_count", "forks_count", "created_at",
        "pushed_at", "fork", "archived", "mirror_url", "is_template", "license", "size")


# ---- pure: who is drawn, and with what chance --------------------------------------------


def band_of(stars: int) -> str:
    return "500..999" if stars < 1000 else "1000..2499" if stars < 2500 else "2500..9999" if stars < 10000 else ">=10000"


def general_draws(sizes: dict[str, int], rates: dict[str, float], target: int) -> tuple[float, dict[str, int]]:
    """One fraction f of every band, set so the expected number passing the gates is `target`."""
    f = target / sum(sizes[b] * rates[b] for b in sizes)
    return f, {b: round(f * sizes[b]) for b in sizes}


def inclusion(*, drawn: int, size: int, read: int, remainder: int) -> float:
    """Chance of selection: drawn in the general sample, or else read in the pooled remainder."""
    p = drawn / size
    return p + (1 - p) * (read / remainder if remainder else 0.0)


def chance(*, floor_at_head: int | None, drawn: int, size: int, read: int, remainder: int) -> float:
    """A repository's chance of selection, from what it is rather than the path that found it.

    One declaring 3.12 or later at HEAD could have been drawn in the general
    sample or read in the remainder; any other only drawn.
    """
    newer = floor_at_head is not None and floor_at_head >= NEWER_FLOOR
    return inclusion(drawn=drawn, size=size, read=read if newer else 0, remainder=remainder)


def gate_is_off(verdict: str, cfg: dict) -> bool:
    """A recorded rejection by a gate the current config no longer applies."""
    return verdict == "min_py_files" and cfg.get("min_py_files") is None


def latest(log) -> list[dict]:
    """Each repository's last record, in first-seen order. A re-gate appends; nothing is rewritten."""
    out: dict[str, dict] = {}
    for d in log:
        out[d["full_name"]] = d
    return list(out.values())


def newer_read(log) -> int:
    """How much of the shuffled remainder was read: everything up to the last position recorded."""
    pos = [d["position"] for d in log if d["sample"] == "newer floor"]
    return max(pos) + 1 if pos else 0


def strict_floor(texts: dict[str, str | None]) -> tuple[int | None, str | None]:
    """The floor a strict declaration states at HEAD, packed, and the file it came from.

    Only requires-python, python_requires and Poetry's python count; package
    labels are hints. The first manifest in measure's precedence that declares
    a floor wins, as it does when measure resolves sources.
    """
    for path in MANIFESTS:
        spec = declared_requires_python(texts.get(path) or "")
        floor = effective_floor(spec, []) if spec else None
        if floor:
            return floor[0] * 1000 + floor[1], path
    return None, None


# ---- I/O ------------------------------------------------------------------------------------


def _query(lo: int, hi: int | None) -> str:
    return "language:Python fork:false stars:%s %s" % (band_expr(lo, hi), WINDOW)


def _write_jsonl(path, rows) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _read_jsonl(path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def enumerate_frame() -> int:
    """Every repository in the population: each band split under the cap, every page read."""
    OUT.mkdir(parents=True, exist_ok=True)
    snapshot = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    rows: dict[str, dict] = {}
    meta = {"snapshot": snapshot, "window": WINDOW, "query": _query(0, None).replace("stars:>=0", "stars:<band>"),
            "bands": {}}
    for band in BANDS:
        lo, hi = parse_band(band)
        pieces = split_band(lo, hi, lambda a, b: count_repos(_query(a, b)))
        read = 0
        for p_lo, p_hi, n in pieces:
            for page in range(1, min(10, math.ceil(n / 100)) + 1):
                items = search_page(_query(p_lo, p_hi), page)
                for it in items:
                    rows.setdefault(it["full_name"], {**{k: it.get(k) for k in KEEP}, "band": band})
                read += len(items)
                if len(items) < 100:
                    break
        reported = sum(n for _, _, n in pieces)
        over = [[a, b, n] for a, b, n in pieces if n >= CAP]
        meta["bands"][band] = {"reported": reported, "read": read, "slices": len(pieces), "over_cap": over}
        print("  %-11s reported %6d  read %6d  in %3d slices%s" % (
            band, reported, read, len(pieces), "  OVER CAP: %s" % over if over else ""), flush=True)
    meta["unique"] = len(rows)
    _write_jsonl(OUT / "frame.jsonl", sorted(rows.values(), key=lambda r: r["full_name"]))
    (OUT / "frame.meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print("  population: %d unique repositories, snapshot %s" % (len(rows), snapshot))
    return 0


def _core_budget(floor: int = 60) -> None:
    """Wait for the core API reset rather than let a rate limit read as a failed gate."""
    try:
        core = gh_api("rate_limit")["resources"]["core"]
    except (GhError, KeyError, TypeError):
        return
    if core["remaining"] < floor:
        wait = max(0, core["reset"] - time.time()) + 5
        print("    rate limit: %d left, waiting %.0f s for the reset" % (core["remaining"], wait), flush=True)
        time.sleep(wait)


def _gate(item: dict, cfg: dict) -> tuple[str, object]:
    _core_budget()
    cand = to_candidate(item)
    if cand is None:  # the tree call failed: once more after checking the budget
        _core_budget()
        cand = to_candidate(item)
    if cand is None:
        return "unreachable", None
    if cand.committers == 0:
        # The contributor count reads 0 on ANY API failure, which the
        # committers gate would take as a real zero.
        _core_budget()
        again = to_candidate(item)
        cand = again or cand
    verdict = apply_gates(cand, cfg)
    return ("passed" if verdict.passed else verdict.failed_gate), cand


def _raw(full_name: str, branch: str, path: str) -> str | None:
    url = "https://raw.githubusercontent.com/%s/%s/%s" % (full_name, urllib.parse.quote(branch or "HEAD", safe="/"), path)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError("unread: %s" % url)


def _screen(item: dict) -> dict:
    try:
        texts = {p: _raw(item["full_name"], item["default_branch"], p) for p in MANIFESTS}
    except RuntimeError as e:
        return {"floor_at_head": None, "floor_source": None, "screen": str(e)}
    key, source = strict_floor(texts)
    return {"floor_at_head": key, "floor_source": source, "screen": "read"}


def _screen_many(items: list[dict]) -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(_screen, items))


def select() -> int:
    frame = _read_jsonl(OUT / "frame.jsonl")
    meta = json.loads((OUT / "frame.meta.json").read_text(encoding="utf-8"))
    run1 = {r["full_name"] for r in _read_jsonl(paths.CANDIDATES)}
    pop = [r for r in frame if r["full_name"] not in run1]
    sizes = Counter(r["band"] for r in pop)
    f, draws = general_draws({b: sizes[b] for b in BANDS}, RUN1_PASS, GENERAL_TARGET)

    # One seeded generator, used in a fixed order: each band's shuffle, then the
    # pooled remainder's. Lists are sorted by name first, so the frame file's
    # order cannot change the draw.
    rng = random.Random(SEED)
    by_band = {b: sorted((r for r in pop if r["band"] == b), key=lambda r: r["full_name"]) for b in BANDS}
    for b in BANDS:
        rng.shuffle(by_band[b])
    remainder = sorted((r for b in BANDS for r in by_band[b][draws[b]:]), key=lambda r: r["full_name"])
    rng.shuffle(remainder)

    cfg = gate_config(load_config(None))
    log_path = OUT / "draws.jsonl"
    done = {d["full_name"]: d for d in _read_jsonl(log_path)}
    log = log_path.open("a", encoding="utf-8")

    def record(d: dict) -> None:
        done[d["full_name"]] = d
        log.write(json.dumps(d) + "\n")
        log.flush()

    general = [(b, i, r) for b in BANDS for i, r in enumerate(by_band[b][:draws[b]])]
    print("  population %d after removing run 1's %d; f = %.4f; general draws %s" % (
        len(pop), len(run1 & {r["full_name"] for r in frame}), f, draws), flush=True)
    for n, (b, i, r) in enumerate(general, 1):
        if r["full_name"] in done:
            continue
        verdict, cand = _gate(r, cfg)
        d = {"full_name": r["full_name"], "sample": "general", "band": b, "position": i, "verdict": verdict,
             "py_files": getattr(cand, "py_files", None), "committers": getattr(cand, "committers", None),
             "license": getattr(cand, "license_spdx", None)}
        if verdict == "passed":
            d.update(_screen(r))
        record(d)
        if n % 50 == 0:
            print("    general: gated %d of %d, passed %d" % (n, len(general), sum(
                1 for x in done.values() if x["sample"] == "general" and x["verdict"] == "passed")), flush=True)
            review(in_progress="general sample: %d of %d drawn repositories gated" % (n, len(general)))

    passed = sum(1 for d in done.values() if d["sample"] == "newer floor" and d["verdict"] == "passed")
    pos = 0
    while passed < NEWER_TARGET and pos < len(remainder):
        batch = remainder[pos:pos + 64]
        fresh = [r for r in batch if r["full_name"] not in done]
        screened = dict(zip((r["full_name"] for r in fresh), _screen_many(fresh)))
        for j, r in enumerate(batch):
            if passed >= NEWER_TARGET:
                break
            if r["full_name"] in done:
                d = done[r["full_name"]]
                passed += d["verdict"] == "passed"
                continue
            s = screened[r["full_name"]]
            d = {"full_name": r["full_name"], "sample": "newer floor", "band": r["band"], "position": pos + j, **s}
            if s["floor_at_head"] and s["floor_at_head"] >= NEWER_FLOOR:
                verdict, cand = _gate(r, cfg)
                d.update(verdict=verdict, py_files=getattr(cand, "py_files", None),
                         committers=getattr(cand, "committers", None), license=getattr(cand, "license_spdx", None))
                passed += verdict == "passed"
            else:
                d["verdict"] = "floor below 3.12" if s["screen"] == "read" else "floor unread"
            record(d)
        pos += len(batch)
        print("    newer floor: read %d of %d remaining, passed %d" % (min(pos, len(remainder)), len(remainder), passed),
              flush=True)
        review(in_progress="newer-floor sample: %d of %d found so far" % (passed, NEWER_TARGET))
    log.close()

    # Chances of selection, and the survivors in run 1's candidate schema.
    # The user kept every repository read before the stop (4 November 2026),
    # so the share read is fixed by the last position, not by a count of passes.
    read = newer_read(done.values())
    by_name = {r["full_name"]: r for r in pop}
    out = []
    for d in sorted(done.values(), key=lambda d: (d["sample"], BANDS.index(d["band"]), d["position"])):
        if d["verdict"] != "passed":
            continue
        r, b = by_name[d["full_name"]], d["band"]
        row = {"repo_url": r["html_url"], "full_name": r["full_name"], "commit_sha": None,
               "default_branch": r["default_branch"], "snapshot_date": meta["snapshot"],
               "stars": r["stargazers_count"], "forks": r["forks_count"],
               "first_commit_date": (r["created_at"] or "")[:10], "last_commit_date": (r["pushed_at"] or "")[:10],
               "files_per_project": d["py_files"], "committers_per_project": d["committers"], "license": d["license"],
               "funnel_stage_admitted": "gates", "sample": d["sample"], "band": b, "position": d["position"],
               "floor_at_head": d.get("floor_at_head"), "floor_source": d.get("floor_source")}
        row["verdict_before"] = d.get("verdict_before")  # set if admitted by the re-gate
        row["p_selection"] = chance(floor_at_head=d.get("floor_at_head"), drawn=draws[b], size=sizes[b],
                                    read=read, remainder=len(remainder))
        out.append(row)
    _write_jsonl(OUT / "candidates.jsonl", out)

    funnel = {"population": len(pop), "removed_run1": len(frame) - len(pop), "f": f, "general_draws": draws,
              "band_sizes": dict(sizes), "remainder": len(remainder), "newer_floor_read": read, "gates": cfg,
              "regated": dict(Counter(d["verdict"] for d in done.values() if d.get("verdict_before"))),
              "verdicts": {s: dict(Counter(d["verdict"] for d in done.values() if d["sample"] == s))
                           for s in ("general", "newer floor")}}
    (OUT / "funnel.json").write_text(json.dumps(funnel, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(funnel["verdicts"]))
    review()
    return 0


def regate() -> int:
    """Gate again every draw rejected by a gate the config no longer applies.

    The new record is appended with the old verdict kept as verdict_before, so
    draws.jsonl still shows what each gate decided and when. A rerun skips what
    is already re-gated.
    """
    frame = {r["full_name"]: r for r in _read_jsonl(OUT / "frame.jsonl")}
    cfg = gate_config(load_config(None))
    stale = [d for d in latest(_read_jsonl(OUT / "draws.jsonl")) if gate_is_off(d["verdict"], cfg)]
    print("  re-gating %d draws rejected by a gate now off" % len(stale), flush=True)
    with (OUT / "draws.jsonl").open("a", encoding="utf-8") as log:
        for n, d in enumerate(stale, 1):
            r = frame[d["full_name"]]
            verdict, cand = _gate(r, cfg)
            new = {**d, "verdict": verdict, "verdict_before": d["verdict"], "regated": REGATED,
                   "py_files": getattr(cand, "py_files", d.get("py_files")),
                   "committers": getattr(cand, "committers", d.get("committers")),
                   "license": getattr(cand, "license_spdx", d.get("license"))}
            if verdict == "passed" and d["sample"] == "general":
                new.update(_screen(r))
            log.write(json.dumps(new) + "\n")
            log.flush()
            if n % 50 == 0 or n == len(stale):
                print("    re-gated %d of %d" % (n, len(stale)), flush=True)
    return 0


def _label(k: int | None) -> str:
    return "%d.%d" % divmod(k, 1000) if k else "none"


def review(in_progress: str | None = None) -> int:
    """data/raw/run2/review.md: every repository that passed, for approval.

    Built from draws.jsonl, so it can be written while selection is still
    running. A ticked box marks a repository to drop; a reason goes after it.
    """
    frame = {r["full_name"]: r for r in _read_jsonl(OUT / "frame.jsonl")}
    draws = [d for d in latest(_read_jsonl(OUT / "draws.jsonl")) if d["verdict"] == "passed"]
    general = [d for d in draws if d["sample"] == "general"]
    newer = sorted((d for d in draws if d["sample"] == "newer floor"), key=lambda d: d["position"])
    lines = ["# Run 2: repositories proposed for download", "",
             ("**Still selecting: %s.** This file is rewritten as it goes; ticks made now are kept only if you "
              "save a copy." % in_progress) if in_progress else "Selection is complete.", "",
             "Drawn as docs/10-run-2.md fixes; nothing has been cloned. Each line gives stars, the creation date, "
             "the last push, and the floor a strict declaration states at HEAD. **To drop a repository, tick its "
             "box (`[x]`) and write the reason after the line.**", "",
             "4 November 2026: the user kept every repository listed, all 300 of the newer-floor sample, and then "
             "turned the 30-file minimum off. Repositories marked **new** were admitted by that change and have "
             "not been approved yet.", "",
             "| star band | passed the gates |", "|---|---|"]
    for b in BANDS:
        lines.append("| %s | %d |" % (b, sum(1 for d in general if d["band"] == b)))
    lines.append("")

    def item(d, n=None):
        r = frame[d["full_name"]]
        return "%s [ ] [%s](%s) · %s stars · created %s · pushed %s · %s .py files · floor %s%s%s" % (
            "%d." % n if n else "-", r["full_name"], r["html_url"], f"{r['stargazers_count']:,}",
            (r["created_at"] or "")[:10], (r["pushed_at"] or "")[:10], f"{d['py_files']:,}",
            _label(d.get("floor_at_head")), " (%s)" % d["floor_source"] if d.get("floor_source") else "",
            " · **new**" if d.get("verdict_before") else "")

    lines += ["## General sample: %d" % len(general), ""]
    for b in BANDS:
        part = sorted((d for d in general if d["band"] == b), key=lambda d: d["position"])
        lines += ["### %s stars: %d" % (b, len(part)), ""] + [item(d) for d in part] + [""]
    lines += ["## Newer-floor sample, in shuffle order: %d" % len(newer), ""]
    lines += [item(d, n) for n, d in enumerate(newer, 1)]
    (OUT / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not in_progress:
        print("  wrote %s: %d general, %d newer floor" % (OUT / "review.md", len(general), len(newer)))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["enumerate", "select", "regate", "review", "all"])
    a = ap.parse_args(argv)
    if a.phase in ("enumerate", "all") and not (a.phase == "all" and (OUT / "frame.jsonl").exists()):
        enumerate_frame()
    if a.phase in ("select", "all"):
        select()
    if a.phase == "regate":
        regate()
        select()  # rebuilds candidates.jsonl, funnel.json and review.md from the log
    if a.phase in ("review", "all"):
        review()
    return 0


if __name__ == "__main__":
    sys.exit(main())
