r"""Idiom-analysis pipeline: a GitHub repo in, an Excel workbook out.

    python idiom-analysis/pipeline.py --repo stanfordnlp/dspy
    python idiom-analysis/pipeline.py --repo psf/requests --ref v2.32.3

STAGE ORDER (each stage depends only on the ones before it)

  1  acquire     clone the repo and PIN it to a concrete SHA
  2  discover    read package, source/test trees and the Python floor FROM the repo
  3  reference   load the vendored PEP index and Python release dates
  4  static-ast  parse every file; idiom instances with exact line spans
  5  static-ruff ruff --isolated for idioms; ruff-as-configured for compliance
  6  merge       cross-detector dedupe
  7  history     git blame at the pinned SHA -> per-line authoring dates
  8  age-fair    join instances x line dates x PEP release dates
  9  dynamic     optional: import the package and introspect live objects
 10  coverage    classify every PEP in the index as covered / excluded / residual
 11  report      raw JSON + formatted workbook

Stage 1 is what makes the whole thing reproducible: every later stage is keyed
to the pinned commit. Stage 7 is what makes it fair - without authoring dates
the tool would score a 2023 line against an idiom that shipped in 2024.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from analyzers import age_fairness as af  # noqa: E402
from analyzers import dynamic_probe, git_history, pep_coverage, static_ruff  # noqa: E402
from analyzers.acquire import acquire  # noqa: E402
from analyzers.discover import discover  # noqa: E402
from analyzers.static_ast import analyze_tree  # noqa: E402
from report.workbook import write as write_workbook  # noqa: E402
from sheets import assemble  # noqa: E402
from taxonomy import idioms as tax  # noqa: E402
from taxonomy import peps as peps_mod  # noqa: E402

DEFAULT_REPO = "stanfordnlp/dspy"


def _log(step: str, msg: str) -> None:
    print(f"[{step}] {msg}", flush=True)


def run(args) -> int:
    started = datetime.now(timezone.utc)
    workdir = Path(args.workdir).expanduser().resolve()

    # -- 1. acquire ------------------------------------------------------
    _log("1/11 acquire", f"{args.repo}  ref={args.ref or '(default branch)'}")
    repo = acquire(args.repo, workdir, ref=args.ref, refresh=args.refresh)
    _log("1/11 acquire",
         f"pinned {repo.slug}@{repo.short} ({repo.commit_date[:10]}, {repo.total_commits} commits)")

    out_dir = Path(args.out).expanduser().resolve() if args.out else (HERE / "output" / repo.out_key)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # -- 2. discover -----------------------------------------------------
    proj = discover(repo.path)
    trees = args.trees.split(",") if args.trees else proj.all_trees
    trees = [t for t in trees if (repo.path / t).exists()]
    _log("2/11 discover",
         f"package={proj.package} trees={trees} python-floor={proj.floor_str} files={proj.py_file_count}")
    for n in proj.notes:
        _log("2/11 discover", f"note: {n}")
    if not trees:
        _log("2/11 discover", "no analysable trees found - aborting")
        return 2

    floor = proj.python_floor or (3, 10)

    # -- 3. reference data ------------------------------------------------
    releases = git_history.load_release_dates(HERE / "taxonomy")
    # taxonomy/ is the vendored source of truth; output/ is transient.
    index_path = HERE / "taxonomy" / "peps_index.json"
    if not index_path.exists():
        raise FileNotFoundError(
            f"{index_path} missing - run `python refresh_reference_data.py` first")
    pep_index = pep_coverage.load_index(index_path)
    lookup = af.build_release_lookup(releases)
    threshold = af.predates_repo_threshold(lookup, repo.first_commit_date)
    thr = ".".join(map(str, threshold)) if threshold else "n/a"
    _log("3/11 reference",
         f"{len(pep_index)} PEPs, {len(lookup)} release dates, all-history threshold=Python {thr}")

    # -- 4. static AST ----------------------------------------------------
    ast_instances, file_stats, parse_errors = analyze_tree(repo.path, trees)
    rows = [{**i.to_dict(), "detector": "ast", "rule": ""} for i in ast_instances]
    _log("4/11 static-ast",
         f"{len(rows)} instances / {len(file_stats)} files / {len(parse_errors)} parse errors")

    # -- 5. static ruff ---------------------------------------------------
    ruff_rows, unsupported = static_ruff.detect_idioms(repo.path, trees)
    proj_violations, _ = static_ruff.project_violations(repo.path)
    unsuppressed = static_ruff.suppressed_violations(repo.path, trees)
    drift_files, drift_n, fmt_ok = static_ruff.format_drift(repo.path, trees)
    gates = static_ruff.gate_exit_codes(repo.path)
    rule_meta = static_ruff.rule_metadata(repo.path)
    _log("5/11 static-ruff",
         f"{len(ruff_rows)} idiom instances; {len(proj_violations)} violations as-configured, "
         f"{len(unsuppressed)} unsuppressed; {drift_n} files drifted")
    if unsupported:
        _log("5/11 static-ruff", f"rules absent from this ruff build, skipped: {', '.join(unsupported)}")

    # -- 6. merge ---------------------------------------------------------
    ast_keys = {(r["file"], r["line_start"], r["idiom_id"], r["verdict"]) for r in rows}
    kept_ruff = [r for r in ruff_rows
                 if (r["file"], r["line_start"], r["idiom_id"], r["verdict"]) not in ast_keys]
    instances = sorted(rows + kept_ruff, key=lambda r: (r["file"], r["line_start"]))
    for r in instances:
        r["tree"] = r["file"].split("/", 1)[0]
        idi = tax.get(r["idiom_id"])
        r["pep"] = idi.pep if idi else ""
        r["bucket"] = idi.bucket if idi else ""
        r["idiom_type"] = idi.idiom_type if idi else ""
    _log("6/11 merge",
         f"{len(instances)} instances ({len(rows)} ast + {len(kept_ruff)} ruff, "
         f"{len(ruff_rows) - len(kept_ruff)} overlapping ruff rows dropped)")

    # -- 7. history -------------------------------------------------------
    blame: dict[str, dict[int, str]] = {}
    blame_failures: list[dict] = []
    if args.skip_history:
        _log("7/11 history", "SKIPPED (--skip-history): age-fair scoring unavailable")
    else:
        files = sorted({r["file"] for r in instances})
        blame, blame_failures = git_history.blame_tree(repo.path, repo.commit, files)
        _log("7/11 history",
             f"blamed {len(blame)}/{len(files)} files ({len(blame_failures)} failures) at {repo.short}")

    # -- 8. age fairness ---------------------------------------------------
    def pep_version_of(idiom_id: str):
        """Version in which the idiom's MODERN form became usable.

        Defaults to the PEP's version, but an idiom may override it when the two
        differ (see Idiom.modern_since).
        """
        idi = tax.get(idiom_id)
        if idi is None:
            return None
        if idi.modern_since:
            return idi.modern_since
        p = peps_mod.get(idi.pep)
        return p.python_version if p else None

    af.annotate(instances, blame, pep_version_of, lookup, threshold)
    fair = af.score(instances)
    predates = sum(1 for i in instances if i["availability"] == af.NOT_YET)
    unknown = sum(1 for i in instances if i["availability"] == af.UNKNOWN)
    _log("8/11 age-fair",
         f"{predates} legacy instances predate their idiom (excluded from age-fair denominator); "
         f"{unknown} unknown")

    # -- 9. dynamic --------------------------------------------------------
    dyn = {"counts": {}, "findings": [], "errors": []}
    if args.skip_dynamic or not proj.package:
        _log("9/11 dynamic", "SKIPPED" + ("" if proj.package else " (no importable package found)"))
    else:
        dyn = dynamic_probe.run(proj.package, repo.path)
        if dyn.get("fatal"):
            _log("9/11 dynamic", f"could not import {proj.package}: {dyn['fatal']}")
        else:
            c = dyn["counts"]
            _log("9/11 dynamic",
                 f"modules ok={c.get('modules_ok', 0)} failed={c.get('modules_failed', 0)}, "
                 f"{len(dyn['findings'])} findings")

    # -- 10. PEP coverage ---------------------------------------------------
    cov_rows = pep_coverage.classify(
        pep_index, {i.pep for i in tax.ALL_IDIOMS}, {p.number for p in peps_mod.ALL_PEPS}, floor
    )
    cov_summary = pep_coverage.summarize(cov_rows)
    inst_per_pep = collections.Counter(i["pep"] for i in instances)
    for r in cov_rows:
        r["instances_found"] = inst_per_pep.get(r["number"], "") if r["coverage"] == "covered" else ""
    _log("10/11 coverage", " | ".join(f"{s['coverage']}={s['peps']}" for s in cov_summary))

    # -- 11. report ---------------------------------------------------------
    payload = assemble(
        repo=repo, proj=proj, trees=trees, floor=floor, started=started,
        instances=instances, file_stats=file_stats, fair=fair,
        proj_violations=proj_violations, unsuppressed=unsuppressed, rule_meta=rule_meta,
        drift_files=drift_files, drift_n=drift_n, fmt_ok=fmt_ok, gates=gates,
        dyn=dyn, cov_rows=cov_rows, cov_summary=cov_summary,
        blame_failures=blame_failures, parse_errors=parse_errors,
        unsupported=unsupported, releases=releases, threshold=threshold,
        skip_history=args.skip_history, skip_dynamic=args.skip_dynamic,
    )
    for name, data in payload["raw"].items():
        (raw_dir / f"{name}.json").write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    path, note = write_workbook(payload["sheets"], out_dir / "idiom_analysis.xlsx")
    _log("11/11 report", f"wrote {path}")
    if note:
        _log("11/11 report", note)
    print(f"\n{repo.slug}@{repo.short} | {len(instances)} instances | "
          f"{len(tax.ALL_IDIOMS)} idioms | {len(cov_rows)} PEPs classified")
    print(f"output: {out_dir}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Analyse Python idiom adoption in a GitHub repo, scored per PEP.")
    ap.add_argument("--repo", default=DEFAULT_REPO,
                    help="owner/name, a GitHub URL, or a path to an existing clone")
    ap.add_argument("--ref", default=None, help="tag, branch or SHA (default: default branch)")
    ap.add_argument("--workdir",
                    default=os.environ.get("SIM_WORKDIR", str(HERE / "work")),
                    help="where clones are cached (env: SIM_WORKDIR)")
    ap.add_argument("--out", default=None, help="output dir (default: output/<owner>__<repo>@<sha>)")
    ap.add_argument("--trees", default=None, help="comma-separated dirs to analyse (default: discovered)")
    ap.add_argument("--refresh", action="store_true", help="re-clone instead of reusing the cache")
    ap.add_argument("--skip-dynamic", action="store_true", help="skip import-and-introspect")
    ap.add_argument("--skip-history", action="store_true", help="skip git blame / age-fair scoring")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
