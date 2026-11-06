"""Run the tier 3 experiments of docs/09 and save what the notebook reads.

    python -m sim_miner.scripts.authorship_experiments build    --sample pilot=DIR --sample run2=DIR --out DIR
    python -m sim_miner.scripts.authorship_experiments discover --sample pilot=DIR --sample run2=DIR --out DIR
    python -m sim_miner.scripts.authorship_experiments run      --out DIR
    python -m sim_miner.scripts.authorship_experiments score    --out DIR

build writes dataset.parquet, repos.parquet and build_report.json. discover
writes discover.csv, the recurring identities and lines the catalogue misses,
for a person to read before any model is trained (E9). run reads the dataset
and writes results.pkl and the out-of-fold scores.
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..authorship import experiments as ex
from ..authorship.dataset import build_streaming, load_repos, repo_frames, save_report
from ..authorship.discover import recurring_marks
from ..corpus.authorship import load_params


def _samples(pairs: list[str]) -> dict[str, Path]:
    return {k: Path(v) for k, v in (p.split("=", 1) for p in pairs)}


def _log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def stage_build(args) -> None:
    P = load_params()
    samples = _samples(args.sample)
    # one repository at a time: the full corpus with its messages does not fit in memory at once
    df, report = build_streaming(samples, P)
    repos = load_repos(samples)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "dataset.parquet", index=False)
    repos.to_parquet(out / "repos.parquet", index=False)
    save_report(report, out / "build_report.json")
    _log(f"dataset: {len(df):,} rows; {report}")


def stage_discover(args) -> None:
    P = load_params()
    frames = (c[c["changes_py"].astype(bool)] for _, _, c in repo_frames(_samples(args.sample)))
    found = recurring_marks(frames, P, min_repos=3)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    found.to_csv(Path(args.out) / "discover.csv", index=False)
    _log(f"{len(found)} recurring identities and lines the catalogue misses")
    print(found.head(80).to_string(index=False))


def stage_run(args) -> None:
    out = Path(args.out)
    df = pd.read_parquet(out / "dataset.parquet")
    P = load_params()
    cut = pd.Timestamp(P["human_era_end"])
    sens = pd.Timestamp(P["human_era_sensitivity"][0])
    # bots out, and only the analysis window (docs/09: commits from 2020 on)
    df = ex.in_window(df[df["label"] != "bot"]).reset_index(drop=True)
    R: dict = {"seed": args.seed}
    _log(f"run on {len(df):,} non-bot Python commits")

    for design in ("A", "B"):
        d = ex.design_a(df, cut, args.seed) if design == "A" else ex.design_b(df)
        _log(f"design {design}: {len(d):,} rows, {int(d.y.sum()):,} positives, {d.full_name.nunique()} repositories")
        held, p = ex.heldout_repos(d, design, seed=args.seed)
        _log(f"  held-out repositories: AUC {held['auc']:.3f}")
        lao = ex.leave_agent_out(d, seed=args.seed)
        _log(f"  leave one agent out:\n{lao.to_string(index=False)}")
        late = ex.later_quarters(d, design, seed=args.seed)
        _log(f"  later quarters:\n{late.to_string(index=False)}")
        v = ex.verdict(held, lao, late)
        _log(f"  verdict: {v}")
        R[design] = {"heldout": held, "leave_agent_out": lao, "later_quarters": late, "verdict": v,
                     "size_matched": ex.size_matched(d, p, design)}
        d[["full_name", "commit_sha", "y", "agent", "year", "quarter"]].assign(score=p).to_parquet(
            out / f"oof_{design}.parquet", index=False)
        if not args.quick:
            R[design]["ablations"] = ex.ablations(d, seed=args.seed)
            _log(f"  ablations:\n{R[design]['ablations'].to_string(index=False)}")
            R[design]["weighting"] = ex.weighting(d, seed=args.seed)
            _log(f"  weighting:\n{R[design]['weighting'].to_string(index=False)}")
            R[design]["text"] = ex.text_challenger(d, seed=args.seed)
            _log(f"  text challenger: held-out AUC {R[design]['text']['heldout_repo_auc']:.3f}")
        if design == "A":
            R["A"]["human_era_by_year"] = ex.human_era_scores_by_year(df, d, cut, seed=args.seed)
        else:
            pu, c = ex.pu_scores(d, p)
            R["B"]["labelled_share_c"] = c
            d[["full_name", "commit_sha", "y", "agent", "year", "quarter"]].assign(score=p, p_ai=pu).to_parquet(
                out / "oof_B.parquet", index=False)
            _log(f"  share of AI commits that carry a mark, c = {c:.3f}")
        with (out / "results.pkl").open("wb") as fh:
            pickle.dump(R, fh)

    R["drift"] = ex.input_drift(df)
    if not args.quick:
        d8 = ex.design_a(df, sens, args.seed)
        held8, _ = ex.heldout_repos(d8, "A", seed=args.seed)
        R["A_cutoff_2022"] = {"heldout": held8, "human_era_by_year": ex.human_era_scores_by_year(df, d8, sens,
                                                                                              seed=args.seed)}
        _log(f"design A, cutoff 2022-11-30: held-out AUC {held8['auc']:.3f}")
    with (out / "results.pkl").open("wb") as fh:
        pickle.dump(R, fh)
    _log("done")


def stage_score(args) -> None:
    """E10, only for a design that passed: design B is used if it passed (docs/09)."""
    out = Path(args.out)
    with (out / "results.pkl").open("rb") as fh:
        R = pickle.load(fh)
    if not R["B"]["verdict"]["passes"]:
        R["E10"] = {"used": None, "reason": "design B did not pass" + (
            "; design A passed, but its scores are calibrated at even odds and give no population share"
            if R["A"]["verdict"]["passes"] else "; neither design passed")}
        _log(R["E10"]["reason"])
    else:
        df = pd.read_parquet(out / "dataset.parquet")
        df = ex.in_window(df[df["label"] != "bot"]).reset_index(drop=True)
        repos = pd.read_parquet(out / "repos.parquet")
        d_b = ex.design_b(df)
        oof = pd.read_parquet(out / "oof_B.parquet")
        assert (oof["commit_sha"].to_numpy() == d_b["commit_sha"].to_numpy()).all(), "design B rows moved"
        scores, c = ex.score_unknowns(df, d_b, oof["score"].to_numpy(), B=args.boot, seed=args.seed)
        scores.to_parquet(out / "scores_unknown.parquet", index=False)
        d = df.merge(scores[["full_name", "commit_sha", "p_ai"]], on=["full_name", "commit_sha"], how="left")
        d = d[d["when"] >= ex.AI_ERA]
        R["E10"] = {"used": "B", "c": c, "by_year": ex.population_share(d, repos, "year", seed=args.seed),
                    "by_quarter": ex.population_share(d, repos, "quarter", seed=args.seed)}
        _log(f"population share by year:\n{R['E10']['by_year'].to_string(index=False)}")
    with (out / "results.pkl").open("wb") as fh:
        pickle.dump(R, fh)


def stage_fill(args) -> None:
    """Both designs' scores for every unknown commit, for the distribution with unknown filled in."""
    out = Path(args.out)
    P = load_params()
    df = pd.read_parquet(out / "dataset.parquet")
    df = ex.in_window(df[df["label"] != "bot"]).reset_index(drop=True)
    scores, c = ex.fill_scores(df, pd.Timestamp(P["human_era_end"]), seed=args.seed)
    scores.to_parquet(out / "scores_fill.parquet", index=False)
    for design, frame in ex.fill_scores.oof.items():
        frame.to_parquet(out / f"oof_fill_{design}.parquet", index=False)
    (out / "fill.json").write_text(json.dumps({"c": c, "unknown": len(scores)}), encoding="utf-8")
    _log(f"scored {len(scores):,} unknown commits; c = {c:.3f}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["build", "discover", "run", "score", "fill"])
    ap.add_argument("--sample", action="append", default=[], help="name=DIR, in order of precedence")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--quick", action="store_true", help="the pre-registered test only")
    ap.add_argument("--boot", type=int, default=200, help="refits behind each commit's interval (docs/09: 200)")
    args = ap.parse_args(argv)
    {"build": stage_build, "discover": stage_discover, "run": stage_run, "score": stage_score, "fill": stage_fill}[args.stage](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
