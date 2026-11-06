"""File-level legacy detection: our runs vs ruff vs pyupgrade, per idiom."""
import json, shutil, subprocess, sys, tempfile, glob, yaml
from collections import defaultdict
from pathlib import Path
from ast_grep_py import SgRoot
REPO = Path(sys.argv[1]); DATA = REPO / sys.argv[2]; RUNS = sys.argv[3].split(",")
RUFF = {
    "builtin-generics": ["UP006", "UP035"], "union-syntax": ["UP007", "UP045"],
    "typed-dict": ["UP013"], "fstring": ["UP031", "UP032"], "variadic-generics": ["UP044"],
    "type-param-defaults": ["UP043"], "deferred-annotations": ["UP037"],
    "str-affix-removal": ["FURB188"], "explicit-encoding": ["PLW1514"],
    "type-param-syntax": ["UP040", "UP046", "UP047", "UP049"], "type-alias": ["PYI026"],
    "self-type": ["PYI019"], "positional-only-params": ["PYI063"], "type-hints": ["ANN"],
    "tarfile-filter": ["S202"],
}
files = defaultdict(list)
for f in sorted(DATA.glob("*/*.py")):
    kind = f.name.split("_")[0]
    if kind in ("legacy", "modern", "unchanged"):
        files[f.parent.name].append((f, kind == "legacy"))
def ours(run):
    rules = defaultdict(list)
    for r in glob.glob(str(REPO / f"dataset/python/rules/{run}/3.15/*.yml")):
        d = yaml.safe_load(open(r)); m = d["metadata"]
        if m.get("legacy_from"):
            rules[m["idiom_id"]].append({k: d[k] for k in ("rule", "constraints", "utils") if k in d})
    def flag(idiom, f):
        root = SgRoot(f.read_text(), "python").root()
        return any(root.find(c) for c in rules[idiom])
    return flag
def ruff_flags():
    codes = sorted({c for cs in RUFF.values() for c in cs})
    out = subprocess.run(["uvx", "ruff@0.17.2", "check", "--isolated", "--preview", "--no-cache",
                          "--target-version", "py314", "--select", ",".join(codes),
                          "--output-format", "json", "--exit-zero", str(DATA)],
                         capture_output=True, text=True, cwd="/tmp").stdout
    hits = defaultdict(set)
    for d in json.loads(out):
        if d["code"]: hits[Path(d["filename"]).resolve()].add(d["code"])
    return lambda idiom, f: any(c.startswith(p) for c in hits[f.resolve()] for p in RUFF.get(idiom, []))
def pyupgrade_flags():
    tmp = Path(tempfile.mkdtemp())
    def flag(idiom, f):
        t = tmp / f"{idiom}_{f.name}"; shutil.copy(f, t)
        return subprocess.run(["pyupgrade", "--py315-plus", str(t)], capture_output=True).returncode == 1
    return flag
tools = {r: ours(r) for r in RUNS}
tools["ruff"] = ruff_flags(); tools["pyupgrade"] = pyupgrade_flags()
res = {}
for name, flag in tools.items():
    for idiom, fs in files.items():
        tp = sum(flag(idiom, f) for f, leg in fs if leg)
        fp = sum(flag(idiom, f) for f, leg in fs if not leg)
        res[(name, idiom)] = (tp, fp)
names = list(tools)
print(f"{'idiom':24} #leg/#neg | " + " | ".join(f"{n[:16]:>16}" for n in names) + "   (recall / precision, file level)")
for idiom, fs in files.items():
    nl = sum(l for _, l in fs); nn = len(fs) - nl
    if nl == 0: continue
    cells = []
    for n in names:
        tp, fp = res[(n, idiom)]
        cells.append(f"R{tp/nl:4.0%} P{tp/(tp+fp):4.0%}" if tp + fp else f"R{tp/nl:4.0%} P   -")
    print(f"{idiom:24} {nl:4}/{nn:<4} | " + " | ".join(f"{c:>16}" for c in cells))
for n in names:
    tp = sum(res[(n, i)][0] for i in files); fp = sum(res[(n, i)][1] for i in files)
    nl = sum(l for fs in files.values() for _, l in fs)
    rs = [res[(n, i)][0] / sum(l for _, l in files[i]) for i in files if any(l for _, l in files[i])]
    print(f"  {n:34} micro R {tp/nl:4.0%}  P {tp/(tp+fp) if tp+fp else 0:4.0%}  | macro R {sum(rs)/len(rs):4.0%}")
