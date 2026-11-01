"""File-level modern detection: modern rules of the idiom on modern_* (recall) and unchanged_* (false alarms)."""
import sys, glob, yaml
from collections import defaultdict
from pathlib import Path
from ast_grep_py import SgRoot
REPO = Path(sys.argv[1]); DATA = REPO / sys.argv[2]; RUNS = sys.argv[3].split(",")
def rules(run):
    out = defaultdict(lambda: {"modern": [], "legacy": []})
    for r in glob.glob(str(REPO / f"dataset/python/rules/{run}/3.15/*.yml")):
        d = yaml.safe_load(open(r)); m = d["metadata"]
        out[m["idiom_id"]]["legacy" if m.get("legacy_from") else "modern"].append(
            {k: d[k] for k in ("rule", "constraints", "utils") if k in d})
    return out
R = {r: rules(r) for r in RUNS}
tot = {r: [0, 0, 0, 0, 0] for r in RUNS}
rows = []
for idiom_dir in sorted(p for p in DATA.iterdir() if p.is_dir()):
    i = idiom_dir.name
    mods = sorted(idiom_dir.glob("modern_*.py")); unch = sorted(idiom_dir.glob("unchanged_*.py"))
    if not mods: continue
    roots = {f: SgRoot(f.read_text(), "python").root() for f in mods + unch}
    cells = []
    for r in RUNS:
        hit = lambda f, k: any(roots[f].find(c) for c in R[r][i][k])
        tp = sum(hit(f, "modern") for f in mods); fp = sum(hit(f, "modern") for f in unch)
        lm = sum(hit(f, "legacy") for f in mods)
        t = tot[r]; t[0] += tp; t[1] += len(mods); t[2] += fp; t[3] += len(unch); t[4] += lm
        cells.append(f"{tp:3}/{len(mods):<3}")
    rows.append(f"  {i:24} " + " ".join(f"{c:>9}" for c in cells))
print("  idiom (modern recall)    " + " ".join(f"{r.split('.')[1][:9]:>9}" for r in RUNS))
print("\n".join(rows))
for r, (tp, nm, fp, nu, lm) in tot.items():
    print(f"  {r:34} modern recall {tp}/{nm} = {tp/nm:.0%}; lookalikes flagged {fp}/{nu}; modern files hit by a legacy rule {lm}")
