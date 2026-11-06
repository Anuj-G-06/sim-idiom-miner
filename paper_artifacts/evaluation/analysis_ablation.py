"""Full analysis of the 9 final runs. File-level scoring, as before.

Writes /tmp/idiom_eval/analysis.json with every number, keyed by run and release.
"""
import glob, json, os, re, sys
from collections import defaultdict
from pathlib import Path
import yaml
from ast_grep_py import SgRoot

REPO = Path(sys.argv[1]); DS = REPO / 'dataset/python'
VS = ['3.6','3.7','3.8','3.9','3.10','3.11','3.12','3.13','3.14','3.15']
ROOTS = [REPO / 'paper_artifacts', REPO / 'paper_artifacts/ablations']  # the final runs, and the noevolve (from scratch) runs
LOC = {d.name: root for root in ROOTS for d in (root / 'agent_runs').iterdir() if 'final' in d.name or 'noevolve' in d.name}
RUNS = sorted(LOC)
MODEL = lambda r: re.sub(r'-(final|noevolve)(-\d)?$', '', r)
PRICE = {'moonshotai.kimi-k2.5': (0.60, 3.00), 'zai.glm-5': (1.00, 3.20), 'anthropic.claude-sonnet-5': (2.00, 10.00)}
TAX = {x['idiom_id']: x for f in ('static', 'dynamic') for x in json.load(open(DS / f'idioms/{f}.json'))}

_roots = {}
def root(f):
    if f not in _roots: _roots[f] = SgRoot(f.read_text(), 'python').root()
    return _roots[f]

def examples(src, v):
    """idiom -> [(file, kind)] for one validation set or pydocs at one release."""
    out = defaultdict(list)
    for f in sorted((DS / src / v).glob('*/*.py')):
        kind = f.name.split('_')[0]
        if kind in ('modern', 'legacy', 'unchanged'): out[f.parent.name].append((f, kind))
    return out

def rules(run, v):
    out = []
    for f in sorted(glob.glob(str(LOC[run] / f'rules/{run}/{v}/*.yml'))):
        d = yaml.safe_load(open(f)); m = d['metadata']
        out.append(dict(id=d['id'], idiom=m['idiom_id'], kind='legacy' if m.get('legacy_from') else 'modern',
                        modern_from=str(m.get('modern_from')), legacy_from=m.get('legacy_from'),
                        config={k: d[k] for k in ('rule', 'constraints', 'utils') if k in d}))
    return out

def hits(rs, f):
    r = root(f); return {x['id'] for x in rs if r.find(x['config'])}

res = {}
for run in RUNS:
    for v in VS:
        summ = LOC[run] / f'agent_runs/{run}/{v}/summary.txt'
        ls = [l for l in summ.read_text().splitlines() if l.strip()] if summ.exists() else []
        if not (ls and ls[-1].startswith('usage') and not re.match(r'Tool #\d+: ', ls[-2])):
            continue  # release not complete
        rs = rules(run, v); by = defaultdict(list)
        for x in rs: by[x['idiom']].append(x)
        out = {'rules': len(rs), 'legacy_rules': sum(x['kind'] == 'legacy' for x in rs),
               'legacy_idioms': len({x['idiom'] for x in rs if x['kind'] == 'legacy'})}
        # modern recall on the three modern validation sets, and lookalikes flagged
        tp = n = la = ln = 0
        for src in ('ruff_tests', 'typing_tests', 'cpython_tests'):
            for i, fs in examples(src, v).items():
                mod = [x for x in by[i] if x['kind'] == 'modern']
                for f, k in fs:
                    h = bool(hits(mod, f))
                    if k == 'modern': n += 1; tp += h
                    elif k == 'unchanged': ln += 1; la += h
        out['modern'] = (tp, n); out['lookalikes'] = (la, ln)
        # legacy recall / precision on pyupgrade's tests
        tp = fp = n = 0; per = {}
        for i, fs in examples('pyupgrade_tests', v).items():
            leg = [x for x in by[i] if x['kind'] == 'legacy']
            t = sum(bool(hits(leg, f)) for f, k in fs if k == 'legacy')
            p = sum(bool(hits(leg, f)) for f, k in fs if k != 'legacy')
            nl = sum(k == 'legacy' for _, k in fs)
            tp += t; fp += p; n += nl; per[i] = (t, p, nl)
        out['legacy'] = (tp, fp, n); out['legacy_per_idiom'] = per
        # the agent's own pydocs
        pm = pl = nm = nl = 0
        for i, fs in examples('pydocs', v).items():
            for f, k in fs:
                own = [x for x in by[i] if x['kind'] == k]
                if k == 'modern': nm += 1; pm += bool(hits(own, f))
                if k == 'legacy': nl += 1; pl += bool(hits(own, f))
        out['pydocs'] = (pm, nm, pl, nl)
        # modern_from of modern rules against the idiom's release
        out['modern_from_wrong'] = sorted(f"{x['id']}:{x['modern_from']}!={TAX[x['idiom']]['introduced_in']}"
                                          for x in rs if x['kind'] == 'modern' and x['idiom'] in TAX
                                          and x['modern_from'] != TAX[x['idiom']]['introduced_in'])
        # actions and tokens from the logs
        L = [json.loads(l) for l in open(LOC[run] / f'agent_runs/{run}/{v}/tool_calls.jsonl')]
        acts = defaultdict(int)
        for e in L:
            m = re.match(r'(add|extend|repair|supersede|delete): ', e['result'])
            if e['tool'] in ('add_rule', 'modify_rule', 'delete_rule') and m: acts[m[1]] += 1
        out['actions'] = dict(acts); out['tool_calls'] = len(L)
        u = [json.loads(l[6:]) for l in open(LOC[run] / f'agent_runs/{run}/{v}/summary.txt') if l.startswith('usage ')][-1]
        pin, pout = PRICE[MODEL(run)]
        out['tokens'] = (u['inputTokens'], u['outputTokens']); out['cost'] = u['inputTokens'] * pin / 1e6 + u['outputTokens'] * pout / 1e6
        res[f'{run}|{v}'] = out
    print(run, 'done', file=sys.stderr)
json.dump(res, open('/tmp/idiom_eval/analysis_ablation.json', 'w'), indent=1)
