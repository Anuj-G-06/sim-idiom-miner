r"""Sheet assembly - turns pipeline stage outputs into workbook sheets.

Kept separate from pipeline.py so the stage order stays readable there.

The limitations list is written by hand because limitations are judgements, not
measurements. Each one names the sheets it affects and what to do about it, and
several are now *narrower* than they used to be: cloning the repo means git
history is available, so the old "no git history" caveat is gone and age-fair
scoring exists instead.
"""

from __future__ import annotations

import collections
import platform

from analyzers import age_fairness as af
from taxonomy import idioms as tax
from taxonomy import peps as peps_mod


def _pct(a: int, b: int):
    t = a + b
    return round(100.0 * a / t, 1) if t else ""


def _limitations(repo, proj, threshold, skip_history, skip_dynamic, blame_failures, unsupported):
    thr = ".".join(map(str, threshold)) if threshold else "n/a"
    rows = [
        dict(
            id=1, area="interpretation", limitation="'Idiomatic' is partly subjective",
            deterministic="no - human judgement",
            affects="Idiom_Summary, File_Scorecard, Ruff_Violations",
            impact="PEP 8 states that consistency within a project outranks the guide. Some flagged "
                   "items are deliberate - single-letter variables carrying conventional maths "
                   "notation, or long lines holding prompt/template text where wrapping would change "
                   "the string. This tool does not measure what fraction is deliberate, and does not "
                   "claim it is most of them.",
            mitigation="Treat low adoption as a prompt to look, not a defect count. Read Instances first.",
        ),
        dict(
            id=2, area="detection", limitation="Syntax is detected, not appropriateness",
            deterministic="yes - but the QUESTION it answers is narrower than 'is this good code'",
            affects="Instances, Idiom_Summary",
            impact="The AST proves an idiom was used. It cannot tell whether it should have been, or "
                   "whether the legacy form was the better call in that context.",
            mitigation="Every row carries file and line span so the call site can be read.",
        ),
        dict(
            id=3, area="detection", limitation="A legacy form is not automatically a mistake",
            deterministic="no - human judgement",
            affects="Instances, Idiom_Summary",
            impact="typing.Callable vs collections.abc.Callable, or Optional[X] in an annotation "
                   "evaluated at runtime by pydantic, can be required rather than lazy.",
            mitigation="Review abc-imports and union-syntax rows individually; do not bulk-rewrite.",
        ),
        dict(
            id=4, area="age-fairness", limitation="git blame dates when a line was LAST TOUCHED",
            deterministic="yes - reproducible at the pinned SHA, but a proxy for authorship",
            affects="Instances.line_date, Idiom_Summary.adoption_agefair_pct",
            impact="A reformat, lint autofix or file move restamps lines with a newer date. That biases "
                   "dates NEWER, which makes 'the idiom was available' more often true - so age-fair "
                   "adoption errs toward JUDGING code rather than excusing it. It is a conservative "
                   "bias, not a neutral one.",
            mitigation="blame runs with -w -M to ignore whitespace-only changes and follow moves. "
                       "Compare adoption_pct against adoption_agefair_pct to see the size of the effect.",
        ),
        dict(
            id=5, area="age-fairness", limitation="Idiom availability is keyed to the Python RELEASE date",
            deterministic="yes - dates from the official release data on peps.python.org",
            affects="Idiom_Summary.adoption_agefair_pct",
            impact="A feature is treated as available the day its Python version shipped. In practice a "
                   "project cannot use it until it RAISES ITS FLOOR to that version, which is usually "
                   f"years later. This repo's floor is {proj.floor_str}. So age-fair adoption is still "
                   "harsher than reality for recently-released idioms.",
            mitigation="PEPs above the floor are separately marked out-of-range in PEP_Coverage and are "
                       "not scored at all.",
        ),
        dict(
            id=6, area="age-fairness", limitation="Release dates of unreleased Python versions are schedules",
            deterministic="yes - each date is tagged actual or expected in the official release data",
            affects="Idiom_Summary.adoption_agefair_pct",
            impact="Every Python version is dated by the 'X.Y.0 final' stage of "
                   "peps.python.org/api/python-releases.json. For a version not yet released that date "
                   "is the schedule, so a legacy line written before it counts as predating the idiom - "
                   "correct while the version is unreleased, but the date moves if the release slips. "
                   f"Python {thr} and below were released before this repo's first commit "
                   f"({(repo.first_commit_date or '?')[:10]}), so their idioms were available for every "
                   "line ever written.",
            mitigation="taxonomy/python_releases.json records state (actual | expected) and an independent "
                       "endoflife.date cross-check per version; verify_reference.py fails if a version the "
                       "PEP registry depends on has no date. After a release, run "
                       "`python refresh_reference_data.py --releases-only`.",
        ),
        dict(
            id=7, area="coverage", limitation="The residual PEP bucket is NOT decided automatically",
            deterministic="no - explicitly flagged as judgement",
            affects="PEP_Coverage",
            impact="PEPs that are Final, Standards Track and within the floor but unchecked land in "
                   "'residual-unchecked'. Whether such a PEP is checkable at all is a human call - "
                   "PEP 3147 (pyc directories) has no source signature, PEP 448 (unpacking) plainly "
                   "does. The tool does not pretend to decide.",
            mitigation="Every residual PEP is listed in full with deterministic='no', so what was left "
                       "out is visible rather than silently absent.",
        ),
        dict(
            id=8, area="coverage", limitation="Coverage is measured against the PEP index, not against Python",
            deterministic="yes",
            affects="PEP_Coverage",
            impact="Many idioms have no PEP at all (early return, guard clauses, naming, comprehension "
                   "style). A high PEP-coverage number does not mean the tool checks most of what makes "
                   "code idiomatic.",
            mitigation="Idiom_Catalog is the real inventory of what is checked; PEP_Coverage only maps "
                       "that inventory onto the PEP corpus.",
        ),
        dict(
            id=9, area="dynamic", limitation="Dynamic analysis only sees importable code",
            deterministic="no - depends on the environment's installed dependencies",
            affects="Dynamic_Probes",
            impact="Modules behind optional extras never import, so their classes and functions are "
                   "absent from every dynamic probe. Absence there is not evidence of health. Which "
                   "modules import depends on what happens to be installed, so this stage is the least "
                   "reproducible part of the pipeline.",
            mitigation="Each failed module is listed explicitly under module-importability. Use "
                       "--skip-dynamic for a fully deterministic run.",
        ),
        dict(
            id=10, area="dynamic", limitation="Dynamic analysis executes code, on one interpreter",
            deterministic="no",
            affects="Dynamic_Probes",
            impact=f"Importing the package runs module-level code, and results describe the interpreter "
                   f"that ran it (Python {platform.python_version()}), not the project floor "
                   f"{proj.floor_str}. Version-conditional branches are invisible.",
            mitigation="Probes run in an isolated subprocess so a bad import cannot abort the run.",
        ),
        dict(
            id=11, area="detection", limitation="Detectors are asymmetric: ruff finds only the legacy side",
            deterministic="yes",
            affects="Idiom_Summary",
            impact="Ruff emits violations, never correct usages. For idioms detected only by ruff a naive "
                   "adoption rate would be a structurally false 0%. Where a modern-side AST detector was "
                   "tractable it was written; where it was not, the idiom is marked paired='legacy-only'.",
            mitigation="legacy-only idioms show a legacy COUNT with adoption deliberately blank. "
                       "Never read a blank adoption cell as 0%.",
        ),
        dict(
            id=12, area="detection", limitation="str.format() is only counted on string literals",
            deterministic="yes",
            affects="Instances, Idiom_Summary",
            impact="'{}'.format(x) is detected; template.format(x) where template is a variable is not, "
                   "because proving the receiver is a str needs type inference this tool does not do. "
                   "string-formatting adoption is therefore a slight over-estimate.",
            mitigation="No detector covers the variable-receiver case. ruff UP032 does NOT compensate: "
                       "it carries the same string-literal restriction. To find the rest, grep for "
                       "'.format(' on module-level template or prompt constants.",
        ),
        dict(
            id=13, area="detection", limitation="Some detections are heuristic, not exact",
            deterministic="yes - but lower precision",
            affects="Instances",
            impact="dict-merge, numeric-underscores and timezone-aware-datetime are graded medium "
                   "confidence: deciding whether a bare `a | b` is a dict union or a bitwise-or would "
                   "need type inference.",
            mitigation="Instances carries a confidence column. Filter to high for the defensible subset.",
        ),
        dict(
            id=14, area="aggregation", limitation="Denominators vary enormously between idioms",
            deterministic="yes",
            affects="Idiom_Summary",
            impact="type-comparison compares every isinstance() call against a handful of type()== ones, "
                   "so it always reads near 100%. A 2-instance idiom sits in the same column as a "
                   "1200-instance one.",
            mitigation="idiomatic_n and legacy_n are shown beside every rate. Sort by legacy_n to find "
                       "real work.",
        ),
        dict(
            id=15, area="aggregation", limitation="Counts are occurrences, not sites needing change",
            deterministic="yes",
            affects="Instances, Idiom_Summary",
            impact="One os.path-heavy helper can contribute a dozen rows. legacy_n measures occurrences, "
                   "not the number of edits required.",
            mitigation="Pivot Instances by file, or read File_Scorecard, to see concentration.",
        ),
        dict(
            id=16, area="scope", limitation="Library and test code are held to different norms",
            deterministic="yes",
            affects="Instances, Idiom_Summary, File_Scorecard",
            impact="Assertions, fixtures and throwaway helpers in tests legitimately break rules that "
                   "matter in library code. Mixing them distorts every aggregate.",
            mitigation="Every instance and file row carries a `tree` column - filter to the package for "
                       "a library-only view.",
        ),
        dict(
            id=17, area="tooling", limitation="Ruff is a proxy for PEP 8, not PEP 8 itself",
            deterministic="yes - pinned to the installed ruff version",
            affects="Ruff_Violations, Idiom_Summary",
            impact="Rule coverage is an interpretation, and rules are added and REMOVED between ruff "
                   "releases. Rules the taxonomy names that this build does not support are skipped: "
                   + (", ".join(unsupported) if unsupported else "none on this run") + ".",
            mitigation="Idiom detection runs ruff --isolated so project suppressions cannot hide "
                       "evidence. The ruff version is recorded in Repo_Provenance.",
        ),
    ]
    if skip_history:
        rows.append(dict(
            id=18, area="age-fairness", limitation="THIS RUN SKIPPED git history (--skip-history)",
            deterministic="n/a",
            affects="Instances.line_date, Idiom_Summary.adoption_agefair_pct",
            impact="No authoring dates were collected, so age-fair adoption is unavailable and every "
                   "instance is scored as if its idiom had always existed.",
            mitigation="Re-run without --skip-history.",
        ))
    if blame_failures:
        rows.append(dict(
            id=19, area="age-fairness", limitation=f"blame failed for {len(blame_failures)} file(s)",
            deterministic="yes - failures are listed, not silently dropped",
            affects="Instances.availability",
            impact="Instances in those files have availability='unknown' and are excluded from the "
                   "age-fair denominator rather than assumed either way.",
            mitigation="See raw/blame_failures.json.",
        ))
    if skip_dynamic:
        rows.append(dict(
            id=20, area="dynamic", limitation="THIS RUN SKIPPED dynamic analysis (--skip-dynamic)",
            deterministic="n/a", affects="Dynamic_Probes",
            impact="No runtime probes ran, so __all__ accuracy, annotation resolvability and the "
                   "eq/hash contract were not checked.",
            mitigation="Re-run without --skip-dynamic (requires the package's dependencies installed).",
        ))
    return rows


def assemble(*, repo, proj, trees, floor, started, instances, file_stats, fair,
             proj_violations, unsuppressed, rule_meta, drift_files, drift_n, fmt_ok, gates,
             dyn, cov_rows, cov_summary, blame_failures, parse_errors, unsupported,
             releases, threshold, skip_history, skip_dynamic) -> dict:

    # ---- idiom summary (raw + age-fair) --------------------------------
    dyn_counts = collections.Counter((f["probe"], f["result"]) for f in dyn.get("findings", []))
    # Three dynamic probes COUNT their success path instead of emitting a row per
    # success (154 modules, ~700 annotations). Without injecting those counts the
    # idiomatic side is zero and the idiom publishes a structurally false 0%
    # adoption the moment a single legacy row appears.
    dc = dyn.get("counts", {})
    if dc.get("modules_ok"):
        dyn_counts[("module-importability", "idiomatic")] += dc["modules_ok"]
    if dc.get("all_names"):
        dyn_counts[("all-accuracy", "idiomatic")] += dc["all_names"] - dc.get("all_broken", 0)
    hints_ok = dc.get("hints_ok", 0) + dc.get("fn_hints_ok", 0)
    if hints_ok:
        dyn_counts[("annotation-resolvability", "idiomatic")] += hints_ok

    summary = []
    for idi in tax.ALL_IDIOMS:
        stats = fair.get(idi.id, {})
        m = stats.get("idiomatic_n", 0) + dyn_counts.get((idi.id, "idiomatic"), 0)
        legacy = stats.get("legacy_n", 0) + dyn_counts.get((idi.id, "legacy"), 0)
        fair_legacy = stats.get("legacy_fair_n", 0) + dyn_counts.get((idi.id, "legacy"), 0)
        predates = stats.get("legacy_predates_n", 0)
        unknown = stats.get("legacy_unknown_n", 0)
        pep = peps_mod.get(idi.pep)

        if not idi.paired:
            raw, agefair, verdict = "", "", ("unused" if m == 0 else "in use")
        elif idi.legacy_only:
            raw, agefair = "", ""
            verdict = f"{legacy} legacy found" if legacy else "none found"
        elif m + legacy == 0:
            raw, agefair, verdict = "", "", "not present"
        else:
            raw = _pct(m, legacy)
            agefair = _pct(m, fair_legacy)
            basis = agefair if agefair != "" else raw
            verdict = "strong" if basis >= 95 else "mixed" if basis >= 75 else "weak"

        summary.append({
            "idiom_id": idi.id, "pep": f"PEP {idi.pep}",
            "pep_title": pep.title if pep else "",
            "pep_python_version": pep.python_version if pep else "",
            "bucket": idi.bucket, "idiom_type": idi.idiom_type,
            "paired": "legacy-only" if idi.legacy_only else ("yes" if idi.paired else "no"),
            "modern_form": idi.modern, "legacy_form": idi.legacy,
            "idiomatic_n": m, "legacy_n": legacy,
            "legacy_scoreable_n": fair_legacy,
            "legacy_predates_idiom_n": predates,
            "legacy_unknown_date_n": unknown,
            "adoption_pct": raw,
            "adoption_agefair_pct": agefair,
            "agefair_delta": (round(agefair - raw, 1) if raw != "" and agefair != "" else ""),
            "verdict": verdict, "detector": idi.detector,
            "usable_at_floor": "yes" if (pep and pep.usable) else "no",
            "note": idi.note,
        })
    summary.sort(key=lambda r: (r["adoption_agefair_pct"] == "",
                                r["adoption_agefair_pct"] if r["adoption_agefair_pct"] != "" else 0,
                                -r["legacy_n"]))

    # ---- per-file scorecard (all detectors, not just AST) ---------------
    per_file = collections.defaultdict(lambda: [0, 0])
    for i in instances:
        per_file[i["file"]][0 if i["verdict"] == "idiomatic" else 1] += 1
    viol_per_file = collections.Counter(v.file for v in proj_violations)
    loc_by_file = {f["file"]: f["loc"] for f in file_stats}
    files_rows = []
    for path in sorted(set(loc_by_file) | set(per_file)):
        m, l = per_file.get(path, [0, 0])
        files_rows.append({
            "file": path, "tree": path.split("/", 1)[0], "loc": loc_by_file.get(path, ""),
            "idiomatic_n": m, "legacy_n": l, "adoption_pct": _pct(m, l),
            "ruff_violations": viol_per_file.get(path, 0),
            "format_drift": "yes" if path in drift_files else "no",
        })
    files_rows.sort(key=lambda r: (r["adoption_pct"] == "",
                                   r["adoption_pct"] if r["adoption_pct"] != "" else 101))

    # ---- violations ------------------------------------------------------
    shipped_codes = {v.code for v in proj_violations}
    def _v(v, scope):
        meta = rule_meta.get(v.code, {})
        return {"file": v.file, "line": v.line_start, "code": v.code,
                "rule": meta.get("name", ""), "linter": meta.get("linter", ""),
                "message": v.message, "fixable": "yes" if v.fixable else "no",
                "tree": v.file.split("/", 1)[0], "scope": scope}
    viol_rows = [_v(v, "as-configured") for v in proj_violations]
    viol_rows += [_v(v, "suppressed-by-config") for v in unsuppressed if v.code not in shipped_codes]

    # ---- dynamic ---------------------------------------------------------
    dyn_rows = [{"probe": f["probe"], "target": f["target"], "result": f["result"],
                 "detail": f.get("detail", ""),
                 "pep": f"PEP {tax.get(f['probe']).pep}" if tax.get(f["probe"]) else ""}
                for f in dyn.get("findings", [])]
    for k, v in sorted(dyn.get("counts", {}).items()):
        dyn_rows.append({"probe": "COUNTER", "target": k, "result": "", "detail": str(v), "pep": ""})

    # ---- provenance ------------------------------------------------------
    prov = [
        ("repository", repo.slug), ("url", repo.url),
        ("ref requested", repo.ref_requested or "(default branch)"),
        ("ref resolved", repo.ref_resolved),
        ("PINNED COMMIT", repo.commit), ("commit date", repo.commit_date),
        ("first commit date", repo.first_commit_date or "?"),
        ("commits in history", repo.total_commits),
        ("clone path", str(repo.path)), ("clone notes", "; ".join(repo.notes)),
        ("", ""),
        ("project name", proj.name or "?"), ("importable package", proj.package or "(none found)"),
        ("trees analysed", ", ".join(trees)),
        ("requires-python", proj.requires_python or "(not declared)"),
        ("python floor used", ".".join(map(str, floor))),
        ("floor source", proj.floor_source),
        ("ruff config in repo", "yes" if proj.has_ruff_config else "no"),
        ("ruff target-version", proj.ruff_target_version or "(unset)"),
        ("discovery notes", "; ".join(proj.notes) or "none"),
        ("", ""),
        ("analysis python", platform.python_version()),
        ("ruff version", static_ruff_version(repo)),
        ("idioms in taxonomy", f"{len(tax.ALL_IDIOMS)} "
                               f"({len(tax.STATIC_IDIOMS)} static / {len(tax.DYNAMIC_IDIOMS)} dynamic)"),
        ("PEPs in registry", len(peps_mod.ALL_PEPS)),
        ("PEPs classified", len(cov_rows)),
        ("age-fair threshold", "Python " + (".".join(map(str, threshold)) if threshold else "n/a")
                               + " and below predate all repo history"),
        ("history stage", "skipped" if skip_history else "ran"),
        ("dynamic stage", "skipped" if skip_dynamic else "ran"),
        ("generated (UTC)", started.strftime("%Y-%m-%d %H:%M:%S")),
    ]
    prov_rows = [{"field": k, "value": v} for k, v in prov]

    readme = [
        ("What this is", "A static + dynamic audit of Python idiom adoption in a GitHub repo, scored "
                         "per PEP. Each idiom is a (modern, legacy) pair, so the sheets report an "
                         "ADOPTION RATE rather than a raw count."),
        ("Read this first", "Limitations. Several flagged items are deliberate and the rates have real "
                            "caveats. Each limitation states whether it is deterministic."),
        ("Two adoption columns", "adoption_pct counts ALL legacy occurrences. adoption_agefair_pct "
                                 "excludes legacy lines written BEFORE the idiom existed - a line from "
                                 "2021 cannot be faulted for not using a 2023 feature. The gap between "
                                 "them is itself a finding."),
        ("Start here", "Idiom_Summary sorted by adoption_agefair_pct ascending, then Instances filtered "
                       "to the idiom you care about."),
        ("PEP coverage", "PEP_Coverage classifies every PEP in the official index as covered, "
                         "out-of-range, not-applicable, or residual-unchecked. The residual bucket is "
                         "human judgement and is flagged as such."),
        ("Reproducibility", "Every number is keyed to the PINNED COMMIT in Repo_Provenance. Re-running "
                            "with that SHA reproduces this workbook, except the dynamic stage, which "
                            "depends on installed dependencies."),
        ("Raw data", "raw/*.json alongside this file - every sheet is traceable to those records."),
    ]

    sheets = [
        {"name": "00_README", "rows": [{"field": k, "value": v} for k, v in readme],
         "wrap": True, "widths": {"field": 26, "value": 108}},
        {"name": "01_Limitations",
         "rows": _limitations(repo, proj, threshold, skip_history, skip_dynamic,
                              blame_failures, unsupported),
         "wrap": True,
         "widths": {"limitation": 44, "impact": 74, "mitigation": 62, "deterministic": 26}},
        {"name": "02_Repo_Provenance", "rows": prov_rows, "wrap": True,
         "widths": {"field": 26, "value": 96}},
        {"name": "03_PEP_Coverage", "rows": cov_rows, "wrap": False,
         "flag_columns": {"coverage": ["residual-unchecked"]},
         "widths": {"title": 60, "reason": 66}},
        {"name": "04_Coverage_Summary", "rows": cov_summary, "pct_columns": ["pct_of_index"]},
        {"name": "05_Idiom_Catalog",
         "rows": [{"idiom_id": i.id, "pep": f"PEP {i.pep}",
                   "pep_title": (peps_mod.get(i.pep).title if peps_mod.get(i.pep) else ""),
                   "bucket": i.bucket, "idiom_type": i.idiom_type,
                   "modern_form": i.modern, "legacy_form": i.legacy,
                   "paired": "legacy-only" if i.legacy_only else ("yes" if i.paired else "no"),
                   "detector": i.detector, "ruff_rules": ", ".join(i.ruff_legacy_rules),
                   "regex_reference": i.regex, "note": i.note} for i in tax.ALL_IDIOMS]},
        {"name": "06_Instances",
         "rows": [{"file": r["file"], "tree": r["tree"], "line_start": r["line_start"],
                   "line_end": r["line_end"], "idiom_id": r["idiom_id"], "pep": f"PEP {r['pep']}",
                   "bucket": r["bucket"], "idiom_type": r["idiom_type"], "verdict": r["verdict"],
                   "line_date": r.get("line_date", ""), "idiom_released": r.get("idiom_released", ""),
                   "availability": r.get("availability", ""),
                   "availability_reason": r.get("availability_reason", ""),
                   "confidence": r["confidence"], "detector": r["detector"],
                   "rule": r.get("rule", ""), "snippet": r["snippet"]} for r in instances],
         "flag_columns": {"verdict": ["legacy"], "availability": [af.NOT_YET, af.UNKNOWN]}},
        {"name": "07_Idiom_Summary", "rows": summary,
         "pct_columns": ["adoption_pct", "adoption_agefair_pct"]},
        {"name": "08_File_Scorecard", "rows": files_rows, "pct_columns": ["adoption_pct"]},
        {"name": "09_Ruff_Violations", "rows": viol_rows},
        {"name": "10_Dynamic_Probes", "rows": dyn_rows, "flag_columns": {"result": ["legacy"]}},
        {"name": "11_Enforcement_Gaps",
         "rows": _gaps(repo, proj, gates, proj_violations, unsuppressed, drift_n, fmt_ok, dyn)},
    ]

    raw = {
        "instances": [dict(r) for r in instances], "summary": summary, "files": files_rows,
        "violations": viol_rows, "dynamic": dyn_rows, "dynamic_counts": dyn.get("counts", {}),
        "pep_coverage": cov_rows, "coverage_summary": cov_summary,
        "provenance": prov_rows, "blame_failures": blame_failures,
        "parse_errors": parse_errors, "python_releases": releases,
        "unsupported_ruff_rules": unsupported,
    }
    return {"sheets": sheets, "raw": raw}


def static_ruff_version(repo) -> str:
    from analyzers import static_ruff
    try:
        return static_ruff.ruff_version(repo.path)
    except Exception:
        return "unknown"


def _gaps(repo, proj, gates, proj_violations, unsuppressed, drift_n, fmt_ok, dyn):
    c = dyn.get("counts", {})
    rows = [
        dict(finding="Lint gate passes while violations exist",
             evidence=f"ruff check --fix-only --exit-non-zero-on-fix -> exit {gates['ci_gate']}; "
                      f"plain ruff check . -> exit {gates['plain_check']} "
                      f"({len(proj_violations)} violations)",
             location="CI lint job",
             why="--fix-only only fails on AUTO-FIXABLE issues, so non-fixable violations accumulate "
                 "while CI reports green."),
        dict(finding="Formatter is not enforced",
             evidence=f"ruff format --check -> exit {gates['format_check']}; {drift_n} files would be "
                      f"reformatted, {fmt_ok} already formatted",
             location="CI + pre-commit",
             why="Neither gate runs `ruff format`, so the repo drifts from its own declared format."),
        dict(finding="Config ignore list suppresses findings",
             evidence=f"{len(proj_violations)} violations as-configured vs {len(unsuppressed)} with "
                      f"lint.ignore cleared",
             location="ruff config",
             why="Often deliberate, but it also hides exception-chaining and type-comparison "
                 "regressions."),
        dict(finding="Dynamic reachability is incomplete",
             evidence=f"{c.get('modules_ok', 0)} modules imported, {c.get('modules_failed', 0)} failed",
             location=f"{proj.package or 'package'}/",
             why="Modules behind optional extras never load, so dynamic probes cannot see them."),
    ]
    return rows
