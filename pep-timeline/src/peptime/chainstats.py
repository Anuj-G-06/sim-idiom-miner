"""Commit chains per PEP, as sequences: burstiness, Markov structure, process variants.

    uv run python -m peptime.chainstats

A PEP's commit chain is every non-merge commit that touched its file, in
authored order. Each commit becomes an EVENT for that PEP. Following the
plan-A verdict (commit messages below the F1 bar), the event type comes from
the diff whenever the diff says something about this PEP - created, status ->
X, retargeted - and from the message category only otherwise.

Methods
-------
burstiness      B = (sigma - mu) / (sigma + mu) of inter-commit gaps
                (Goh & Barabasi 2008): -1 periodic, 0 Poisson, -> 1 bursty
event Markov    first-order transition matrix between event types
status chain    absorbing Markov chain over the collapsed status history of
                Standards Track PEPs; absorption probabilities from Draft via
                the fundamental matrix N = (I - Q)^-1, B = N R. Final and
                Superseded, Rejected and Withdrawn are absorbing. Fitted on
                all transitions and, separately, on transitions from 2010 on
                (time-homogeneity is an assumption; the two fits show how
                much it matters)
variants        frequency of complete status paths (process-mining variants)
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"

ABSORBING = ["Final", "Superseded", "Rejected", "Withdrawn"]
SNAPSHOT = pd.Timestamp("2026-09-18", tz="UTC")
TRANSIENT = ["Draft", "Accepted", "Provisional", "Deferred"]


def burstiness(ts: list[pd.Timestamp]) -> float | None:
    if len(ts) < 3:
        return None
    gaps = np.diff(np.array([t.value for t in ts], dtype="float64")) / 8.64e13  # days
    mu, sd = gaps.mean(), gaps.std()
    return float((sd - mu) / (sd + mu)) if sd + mu > 0 else None


def absorbing_chain(paths: list[list[tuple[str, str]]], since: str | None) -> dict:
    counts = defaultdict(Counter)
    for path in paths:
        for (d1, a), (d2, b) in zip(path, path[1:]):
            if since and d2 < since:
                continue
            if a in TRANSIENT:
                counts[a][b] += 1
    states = TRANSIENT + ABSORBING
    P = np.zeros((len(states), len(states)))
    for i, a in enumerate(states):
        tot = sum(counts[a][b] for b in states)
        if a in ABSORBING or tot == 0:
            P[i, i] = 1.0
            continue
        for j, b in enumerate(states):
            P[i, j] = counts[a][b] / tot
    t = len(TRANSIENT)
    Q, R = P[:t, :t], P[:t, t:]
    N = np.linalg.inv(np.eye(t) - Q)
    B = N @ R
    steps = N.sum(axis=1)
    return {
        "since": since or "all",
        "transition_counts": {a: dict(counts[a]) for a in TRANSIENT},
        "P": {a: {b: round(float(P[i, j]), 4) for j, b in enumerate(states) if P[i, j] > 0}
              for i, a in enumerate(TRANSIENT)},
        "absorption_from": {a: {b: round(float(B[i, j]), 4) for j, b in enumerate(ABSORBING)}
                            for i, a in enumerate(TRANSIENT)},
        "expected_transitions_to_absorption": {a: round(float(steps[i]), 3) for i, a in enumerate(TRANSIENT)},
    }


def main() -> int:
    commits = {c["sha"]: c for c in json.loads((DERIVED / "commits.json").read_text(encoding="utf-8"))}
    labels = json.loads((DERIVED / "commit_labels.json").read_text(encoding="utf-8"))
    chains = json.loads((DERIVED / "chains.json").read_text(encoding="utf-8"))
    idx = pd.read_json(DERIVED / "pep_index.json", dtype=False).set_index("number")
    hist = json.loads((DERIVED / "status_history.json").read_text(encoding="utf-8"))

    rows, seqs = [], []
    for pep_s, shas in chains.items():
        pep = int(pep_s)
        if pep not in idx.index:
            continue
        rec = idx.loc[pep]
        ts = [pd.Timestamp(commits[s]["authored"]) for s in shas]
        events = []
        for s in shas:
            c = commits[s]
            if any(x["pep"] == pep for x in c["created_peps"]):
                events.append("create")
            elif (st := [x for x in c["status_changes"] if x["pep"] == pep]):
                events.append(f"status: {st[0]['new']}")
            elif any(x["pep"] == pep for x in c["version_changes"]):
                events.append("retarget")
            else:
                events.append(labels.get(s, {}).get("intent", "other").replace(" (diff)", ""))
        seqs.append(events)
        decided = pd.Timestamp(rec["decided"], tz="UTC") if rec["decided"] else None
        before = sum(1 for t in ts if decided is not None and t <= decided + pd.Timedelta(days=1))
        rows.append({
            "pep": pep, "type": rec["type"], "status": rec["status"], "created": rec["created"],
            "n_commits": len(shas), "first_commit": ts[0].date().isoformat(), "last_commit": ts[-1].date().isoformat(),
            "span_days": int((ts[-1] - ts[0]).days), "burstiness": burstiness(ts),
            # equal observation window: first 730 days of the chain, only for chains
            # that started >= 730 days before the snapshot (removes the censoring confound)
            "burstiness_2y": burstiness([t for t in ts if t <= ts[0] + pd.Timedelta(days=730)])
            if ts[0] <= SNAPSHOT - pd.Timedelta(days=730) else None,
            "commits_before_decision": before if decided is not None else None,
            "distinct_committers": len({commits[s]["author"] for s in shas}),
        })
    chain_df = pd.DataFrame(rows)
    chain_df.to_csv(DERIVED / "chains_per_pep.csv", index=False)

    # event-type Markov matrix (pooled over all chains)
    trans = defaultdict(Counter)
    for ev in seqs:
        for a, b in zip(ev, ev[1:]):
            trans[a][b] += 1
    event_states = sorted({e for ev in seqs for e in ev}, key=lambda e: -sum(trans[e].values()))
    event_P = {a: {b: round(trans[a][b] / sum(trans[a].values()), 4) for b in trans[a]} for a in event_states if trans[a]}

    # status paths for Standards Track PEPs
    st_peps = idx.index[idx["type"] == "Standards Track"]
    paths = []
    for pep in st_peps:
        h = hist.get(str(pep), {}).get("Status", [])
        if h:
            paths.append([(e["date"][:10], e["value"]) for e in h])
    variants = Counter(" > ".join(v for _, v in p) for p in paths)

    b = chain_df["burstiness"].dropna()
    out = {
        "n_chains": int(len(chain_df)),
        "commits_per_pep": {k: float(v) for k, v in chain_df["n_commits"].describe(percentiles=[.1, .25, .5, .75, .9]).round(2).items()},
        "burstiness": {"n": int(len(b)), "median": round(float(b.median()), 3), "share_bursty_gt0": round(float((b > 0).mean()), 4),
                       "p25": round(float(b.quantile(.25)), 3), "p75": round(float(b.quantile(.75)), 3)},
        "burstiness_by_era": [
            {"era": f"{a}-{z}", "n": int(len(s)), "median": round(float(s.median()), 3) if len(s) else None}
            for a, z in [(1996, 2006), (2007, 2012), (2013, 2018), (2019, 2026)]
            for s in [chain_df.loc[chain_df["created"].str[:4].astype(int).between(a, z), "burstiness"].dropna()]],
        "burstiness_2y_by_era": [
            {"era": f"{a}-{z}", "n": int(len(s)), "median": round(float(s.median()), 3) if len(s) else None,
             "share_bursty_gt0": round(float((s > 0).mean()), 4) if len(s) else None}
            for a, z in [(1996, 2006), (2007, 2012), (2013, 2018), (2019, 2026)]
            for s in [chain_df.loc[chain_df["created"].str[:4].astype(int).between(a, z), "burstiness_2y"].dropna()]],
        "event_states": event_states,
        "event_P": event_P,
        "event_counts": dict(Counter(e for ev in seqs for e in ev)),
        "status_chain_all": absorbing_chain(paths, None),
        "status_chain_2010": absorbing_chain(paths, "2010-01-01"),
        "variants_top": [{"path": k, "n": v, "share": round(v / len(paths), 4)} for k, v in variants.most_common(12)],
        "n_variants": len(variants), "n_paths": len(paths),
    }
    (DERIVED / "chainstats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n_chains", "commits_per_pep", "burstiness", "burstiness_by_era", "burstiness_2y_by_era",
                                          "variants_top", "n_variants")}, indent=1))
    for key in ("status_chain_all", "status_chain_2010"):
        print(key, "absorption from Draft:", out[key]["absorption_from"]["Draft"],
              "| from Deferred:", out[key]["absorption_from"]["Deferred"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
