"""Per version: rules, legacy rules, and evaluate_rules coverage on pydocs."""
import os, sys, glob, re, yaml
from sim_miner.agent import rule_tools
run = sys.argv[1]
print(f"{run}\n ver rules leg | modern ex hit | legacy ex hit | idioms w/ legacy ex: covered | wrong-kind")
for v in ['3.6','3.7','3.8','3.9','3.10','3.11','3.12','3.13','3.14','3.15']:
    os.environ['PYDOCS_DIR'] = f'dataset/python/pydocs/{v}'; os.environ['RULES_DIR'] = f'dataset/python/rules/{run}/{v}'
    files = glob.glob(f'dataset/python/rules/{run}/{v}/*.yml')
    leg = sum(bool((yaml.safe_load(open(f))['metadata'] or {}).get('legacy_from')) for f in files)
    out = rule_tools.evaluate_rules()
    tot = {'modern': [0, 0], 'legacy': [0, 0]}; idl = [0, 0]
    for m in re.finditer(r'^(\S+): (\d+) of (\d+) (modern|legacy) examples', out, re.M):
        tot[m[4]][0] += int(m[2]); tot[m[4]][1] += int(m[3])
        if m[4] == 'legacy': idl[1] += 1; idl[0] += int(m[2]) > 0
    wk = len(re.findall(r'^  (modern|legacy) rule', out, re.M))
    print(f" {v:5} {len(files):4} {leg:3} | {tot['modern'][0]:4}/{tot['modern'][1]:<4} | {tot['legacy'][0]:3}/{tot['legacy'][1]:<4} | {idl[0]:2}/{idl[1]:<2} | {wk}")
