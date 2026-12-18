"""Table 4: the ablation at Python 3.15 (incremental vs from scratch vs one shot), per model.

    python paper_artifacts/evaluation/table4_tables.py

Writes results/table4_tables.tex (tab:ablation): needs booktabs and adjustbox, full width
(table*). One block per model, one row per arm, with:

  - IdiomBench val precision and recall per suite, from report_4c08510_val_oneshot.json
    (the same report as rq1_tables.py; its rows already pool a model's runs into a list,
    so a cell is the mean over runs). vermin/ruff are not scored on their own suites (--).
  - MetaLint detection and localization P/R on the 8 PEPs with a legacy rule, the mean over
    runs of metalint_score_S8.json.
  - Cost: mean cumulative USD to 3.15. final/noevolve come from analysis_ablation.json (the
    archived per-release cost, as in the cost figure; only runs complete over all ten
    releases count). one shot is summed from each one-shot run's log.jsonl token usage, since
    those runs are not in analysis_ablation.json.
"""

import glob
import json
import re
import statistics as st
from pathlib import Path

RES = Path(__file__).parent / "results"
RULES = Path(__file__).parents[1] / "ablations/rules"  # one-shot log.jsonl live here
VERSIONS = [f"3.{v}" for v in range(6, 16)]
MODELS = [("Sonnet 5", "anthropic.claude-sonnet-5"), ("Kimi K2.5", "moonshotai.kimi-k2.5"),
          ("GLM-5", "zai.glm-5")]
ARMS = [("final", "Incremental"), ("noevolve", "From scratch"), ("oneshot", "One shot")]
# (model prefix) -> (USD per input token, USD per output token), as in analysis_ablation.py.
PRICE = {"anthropic.claude-sonnet-5": (2.00, 10.00), "moonshotai.kimi-k2.5": (0.60, 3.00),
         "zai.glm-5": (1.00, 3.20)}
VAL_P = [("ruff_tests (modern)", "ruff"), ("vermin_tests (modern)", "vermin"),
         ("pyupgrade_tests (legacy)", "PyUp")]
VAL_R = [("ruff_tests (modern)", "ruff"), ("typing_tests (modern)", "typing"),
         ("cpython_tests (modern)", "CPython"), ("vermin_tests (modern)", "vermin"),
         ("pyupgrade_tests (legacy)", "PyUp")]


def short(x: float | None) -> str:
    return "--" if x is None else f"{x:.2f}".removeprefix("0")


def mean(value) -> float | None:
    v = value if isinstance(value, list) else [value]
    v = [x for x in v if x is not None]
    return st.mean(v) if v else None


def val_cell(grid: dict, arm_key: str, column: str, measure: str) -> str:
    row = grid[column]["rows"].get(arm_key)
    return short(mean(row[measure])) if row else "--"


def metalint_cell(scores: dict, prefix: str, arm: str, part: str, measure: str) -> str:
    keys = [k for k in scores if re.fullmatch(re.escape(f"{prefix}-{arm}") + r"(-\d+)?", k)]
    return short(mean([scores[k][part][measure] for k in keys]))


def evolving_cost() -> dict:
    """(prefix, arm) -> mean cumulative USD to 3.15, for final/noevolve (cost figure's method)."""
    costs: dict = {}
    for key, value in json.loads((RES / "analysis_ablation.json").read_text()).items():
        run, version = key.rsplit("|", 1)
        if version in VERSIONS:
            costs.setdefault(run, {})[version] = value["cost"]
    totals: dict = {}
    for run, by_version in costs.items():
        m = re.fullmatch(r"(.+)-(final|noevolve)(?:-\d+)?", run)
        if m and set(by_version) == set(VERSIONS):
            totals.setdefault((m[1], m[2]), []).append(sum(by_version.values()))
    return {k: st.mean(v) for k, v in totals.items()}


def oneshot_cost(prefix: str) -> float | None:
    in_price, out_price = PRICE[prefix]
    per_run = []
    for log in sorted(glob.glob(str(RULES / f"{prefix}-oneshot/log.jsonl"))
                      + glob.glob(str(RULES / f"{prefix}-oneshot-*/log.jsonl"))):
        usd = 0.0
        for line in Path(log).read_text().splitlines():
            u = json.loads(line)["usage"]
            usd += u["inputTokens"] / 1e6 * in_price + u["outputTokens"] / 1e6 * out_price
        per_run.append(usd)
    return st.mean(per_run) if per_run else None


def cost_cell(prefix: str, arm: str, evolving: dict) -> str:
    usd = oneshot_cost(prefix) if arm == "oneshot" else evolving.get((prefix, arm))
    return "--" if usd is None else f"\\${round(usd)}"


def main() -> None:
    report = next(x for x in json.loads((RES / "report_4c08510_val_oneshot.json").read_text())
                  if str(x["version"]) == "3.15")
    grid = report["grid"]
    scores = json.loads((RES / "metalint_score_S8.json").read_text())
    evolving = evolving_cost()

    lines = []
    for name, prefix in MODELS:
        lines.append("    \\midrule")
        lines.append(f"    \\multicolumn{{13}}{{l}}{{\\textit{{{name}}}}} \\\\")
        for arm, arm_name in ARMS:
            key = f"{prefix}-{arm}"
            cells = ([val_cell(grid, key, c, "P") for c, _ in VAL_P]
                     + [val_cell(grid, key, c, "R") for c, _ in VAL_R]
                     + [metalint_cell(scores, prefix, arm, "det", "P"),
                        metalint_cell(scores, prefix, arm, "det", "R"),
                        metalint_cell(scores, prefix, arm, "loc", "P"),
                        metalint_cell(scores, prefix, arm, "loc", "R"),
                        cost_cell(prefix, arm, evolving)])
            lines.append("    " + " & ".join([arm_name, *cells]) + r" \\")

    out = (
        "% generated by table4_tables.py; do not edit\n"
        "\\begin{table*}[t]\n  \\centering\n"
        "  \\caption{Incremental vs.\\ from scratch vs.\\ one shot at Python 3.15. IdiomBench val "
        "precision and recall per suite (a tool is not scored on its own suite, --); MetaLint "
        "detection and localization P/R on the 8 PEPs with a legacy rule; mean cumulative cost in "
        "USD. \\sysname{} rules: mean over runs.}\n"
        "  \\label{tab:ablation}\n  \\footnotesize\n  \\setlength{\\tabcolsep}{3pt}\n"
        "  \\begin{adjustbox}{max width=\\textwidth}\n"
        "  \\begin{tabular}{l ccc ccccc @{\\hspace{8pt}} cc cc @{\\hspace{8pt}} c}\n    \\toprule\n"
        "     & \\multicolumn{8}{c}{IdiomBench val} & \\multicolumn{4}{c}{MetaLint} & \\\\\n"
        "    \\cmidrule(lr){2-9} \\cmidrule(lr){10-13}\n"
        "     & \\multicolumn{3}{c}{Precision} & \\multicolumn{5}{c}{Recall}"
        " & \\multicolumn{2}{c}{Det.} & \\multicolumn{2}{c}{Loc.} & Cost \\\\\n"
        "    \\cmidrule(lr){2-4} \\cmidrule(lr){5-9} \\cmidrule(lr){10-11} \\cmidrule(lr){12-13}\n"
        "    Setting & ruff & vermin & PyUp & ruff & typing & CPython & vermin & PyUp"
        " & P & R & P & R & \\\\\n"
        + "\n".join(lines) +
        "\n    \\bottomrule\n  \\end{tabular}\n  \\end{adjustbox}\n\\end{table*}\n")
    (RES / "table4_tables.tex").write_text(out)
    print(f"wrote {RES / 'table4_tables.tex'}")


if __name__ == "__main__":
    main()
