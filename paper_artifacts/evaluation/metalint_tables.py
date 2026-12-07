"""LaTeX tables for the MetaLint results, from results/metalint_*.json only.

    python paper_artifacts/evaluation/metalint_tables.py

Writes results/metalint_tables.tex (booktabs). Our rows are the mean over a
model's runs with [min-max]; the LLM rows are MetaLint's released predictions,
one run each. Regenerate everything with metalint_reproduce.sh.
"""

import json
import re
import statistics as st
from pathlib import Path

RES = Path(__file__).parent / "results"
S8 = ["498", "616", "584", "572", "567", "526", "525", "557"]
PEP_NAMES = {"498": "f-strings", "616": "removeprefix", "584": "dict union", "572": "walrus",
             "567": "contextvars", "526": "variable annotations", "525": "async generators",
             "557": "dataclasses"}
LLMS = [("GPT-4.1", "gpt_4.1_preds"), ("gpt-oss-120b", "gpt_oss_120b_untrained_preds"),
        ("GPT-4o", "gpt_4o_preds"), ("o4-mini", "o4_mini_preds"), ("o3-mini", "o3_mini_preds"),
        ("Qwen3-32B (CoT)", "qwen3_32b_untrained_think_preds"),
        ("MetaLint Qwen3-4B", "qwen3_4b_dpo_run2_no_violations_0.05_400_transfer_v5_preds")]
MODELS = [("Sonnet 5", "anthropic.claude-sonnet-5"), ("Kimi K2.5", "moonshotai.kimi-k2.5"),
          ("GLM-5", "zai.glm-5")]
HUMAN = ("Annotator C (blind)", "second_annotator")


def load(name: str) -> dict:
    return json.loads((RES / name).read_text())


def runs(scores: dict, prefix: str, arm: str = "final") -> list[str]:
    return sorted(k for k in scores if re.fullmatch(re.escape(prefix) + f"-{arm}(-\\d+)?", k))


def num(x: float) -> str:
    return f"{x:.2f}"


def spread(values: list[float]) -> str:
    return f"{st.mean(values):.2f}\\,{{\\scriptsize[{min(values):.2f}--{max(values):.2f}]}}"


def table(caption: str, label: str, columns: str, header: list[str], rows: list[list[str]]) -> str:
    """A full-width table (two-column papers), shrunk only if wider than the text; needs booktabs and adjustbox."""
    body = "\n".join("    " + " & ".join(r) + r" \\" for r in rows)
    return (f"\\begin{{table*}}[t]\n  \\centering\n  \\caption{{{caption}}}\n  \\label{{{label}}}\n"
            f"  \\small\n  \\begin{{adjustbox}}{{max width=\\textwidth}}\n  \\begin{{tabular}}{{{columns}}}\n"
            f"    \\toprule\n    {' & '.join(header)} \\\\\n    \\midrule\n{body}\n    \\bottomrule\n"
            f"  \\end{{tabular}}\n  \\end{{adjustbox}}\n\\end{{table*}}\n")


def main_table(s8: dict, s15: dict) -> str:
    def cells(keys: list[str]) -> list[str]:
        get = [lambda s: s["det"]["P"], lambda s: s["det"]["R"], lambda s: s["det"]["F"],
               lambda s: s["loc"]["P"], lambda s: s["loc"]["R"], lambda s: s["loc"]["F"]]
        out = [spread([g(s8[k]) for k in keys]) if len(keys) > 1 else num(g(s8[keys[0]])) for g in get]
        for g in (lambda s: s["det"]["F"], lambda s: s["loc"]["F"]):
            vals = [g(s15[k]) for k in keys]
            out.append(spread(vals) if len(keys) > 1 else num(vals[0]))
        return out
    rows = [[HUMAN[0]] + cells([HUMAN[1]])]
    for name, prefix in MODELS:
        keys = runs(s8, prefix)
        rows.append([f"{name} rules ($n={len(keys)}$)"] + cells(keys))
    rows += [[name] + cells([key]) for name, key in LLMS]
    return table(
        "MetaLint PEP benchmark. Detection: file-level, macro over PEPs. Localization: "
        "violating lines, set overlap. The 8 PEPs are those with a legacy rule in the Sonnet "
        "runs; all 15 is MetaLint's protocol. Scored with MetaLint's own scorer.",
        "tab:metalint-main", "lcccccc|cc",
        ["", "Det P", "Det R", "Det F", "Loc P", "Loc R", "Loc F", "Det F (15)", "Loc F (15)"], rows)


def per_pep_table(s8: dict) -> str:
    son = runs(s8, MODELS[0][1])
    rows = []
    for p in S8:
        def pr(keys: list[str]) -> str:
            P = st.mean(s8[k]["per_pep"][p]["P"] for k in keys)
            R = st.mean(s8[k]["per_pep"][p]["R"] for k in keys)
            return f"{P:.2f} / {R:.2f}"
        rows.append([f"{p} {PEP_NAMES[p]}", pr(son), pr(["gpt_4.1_preds"]),
                     pr(["gpt_oss_120b_untrained_preds"]), pr(["gpt_4o_preds"]), pr([HUMAN[1]])])
    return table("Detection precision / recall per PEP (Sonnet rules: mean of runs).",
                 "tab:metalint-per-pep", "lccccc",
                 ["PEP", "Sonnet rules", "GPT-4.1", "gpt-oss-120b", "GPT-4o", "Annotator C"], rows)


def kappa_table(k8: dict, k15: dict) -> str:
    def cells(d: dict) -> list[str]:
        return [num(d["line_pooled"]), num(d["line_per_file"]), num(d["file"])]
    rows = [[f"{HUMAN[0]}, all 15 PEPs"] + cells(k15["human"]), [f"{HUMAN[0]}"] + cells(k8["human"])]
    son = runs(k8["preds"], MODELS[0][1])
    rows.append([f"Sonnet rules ($n={len(son)}$)"] + [
        spread([k8["preds"][k]["vs_gold"][m] for k in son]) for m in ("line_pooled", "line_per_file", "file")])
    rows += [[name] + cells(k8["preds"][key]["vs_gold"]) for name, key in LLMS if key in k8["preds"]]
    return table("Cohen's $\\kappa$ against MetaLint's gold, 8 PEPs (first row: all 15, "
                 "MetaLint reports 0.95). Line: per-line labels, pooled over all lines or per "
                 "row then averaged. File: presence per row.",
                 "tab:metalint-kappa", "lccc", ["", "Line (pooled)", "Line (per row)", "File"], rows)


def ablation_table(s15: dict, s12: dict) -> str:
    rows = []
    for name, prefix in MODELS:
        for arm, label in (("final", "evolving"), ("noevolve", "from scratch"), ("oneshot", "one shot")):
            keys = runs(s15, prefix, arm)
            rows.append([name if arm == "final" else "", f"{label} ($n={len(keys)}$)",
                         spread([s15[k]["det"]["F"] for k in keys]), spread([s15[k]["loc"]["F"] for k in keys]),
                         spread([s12[k]["det"]["F"] for k in keys]), spread([s12[k]["loc"]["F"] for k in keys])])
    return table("Ablation on MetaLint: F1 of the 3.15 rules of each arm, all 15 PEPs and the "
                 "12 in our taxonomy.", "tab:metalint-ablation", "llcccc",
                 ["Model", "Arm", "Det F (15)", "Loc F (15)", "Det F (12)", "Loc F (12)"], rows)


def fixes_table(fx: dict) -> str:
    tax = S8 + ["593", "487", "634", "655"]
    rows = []
    for name, prefix in MODELS:
        keys = runs(fx["runs"], prefix)
        def share(key: str, peps: list[str]) -> list[float]:
            return [sum(fx["runs"][k][p][key] for p in peps) / sum(fx["runs"][k][p]["pairs"] for p in peps)
                    for k in keys]
        rows.append([f"{name} ($n={len(keys)}$)", spread(share("modern_after", tax)),
                     spread(share("modern_before", tax)), spread(share("legacy_before", S8)),
                     spread(share("legacy_after", S8))])
    pairs12 = sum(fx["runs"][runs(fx["runs"], MODELS[0][1])[0]][p]["pairs"] for p in tax)
    pairs8 = sum(fx["runs"][runs(fx["runs"], MODELS[0][1])[0]][p]["pairs"] for p in S8)
    return table(f"Rules on MetaLint's human-written fixes: share of pairs where a rule matches "
                 f"({pairs12} pairs over 12 PEPs for modern rules, {pairs8} over 8 for legacy).",
                 "tab:metalint-fixes", "lcccc",
                 ["", "Modern on after", "Modern on before", "Legacy on before", "Legacy on after"], rows)


def main() -> None:
    s8, s12, s15 = load("metalint_score_S8.json"), load("metalint_score_S12.json"), load("metalint_score_ALL.json")
    k8, k15 = load("metalint_kappa_S8.json"), load("metalint_kappa_ALL.json")
    fx = load("metalint_fixes.json")
    tex = "\n".join([main_table(s8, s15), per_pep_table(s8), kappa_table(k8, k15),
                     ablation_table(s15, s12), fixes_table(fx)])
    (RES / "metalint_tables.tex").write_text("% generated by metalint_tables.py; do not edit\n" + tex)
    print(f"wrote {RES / 'metalint_tables.tex'}")


if __name__ == "__main__":
    main()
