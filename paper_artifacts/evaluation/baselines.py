"""Legacy detection, file level, for Python 3.10 ... 3.15: ruff and pyupgrade against the 9 final runs.

Two sets per release: pyupgrade's tests (held out) and the agent's pydocs legacy examples.
A legacy file is a positive; modern and unchanged files are negatives. A tool flags a file
for an idiom if it reports one of the idiom's codes (ruff) or rewrites the file (pyupgrade);
a run flags it if one of the idiom's legacy rules matches. Writes /tmp/idiom_eval/baselines.json.
"""
import glob, json, re, shutil, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path
import yaml
from ast_grep_py import SgRoot

REPO = Path(sys.argv[1]); DS = REPO / 'dataset/python'; RULES = Path(sys.argv[2])
VS = ['3.10', '3.11', '3.12', '3.13', '3.14', '3.15']
RUNS = sorted(p.name for p in RULES.iterdir() if 'final' in p.name)
RUFF = {
    "builtin-generics": ["UP006", "UP035"], "union-syntax": ["UP007", "UP045"],
    "typed-dict": ["UP013"], "fstring": ["UP031", "UP032"], "variadic-generics": ["UP044"],
    "type-param-defaults": ["UP043"], "deferred-annotations": ["UP037"],
    "str-affix-removal": ["FURB188"], "explicit-encoding": ["PLW1514"],
    "type-param-syntax": ["UP040", "UP046", "UP047", "UP049"], "type-alias": ["PYI026"],
    "self-type": ["PYI019"], "positional-only-params": ["PYI063"], "type-hints": ["ANN"],
    "tarfile-filter": ["S202"],
}
CODES = sorted({c for cs in RUFF.values() for c in cs})

def files(src, v):
    out = defaultdict(list)
    for f in sorted((DS / src / v).glob('*/*.py')):
        kind = f.name.split('_')[0]
        if kind in ('modern', 'legacy', 'unchanged'): out[f.parent.name].append((f, kind == 'legacy'))
    return out

def ruff(src, v):
    out = subprocess.run(['uvx', 'ruff@0.17.2', 'check', '--isolated', '--preview', '--no-cache',
                          '--target-version', 'py' + v.replace('.', ''), '--select', ','.join(CODES),
                          '--output-format', 'json', '--exit-zero', str(DS / src / v)],
                         capture_output=True, text=True, cwd='/tmp').stdout
    hits = defaultdict(set)
    for d in json.loads(out):
        if d['code']: hits[Path(d['filename']).resolve()].add(d['code'])
    return lambda i, f: any(c.startswith(p) for c in hits[f.resolve()] for p in RUFF.get(i, []))

def pyupgrade(v):
    tmp = Path(tempfile.mkdtemp())
    def flag(i, f):
        t = tmp / f'{i}_{f.name}'; shutil.copy(f, t)
        return subprocess.run(['pyupgrade', '--py' + v.replace('.', '') + '-plus', str(t)], capture_output=True).returncode == 1
    return flag

_roots = {}
def ours(run, v):
    by = defaultdict(list)
    for p in glob.glob(str(RULES / run / v / '*.yml')):
        d = yaml.safe_load(open(p)); m = d['metadata']
        if m.get('legacy_from'): by[m['idiom_id']].append({k: d[k] for k in ('rule', 'constraints', 'utils') if k in d})
    def flag(i, f):
        if f not in _roots: _roots[f] = SgRoot(f.read_text(), 'python').root()
        return any(_roots[f].find(c) for c in by[i])
    return flag

res = {}
for v in VS:
    for src in ('pyupgrade_tests', 'pydocs'):
        fs = files(src, v)
        detectors = {'ruff': ruff(src, v), 'pyupgrade': pyupgrade(v), **{r: ours(r, v) for r in RUNS}}
        for name, flag in detectors.items():
            per = {}
            for i, xs in fs.items():
                if not any(l for _, l in xs): continue
                per[i] = (sum(flag(i, f) for f, l in xs if l), sum(flag(i, f) for f, l in xs if not l), sum(l for _, l in xs))
            res[f'{name}|{src}|{v}'] = per
        print(v, src, 'done', file=sys.stderr)
json.dump(res, open('/tmp/idiom_eval/baselines.json', 'w'), indent=1)
