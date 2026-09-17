r"""Verification for the idiom-analysis pipeline.

    python verify.py                       # verify every run under output/
    python verify.py --run <output-subdir>  # verify one run

Checks structure, sheet/JSON parity, internal consistency, and Excel integrity.

EVERY workbook under output/ is checked, not just the newest. An earlier version
selected only the most recent file by mtime, and reported "all checks passed"
while a corrupt workbook written by the lock fallback sat beside it - the guard
was blind to exactly the artifact it existed to catch.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "output"

EXPECTED_SHEETS = [
    "00_README", "01_Limitations", "02_Repo_Provenance", "03_PEP_Coverage",
    "04_Coverage_Summary", "05_Idiom_Catalog", "06_Instances", "07_Idiom_Summary",
    "08_File_Scorecard", "09_Ruff_Violations", "10_Dynamic_Probes", "11_Enforcement_Gaps",
]

PARITY = [
    ("03_PEP_Coverage", "pep_coverage"), ("04_Coverage_Summary", "coverage_summary"),
    ("06_Instances", "instances"), ("07_Idiom_Summary", "summary"),
    ("08_File_Scorecard", "files"), ("09_Ruff_Violations", "violations"),
    ("10_Dynamic_Probes", "dynamic"),
]

results: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    results.append((bool(ok), name, detail))


def scan_formulas(path: Path) -> list[str]:
    """Raw-XML scan for formula/error-typed cells - the Excel-repair guard."""
    hits: list[str] = []
    with zipfile.ZipFile(path) as z:
        for part in z.namelist():
            if not part.startswith("xl/worksheets/sheet"):
                continue
            body = z.read(part).decode("utf-8", "replace")
            for f in re.findall(r"<f>([^<]*)</f>", body):
                hits.append(f"{path.name}:{part}: <f>{f[:50]}")
            for c in re.findall(r'<c[^>]*t="e"[^>]*>', body):
                hits.append(f"{path.name}:{part}: error-cell {c[:50]}")
    return hits


def verify_run(run_dir: Path) -> None:
    from openpyxl import load_workbook

    label = run_dir.name
    xlsx = sorted(run_dir.glob("*.xlsx"))
    check(bool(xlsx), f"[{label}] workbook present", f"{len(xlsx)} file(s)")
    if not xlsx:
        return

    raw = run_dir / "raw"
    for book in xlsx:
        wb = load_workbook(book)
        for name in EXPECTED_SHEETS:
            present = name in wb.sheetnames
            rows = (wb[name].max_row - 1) if present else 0
            check(present, f"[{label}/{book.stem}] sheet {name}", f"rows={rows}")

        for sheet, stem in PARITY:
            jf = raw / f"{stem}.json"
            if not jf.exists() or sheet not in wb.sheetnames:
                continue
            n_json = len(json.loads(jf.read_text(encoding="utf-8")))
            n_xl = wb[sheet].max_row - 1
            # an empty frame is written as a single placeholder row
            ok = n_json == n_xl or (n_json == 0 and n_xl == 1)
            check(ok, f"[{label}] {sheet} parity with {stem}.json", f"xlsx={n_xl} json={n_json}")

    # Excel integrity across EVERY workbook in the run
    all_hits: list[str] = []
    for book in xlsx:
        all_hits += scan_formulas(book)
    check(not all_hits, f"[{label}] no formula/error cells in any workbook",
          "; ".join(all_hits[:3]) if all_hits else f"{len(xlsx)} workbook(s) clean")

    # internal consistency
    inst_f, summ_f = raw / "instances.json", raw / "summary.json"
    if inst_f.exists() and summ_f.exists():
        inst = json.loads(inst_f.read_text(encoding="utf-8"))
        summ = json.loads(summ_f.read_text(encoding="utf-8"))
        known = {r["idiom_id"] for r in summ}
        orphan = {i["idiom_id"] for i in inst} - known
        check(not orphan, f"[{label}] no instance references an unknown idiom", str(sorted(orphan)))

        bad_span = [i for i in inst if i["line_end"] < i["line_start"]]
        check(not bad_span, f"[{label}] no instance has line_end < line_start", f"{len(bad_span)} bad")

        blank_paired = [r for r in summ
                        if r["paired"] == "yes" and (r["idiomatic_n"] + r["legacy_n"]) > 0
                        and r["adoption_pct"] == ""]
        check(not blank_paired, f"[{label}] every present paired idiom has an adoption_pct",
              f"{len(blank_paired)} blank")

        faked = [r for r in summ if r["paired"] in ("no", "legacy-only") and r["adoption_pct"] != ""]
        check(not faked, f"[{label}] unpaired/legacy-only idioms leave adoption blank",
              f"{len(faked)} faked")

        # age-fairness must never be HARSHER than the raw rate: excluding
        # predating legacy can only shrink the denominator
        worse = [r for r in summ if r["adoption_pct"] != "" and r["adoption_agefair_pct"] != ""
                 and r["adoption_agefair_pct"] < r["adoption_pct"] - 0.05]
        check(not worse, f"[{label}] age-fair adoption is never below raw adoption",
              f"{len(worse)} inverted: {[r['idiom_id'] for r in worse][:3]}")

        # a line cannot use an idiom before it existed - contradictions measure blame drift
        impossible = [i for i in inst
                      if i["verdict"] == "idiomatic" and i.get("availability") == "predates-idiom"]
        pct = (100.0 * len(impossible) / len(inst)) if inst else 0
        check(pct < 5.0, f"[{label}] blame-date contradictions under 5%",
              f"{len(impossible)}/{len(inst)} = {pct:.2f}% idiomatic-but-predating")

    # per-file scorecard must agree with the instance rows it summarises
    files_f = raw / "files.json"
    if inst_f.exists() and files_f.exists():
        import collections
        inst = json.loads(inst_f.read_text(encoding="utf-8"))
        files = json.loads(files_f.read_text(encoding="utf-8"))
        recomputed = collections.defaultdict(lambda: [0, 0])
        for i in inst:
            recomputed[i["file"]][0 if i["verdict"] == "idiomatic" else 1] += 1
        drift = [f["file"] for f in files
                 if (f["idiomatic_n"], f["legacy_n"]) != tuple(recomputed.get(f["file"], [0, 0]))]
        check(not drift, f"[{label}] File_Scorecard counts match Instances",
              f"{len(drift)} files disagree: {drift[:3]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verify idiom-analysis output")
    ap.add_argument("--run", default=None, help="verify only this output subdirectory")
    args = ap.parse_args(argv)

    if not OUTPUT.exists():
        print(f"no output directory at {OUTPUT} - run pipeline.py first")
        return 1

    runs = [OUTPUT / args.run] if args.run else [d for d in sorted(OUTPUT.iterdir()) if d.is_dir()]
    runs = [d for d in runs if d.exists() and any(d.glob("*.xlsx"))]
    if not runs:
        print(f"no runs with a workbook under {OUTPUT}")
        return 1

    # stray workbooks directly in output/ are stale artifacts, not runs
    stray = list(OUTPUT.glob("*.xlsx"))
    check(not stray, "no stale workbooks loose in output/",
          f"{[p.name for p in stray]}" if stray else "none")

    for d in runs:
        verify_run(d)

    print("=" * 78)
    passed = sum(1 for ok, _, _ in results if ok)
    for ok, name, detail in results:
        if not ok or "--v" in sys.argv:
            print(f"  {'PASS' if ok else 'FAIL'}  {name:58s} {detail}")
    print(f"  ... {passed} passed")
    print("=" * 78)
    print(f"{passed}/{len(results)} checks passed across {len(runs)} run(s)")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
