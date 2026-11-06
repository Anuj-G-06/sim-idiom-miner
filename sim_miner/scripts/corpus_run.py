"""The corpus run of docs/11-corpus.md (#57): enumerate, draw, pin, acquire.

    python -m sim_miner.scripts.corpus_run enumerate             # the whole population, every page
    python -m sim_miner.scripts.corpus_run draw                  # licence rule, seeded proportional draw
    python -m sim_miner.scripts.corpus_run pin                   # resolve each drawn repo's HEAD, one day
    python -m sim_miner.scripts.corpus_run repin                 # move pins a force-push removed
    python -m sim_miner.scripts.corpus_run acquire --workers 4   # clone at the pin, then every blob
    python -m sim_miner.scripts.corpus_run verify --workers 8    # each clone whole, at its pin

Everything is written to data/raw/corpus/ as it is decided. pin and acquire skip what is already
done, so an interrupted run resumes. Searches keep to GitHub's 30 a minute; pins are read 50 to a
GraphQL query; clones use git, which draws on no API budget.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import shutil
import stat
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .. import paths
from ..corpus import github as gh
from ..corpus.content import backfill
from ..corpus.measure import clone, git
from ..corpus.sampling import parse_band
from .run2_select import BANDS, KEEP, _query

OUT = paths.RAW / "corpus"
SEED = 20261106
SIZE = 2000

# Licences the corpus works with: permissive licences approved by the OSI, and public-domain
# dedications. Every other group is counted in the funnel and nothing more (docs/11).
PERMISSIVE = {
    "MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "BSD-3-Clause-Clear", "BSD-2-Clause-Patent",
    "0BSD", "ISC", "Zlib", "PostgreSQL", "NCSA", "BSL-1.0", "UPL-1.0", "AFL-3.0", "MulanPSL-2.0", "PSF-2.0",
    "CC0-1.0", "Unlicense",
}
COPYLEFT = {
    "GPL-2.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.0", "LGPL-2.1", "LGPL-3.0", "MPL-2.0", "EPL-1.0", "EPL-2.0",
    "EUPL-1.1", "EUPL-1.2", "OSL-3.0", "CECILL-2.1", "Artistic-2.0",
}


def licence_group(spdx: str | None) -> str:
    if not isinstance(spdx, str) or not spdx:
        return "none"  # no licence file GitHub could find (also NaN when read through pandas)
    if spdx in PERMISSIVE:
        return "permissive"
    if spdx in COPYLEFT:
        return "copyleft"
    if spdx == "NOASSERTION":
        return "unidentified"
    return "other"


def _spdx(row: dict) -> str | None:
    lic = row.get("license")
    return lic.get("spdx_id") if isinstance(lic, dict) else lic


def _write_jsonl(path: Path, rows) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def _log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ---- enumerate --------------------------------------------------------------------------------


def _search(query: str, page: int) -> dict:
    """One results page, asked again while GitHub errs or marks the result incomplete.

    An incomplete result is a search that timed out on GitHub's side. Its count and its items can
    both be short, and on 6 November one such count made a 700-star range look smaller than a
    page, so all but its top 100 repositories were lost. Nothing incomplete is used.
    """
    path = "search/repositories?q=%s&per_page=100&page=%d&sort=stars&order=desc" % (query.replace(" ", "+"), page)
    for attempt in range(8):
        gh._throttle_search()
        try:
            d = gh.gh_api(path) or {}
        except gh.GhError as e:
            _log(f"  retry in {30 * (attempt + 1)}s after: {e}")
            time.sleep(30 * (attempt + 1))
            continue
        if not d.get("incomplete_results"):
            return d
        _log(f"  incomplete result for {query} page {page}; asking again")
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"search kept failing or coming back incomplete: {query} page {page}")


def _read_range(lo: int, hi: int | None, band: str, rows: dict, leaves: list) -> None:
    """Read every repository with stars in [lo, hi], never trusting a count to decide.

    A range is read whole only when its first page comes back short of 100. A full page means the
    range holds 100 or more, so it is split in two and each half is read the same way. A range of
    one star value cannot be split and is read to GitHub's limit of ten pages.
    """
    d = _search(_query(lo, hi), 1)
    items, n = d.get("items") or [], int(d.get("total_count") or 0)
    if len(items) < 100 and n < 100:
        found = items
    elif hi is not None and hi <= lo:
        found = list(items)
        for page in range(2, 11):
            more = _search(_query(lo, hi), page).get("items") or []
            found += more
            if len(more) < 100:
                break
    else:
        if hi is None:
            halves = [(lo, lo * 2 - 1), (lo * 2, None)]  # open top band: step up geometrically
        else:
            mid = (lo + hi) // 2
            halves = [(lo, mid), (mid + 1, hi)]
        for a, b in halves:
            _read_range(a, b, band, rows, leaves)
        return
    for it in found:
        rows.setdefault(it["full_name"], {**{k: it.get(k) for k in KEEP}, "band": band})
    leaves.append((lo, hi, n, len(found)))


def enumerate_frame(out: Path) -> int:
    """Every repository in the population, each star band read in ranges of fewer than 100."""
    out.mkdir(parents=True, exist_ok=True)
    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    rows: dict[str, dict] = {}
    meta = {"started": started, "query": _query(0, None).replace("stars:>=0", "stars:<band>"),
            "rule": "a range is read whole only when its first page holds fewer than 100", "bands": {}}
    for band in BANDS:
        lo, hi = parse_band(band)
        leaves: list = []
        _read_range(lo, hi, band, rows, leaves)
        meta["bands"][band] = {"reported": sum(x[2] for x in leaves), "read": sum(x[3] for x in leaves),
                               "ranges": len(leaves), "over_ten_pages": [list(x) for x in leaves if x[3] >= 1000]}
        _log(f"{band}: {meta['bands'][band]}")
    meta["finished"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    meta["unique"] = len(rows)
    _write_jsonl(out / "frame.jsonl", sorted(rows.values(), key=lambda r: r["full_name"]))
    (out / "frame.meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    _log(f"{len(rows)} unique repositories")
    return 0


# ---- draw -------------------------------------------------------------------------------------


def allocate(sizes: dict[str, int], total: int) -> dict[str, int]:
    """Draws per band in proportion to its size, rounded so they sum to `total` (largest remainder)."""
    N = sum(sizes.values())
    exact = {b: total * n / N for b, n in sizes.items()}
    take = {b: int(x) for b, x in exact.items()}
    for b in sorted(exact, key=lambda b: exact[b] - take[b], reverse=True)[: total - sum(take.values())]:
        take[b] += 1
    return take


def draw(size: int, seed: int) -> int:
    frame = _read_jsonl(OUT / "frame.jsonl")
    funnel: dict = {"frame": len(frame), "licence": {}, "mirrors": 0}
    eligible = []
    for r in frame:
        g = licence_group(_spdx(r))
        funnel["licence"][g] = funnel["licence"].get(g, 0) + 1
        if g != "permissive":
            continue
        if r.get("mirror_url"):
            funnel["mirrors"] += 1
            continue
        eligible.append(r)
    sizes = {b: sum(r["band"] == b for r in eligible) for b in BANDS}
    take = allocate(sizes, size)
    rng = random.Random(seed)
    order = []
    for b in BANDS:
        members = sorted((r for r in eligible if r["band"] == b), key=lambda r: r["full_name"])
        rng.shuffle(members)
        for pos, r in enumerate(members):
            order.append({**{k: r.get(k) for k in ("full_name", "band", "stargazers_count", "created_at",
                                                   "pushed_at", "archived", "is_template", "size")},
                          "spdx": _spdx(r), "position": pos, "band_size": sizes[b], "band_draws": take[b]})
    funnel.update({"eligible": len(eligible), "band_sizes": sizes, "draws": take, "seed": seed,
                   "chance": {b: take[b] / sizes[b] for b in BANDS}})
    _write_jsonl(OUT / "order.jsonl", order)
    (OUT / "funnel.json").write_text(json.dumps(funnel, indent=1) + "\n", encoding="utf-8")
    _log(json.dumps(funnel, indent=1))
    return 0


# ---- pin --------------------------------------------------------------------------------------

FIELDS = ("nameWithOwner isFork isMirror isArchived isTemplate stargazerCount pushedAt diskUsage "
          "licenseInfo { spdxId } primaryLanguage { name } defaultBranchRef { name target { oid } }")


def _lookup(names: list[str]) -> list[dict | None]:
    parts = []
    for i, n in enumerate(names):
        owner, name = n.split("/", 1)
        parts.append(f"r{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {FIELDS} }}")
    q = "query { rateLimit { remaining } " + " ".join(parts) + " }"
    for attempt in range(5):
        p = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        d = json.loads(p.stdout) if p.stdout.strip().startswith("{") else {}
        if d.get("data"):
            if (d["data"].get("rateLimit") or {}).get("remaining", 5000) < 100:
                _log("pausing ten minutes for the GraphQL budget")
                time.sleep(600)
            return [d["data"].get(f"r{i}") for i in range(len(names))]
        time.sleep(15 * (attempt + 1))
    raise RuntimeError("GraphQL lookup failed: " + (p.stderr or "")[:200])


def pin() -> int:
    """Walk each band's shuffle in order, keeping the first reachable, still-permissive repositories."""
    order = _read_jsonl(OUT / "order.jsonl")
    seen = {r["full_name"] for r in _read_jsonl(OUT / "walked.jsonl")}
    walked = _read_jsonl(OUT / "walked.jsonl")
    snapshot = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for b in BANDS:
        band = [r for r in order if r["band"] == b]
        need = band[0]["band_draws"] if band else 0
        kept = sum(1 for w in walked if w["band"] == b and w["verdict"] == "pinned")
        resolved = {w["now_name"].lower() for w in walked if w.get("now_name")}
        i = 0
        while kept < need and i < len(band):
            batch = [r for r in band[i:i + 50] if r["full_name"] not in seen]
            i += 50
            if not batch:
                continue
            for r, now in zip(batch, _lookup([r["full_name"] for r in batch])):
                w = {"full_name": r["full_name"], "band": b, "position": r["position"]}
                if not now:
                    w["verdict"] = "unreachable"
                elif now["nameWithOwner"].lower() in resolved:
                    w.update(now_name=now["nameWithOwner"], verdict="duplicate (renamed)")
                elif licence_group((now.get("licenseInfo") or {}).get("spdxId")) != "permissive":
                    w.update(now_name=now["nameWithOwner"], verdict="licence no longer permissive",
                             spdx_now=(now.get("licenseInfo") or {}).get("spdxId"))
                elif not now.get("defaultBranchRef"):
                    w.update(now_name=now["nameWithOwner"], verdict="empty repository")
                elif kept >= need:
                    w.update(now_name=now["nameWithOwner"], verdict="not needed")
                else:
                    kept += 1
                    resolved.add(now["nameWithOwner"].lower())
                    w.update(now_name=now["nameWithOwner"], verdict="pinned", snapshot_date=snapshot,
                             commit_sha=now["defaultBranchRef"]["target"]["oid"],
                             default_branch=now["defaultBranchRef"]["name"], stars=now["stargazerCount"],
                             spdx=(now.get("licenseInfo") or {}).get("spdxId"), disk_kb=now.get("diskUsage"),
                             archived=now["isArchived"], template=now["isTemplate"],
                             language=(now.get("primaryLanguage") or {}).get("name"), pushed_at=now["pushedAt"],
                             band_size=r["band_size"], band_draws=r["band_draws"])
                walked.append(w)
                seen.add(r["full_name"])
            _write_jsonl(OUT / "walked.jsonl", walked)
        _log(f"{b}: {kept} of {need} pinned, {i} of {len(band)} read")
    manifest = [w for w in walked if w["verdict"] == "pinned"]
    _write_jsonl(OUT / "manifest.jsonl", manifest)
    gb = sum(w.get("disk_kb") or 0 for w in manifest) / 1e6
    _log(f"{len(manifest)} pinned; GitHub reports {gb:.1f} GB for them")
    return 0


def repin() -> int:
    """Move a pin whose commit has left GitHub to the repository's current HEAD, on the pin day.

    GitHub answers "not our ref" when a pinned commit is no longer reachable, which a force-push
    after the pin causes. The repository stays in the corpus, as drawn; only its pin moves, and
    the old one is kept as `repinned_from`.
    """
    last: dict[str, dict] = {}
    for r in _read_jsonl(OUT / "acquired.jsonl"):
        last[r["full_name"]] = r
    gone = sorted(k for k, r in last.items() if not r["ok"] and "not our ref" in (r.get("error") or ""))
    if not gone:
        _log("no vanished pins")
        return 0
    walked = _read_jsonl(OUT / "walked.jsonl")
    by_name = {w["full_name"]: w for w in walked if w["verdict"] == "pinned"}
    snapshot = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for name, now in zip(gone, _lookup([by_name[n]["now_name"] for n in gone])):
        w = by_name[name]
        if not now or not now.get("defaultBranchRef"):
            _log(f"{name}: unreachable now, left as it is")
            continue
        sha = now["defaultBranchRef"]["target"]["oid"]
        if sha == w["commit_sha"]:
            _log(f"{name}: still at its pin on GitHub, so the failure was local; pin kept")
            continue
        w.update(repinned_from=w["commit_sha"], commit_sha=sha, snapshot_date=snapshot)
        _log(f"{name}: {w['repinned_from'][:10]} -> {sha[:10]}")
    _write_jsonl(OUT / "walked.jsonl", walked)
    _write_jsonl(OUT / "manifest.jsonl", [w for w in walked if w["verdict"] == "pinned"])
    return 0


# ---- acquire ----------------------------------------------------------------------------------


MIN_FREE_GB = 30  # stop cloning with this much disk left, for the measuring that follows


def _acquire_one(w: dict) -> dict:
    name = w["now_name"]
    free = shutil.disk_usage(paths.CACHE.parent).free / 1e9
    if free < MIN_FREE_GB:
        return {"full_name": w["full_name"], "now_name": name, "ok": False,
                "error": f"stopped: {free:.0f} GB free", "seconds": 0}
    dest = paths.CACHE / name.replace("/", "__")
    old = paths.CACHE / w["full_name"].replace("/", "__")
    if not _is_repo(dest) and _is_repo(old):
        dest = old  # cloned before under its earlier name
    t = time.time()
    try:
        if dest.exists() and not _is_repo(dest):
            # A clone killed part-way leaves a .git folder git does not accept. Taken for a clone,
            # it sent every command up to the enclosing repository (6 November): remove it.
            shutil.rmtree(dest, onerror=lambda f, p, _: (os.chmod(p, stat.S_IWRITE), f(p)))
        if not dest.exists():
            # One full clone, rather than measure.clone's blobless one followed by a refetch that
            # downloads the history a second time. --no-checkout and core.bare as measure.clone.
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                git(None, "clone", "--quiet", "--no-checkout", "https://github.com/%s.git" % name, str(dest),
                    timeout=4 * 3600)
                git(dest, "config", "core.bare", "true")
            except Exception:
                # a clone cut short would pass for a finished one on the next run
                shutil.rmtree(dest, onerror=lambda f, p, _: (os.chmod(p, stat.S_IWRITE), f(p)))
                raise
        sha = clone(name, dest, w["commit_sha"])
        backfill(dest, git)
        ok = sha == w["commit_sha"] and not _still_partial(dest)
        return {"full_name": w["full_name"], "now_name": name, "path": str(dest), "commit_sha": sha,
                "ok": ok, "error": None if ok else "pin or backfill incomplete", "seconds": round(time.time() - t)}
    except Exception as e:  # noqa: BLE001  recorded, retried on the next run
        return {"full_name": w["full_name"], "now_name": name, "path": str(dest), "ok": False,
                "error": str(e)[:300], "seconds": round(time.time() - t)}


def _is_repo(dest: Path) -> bool:
    """True when git itself takes dest/.git as a repository, not merely when the folder exists."""
    if not (dest / ".git").is_dir():
        return False
    try:
        found = git(dest, "rev-parse", "--absolute-git-dir", timeout=60).strip()
    except RuntimeError:
        return False
    return Path(found).resolve() == (dest / ".git").resolve()


def _still_partial(dest: Path) -> bool:
    """True while the blob filter or the backfill's pending flag is set (content.backfill).

    git exits 1 when no key matches, which is a full clone. Any other failure is an error, not a
    clean answer: on 6 November four clones passed as full because a failed check read as "no".
    """
    p = subprocess.run(["git", "-C", str(dest), "config", "--get-regexp",
                        "remote.origin.partialclonefilter|sim.backfill"], capture_output=True, text=True)
    if p.returncode == 0:
        return True
    if p.returncode == 1 and not p.stderr.strip():
        return False
    raise RuntimeError("git config check failed in %s: %s" % (dest, p.stderr[:200]))


def acquire(workers: int) -> int:
    manifest = _read_jsonl(OUT / "manifest.jsonl")
    last = {r["full_name"]: r for r in _read_jsonl(OUT / "acquired.jsonl")}  # the latest record wins
    done = {k for k, r in last.items() if r["ok"]}
    todo = [w for w in manifest if w["full_name"] not in done]
    _log(f"{len(done)} already acquired, {len(todo)} to go")
    with ThreadPoolExecutor(workers) as pool, (OUT / "acquired.jsonl").open("a", encoding="utf-8") as fh:
        futures = [pool.submit(_acquire_one, w) for w in todo]
        for n, f in enumerate(as_completed(futures), 1):
            r = f.result()
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            if n % 25 == 0 or not r["ok"]:
                _log(f"{n}/{len(todo)} {r['now_name']}: {'ok' if r['ok'] else r['error']}")
    last = {r["full_name"]: r for r in _read_jsonl(OUT / "acquired.jsonl")}
    _log(f"{sum(r['ok'] for r in last.values())} of {len(manifest)} acquired")
    return 0


def _verify_one(w: dict) -> dict:
    dest = paths.CACHE / w["now_name"].replace("/", "__")
    row = {"full_name": w["full_name"], "path": str(dest)}
    if not _is_repo(dest):
        return {**row, "ok": False, "error": "not a repository"}
    head = git(dest, "rev-parse", "HEAD", timeout=60).strip()
    missing = sum(1 for line in git(dest, "rev-list", "--objects", "--missing=print", w["commit_sha"],
                                    timeout=4 * 3600).splitlines() if line.startswith("?"))
    ok = head == w["commit_sha"] and not _still_partial(dest) and missing == 0
    return {**row, "ok": ok, "head": head, "missing_objects": missing,
            "error": None if ok else "head %s, %d missing objects" % (head[:10], missing)}


def verify(workers: int) -> int:
    """Every pinned repository: a repository git accepts, at its pin, with every object of its history."""
    manifest = _read_jsonl(OUT / "manifest.jsonl")
    rows = []
    with ThreadPoolExecutor(workers) as pool:
        for n, r in enumerate(as_completed([pool.submit(_verify_one, w) for w in manifest]), 1):
            rows.append(r.result())
            if not rows[-1]["ok"]:
                _log(f"FAILED {rows[-1]['full_name']}: {rows[-1]['error']}")
            if n % 250 == 0:
                _log(f"{n}/{len(manifest)} checked")
    _write_jsonl(OUT / "verified.jsonl", sorted(rows, key=lambda r: r["full_name"]))
    bad = [r for r in rows if not r["ok"]]
    _log(f"{len(rows) - len(bad)} of {len(rows)} complete at their pins; {len(bad)} not")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    # git must never look above a clone's folder for a repository: a broken clone would otherwise
    # be read, fetched into and moved as the repository that holds the data folder.
    os.environ["GIT_CEILING_DIRECTORIES"] = str(paths.CACHE.resolve())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["enumerate", "draw", "pin", "repin", "acquire", "verify"])
    ap.add_argument("--size", type=int, default=SIZE)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if a.stage == "enumerate":
        return enumerate_frame(OUT)
    if a.stage == "draw":
        return draw(a.size, a.seed)
    if a.stage == "pin":
        return pin()
    if a.stage == "repin":
        return repin()
    if a.stage == "verify":
        return verify(a.workers)
    return acquire(a.workers)


if __name__ == "__main__":
    sys.exit(main())
