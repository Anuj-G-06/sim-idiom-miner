"""Assemble the artifact: site/template.html + derived data -> site/pep-chronicle.html.

    uv run python -m peptime.build_site

Two rules keep the page honest:
* every number in the prose is a {{placeholder}} filled from FACTS, which are
  computed here from data/derived/ - an unknown placeholder is a hard error,
  so no figure can be typed by hand or left stale;
* every chart reads the embedded DATA object built here from the same files.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
RAW = ROOT / "data" / "raw"
SITE = ROOT / "site"

G4 = {"Final": "acc", "Active": "acc", "Accepted": "acc", "Provisional": "acc",
      "Rejected": "rej", "Withdrawn": "wd", "Superseded": "wd", "Draft": "open", "Deferred": "open"}


# Method and data references, each verified against its DOI resolver, publisher or
# official page on 2026-09-18. Items without a DOI link to their registered home.
REFS = [
    {"text": "Kaplan, E. L., & Meier, P. (1958). Nonparametric estimation from incomplete observations. "
             "Journal of the American Statistical Association, 53(282), 457–481.",
     "url": "https://doi.org/10.1080/01621459.1958.10501452"},
    {"text": "Aalen, O. O., & Johansen, S. (1978). An empirical transition matrix for non-homogeneous Markov chains "
             "based on censored observations. Scandinavian Journal of Statistics, 5(3), 141–150.",
     "url": "https://www.jstor.org/stable/4615704"},
    {"text": "Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scandinavian Journal of "
             "Statistics, 6(2), 65–70.", "url": "https://www.jstor.org/stable/4615733"},
    {"text": "Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. Journal of "
             "the American Statistical Association, 22(158), 209–212.",
     "url": "https://doi.org/10.1080/01621459.1927.10502953"},
    {"text": "Mann, H. B. (1945). Nonparametric tests against trend. Econometrica, 13(3), 245–259.",
     "url": "https://doi.org/10.2307/1907187"},
    {"text": "Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau. Journal of the "
             "American Statistical Association, 63(324), 1379–1389.",
     "url": "https://doi.org/10.1080/01621459.1968.10480934"},
    {"text": "Jackson, B., Scargle, J. D., Barnes, D., Arabhi, S., Alt, A., Gioumousis, P., Gwin, E., "
             "Sangtrakulcharoen, P., Tan, L., & Tsai, T. T. (2005). An algorithm for optimal partitioning of data on "
             "an interval. IEEE Signal Processing Letters, 12(2), 105–108.",
     "url": "https://doi.org/10.1109/LSP.2001.838216"},
    {"text": "Cleveland, R. B., Cleveland, W. S., McRae, J. E., & Terpenning, I. (1990). STL: A seasonal-trend "
             "decomposition procedure based on loess. Journal of Official Statistics, 6(1), 3–73.",
     "url": "https://www.scb.se/contentassets/ca21efb41fee47d293bbee5bf7be7fb3/stl-a-seasonal-trend-decomposition-procedure-based-on-loess.pdf"},
    {"text": "Wang, X., Smith, K., & Hyndman, R. (2006). Characteristic-based clustering for time series data. "
             "Data Mining and Knowledge Discovery, 13(3), 335–364. (Seasonal strength measure.)",
     "url": "https://doi.org/10.1007/s10618-005-0039-x"},
    {"text": "Monroe, B. L., Colaresi, M. P., & Quinn, K. M. (2008). Fightin' words: Lexical feature selection and "
             "evaluation for identifying the content of political conflict. Political Analysis, 16(4), 372–403.",
     "url": "https://doi.org/10.1093/pan/mpn018"},
    {"text": "Goh, K.-I., & Barabási, A.-L. (2008). Burstiness and memory in complex systems. EPL, 81(4), 48002.",
     "url": "https://doi.org/10.1209/0295-5075/81/48002"},
    {"text": "Bird, S., Klein, E., & Loper, E. (2009). Natural Language Processing with Python: Analyzing Text with "
             "the Natural Language Toolkit. O'Reilly Media. (NLTK 3.10.3 used here.)",
     "url": "https://www.nltk.org/book_1ed/"},
    {"text": "Shneiderman, B. (1996). The eyes have it: a task by data type taxonomy for information visualizations. "
             "Proceedings 1996 IEEE Symposium on Visual Languages, 336–343. This page follows its mantra, "
             "\"Overview first, zoom and filter, then details-on-demand\".",
     "url": "https://doi.org/10.1109/VL.1996.545307"},
    {"text": "Data: the PEP API (peps.json, python-releases.json, release-cycle.json).",
     "url": "https://peps.python.org/api/"},
    {"text": "Data: top-pypi-packages, \"A monthly dump of the 15,000 most-downloaded packages from PyPI\".",
     "url": "https://hugovk.dev/top-pypi-packages/"},
    {"text": "Data: PyPI JSON API, used to map each project to its declared source repository.",
     "url": "https://docs.pypi.org/api/json/"},
]


def load(name: str):
    return json.loads((DERIVED / name).read_text(encoding="utf-8"))


def pepdate(iso: str | None) -> str:
    return date.fromisoformat(iso[:10]).strftime("%d-%b-%Y") if iso else "—"


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}%"


def num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}"


def fmt_p(p: float | None) -> str:
    if p is None:
        return "—"
    if p < 0.001:
        m, e = f"{p:.1e}".split("e")
        return f"{m}×10<sup>{int(e)}</sup>"
    return f"{p:.3f}"


def main() -> int:
    L, H, N = load("layers.json"), load("hypotheses.json"), load("nlp.json")
    C, T, F, A = load("chainstats.json"), load("timeseries.json"), load("forecast.json"), load("adoption.json")
    V, corpus = load("validation.json"), load("corpus.json")
    manifest = json.loads((RAW / "MANIFEST.json").read_text(encoding="utf-8"))
    commits = load("commits.json")
    k = L["kpis"]
    peps = L["peps"]

    # ---------------------------------------------------------------- data
    years = {}
    for p in peps:
        y = int(p["created"][:4])
        if y < 2000:
            continue
        r = years.setdefault(y, {"year": y, "acc": 0, "rej": 0, "wd": 0, "open": 0})
        r[G4[p["status"]]] += 1
    snap_year = int(k["snapshot"][:4])
    yearly4 = [dict(years.get(y, {"year": y, "acc": 0, "rej": 0, "wd": 0, "open": 0}),
                    total=sum(years.get(y, {}).get(g, 0) for g in ("acc", "rej", "wd", "open")),
                    partial=(y == snap_year)) for y in range(2000, snap_year + 1)]

    rel = []
    prev_in_line: dict[str, str] = {}
    for r in sorted(L["releases"], key=lambda r: r["release_date"]):
        major = r["version"].split(".")[0]
        prev = prev_in_line.get(major)
        rec = {"v": r["version"], "date": r["release_date"], "state": r["state"], "n": r["n_shipped"],
               "peps": r["shipped_peps"], "typing": r["n_shipped_typing"], "freeze": r["feature_freeze"],
               "freeze_days": r.get("freeze_to_release_days"), "dev_days": r.get("dev_cycle_days"),
               "lag": r["median_created_to_ship_years"], "open_target": r["n_targeting_open"],
               "xcheck": r["crosscheck"], "compared": r["sources_compared"], "rm": r["release_manager"],
               "schedule_pep": r["schedule_pep"]}
        if prev and r["state"] == "actual":
            rec["line_gap_days"] = (date.fromisoformat(r["release_date"]) - date.fromisoformat(prev)).days
        if r["state"] == "actual":
            prev_in_line[major] = r["release_date"]
        rel.append(rec)
    rel.sort(key=lambda r: tuple(int(x) for x in r["v"].split(".")))

    pep_rows = [{"n": p["n"], "t": p["t"], "type": p["type"], "status": p["status"], "g": G4[p["status"]],
                 "c": p["created"], "d": p["decided"], "a": p["accepted"], "f": p["final"], "s": p["ship"],
                 "sv": p["sv"], "pv": p["pv"], "posts": p["posts"], "topics": p["topics"],
                 "au": p["authors"][:3], "nau": len(p["authors"]), "path": p["path"], "rt": p["retargets"]}
                for p in peps]

    def thin_km(pts: list[dict], tmax: float = 6.0) -> list[dict]:
        out, last = [], None
        for q in pts:
            if q["t"] > tmax:
                break
            if last is None or abs(q["s"] - last) >= 0.004 or q is pts[-1]:
                out.append({"t": q["t"], "s": q["s"], "lo": q.get("lo"), "hi": q.get("hi")})
                last = q["s"]
        return out

    lc = L["lifecycle"]
    km = {era: thin_km(pts) for era, pts in lc["km"].items()}

    cp = T["created"]
    seg1 = cp["fits"]["1.0"]["segments"]
    monthly = cp["monthly"]

    ad_meta = {m["key"]: m for m in A["idioms"]}
    paired = [m["key"] for m in A["idioms"] if m["paired"]]
    curves = {kk: A["curves"][kk] for kk in paired}
    h8rows = [{"idiom": r["idiom"], "label": ad_meta[r["idiom"]]["label"], "pep": ad_meta[r["idiom"]]["pep"],
               "release": r["release"], "median": r["km_median_years"], "users": r["users"], "n": r["n_repos"],
               "kind": ad_meta[r["idiom"]]["kind"]} for r in A["H8"]["rows"]]
    floors_head = {repo: next((f["floor"] for f in reversed(v) if f["floor"]), None) for repo, v in A["floors"].items()}
    trail = {t.get("repo"): t for t in corpus["trail"] if t.get("selected")}
    corpus_rows = [{"repo": r, "project": trail[r]["project"], "rank": trail[r]["rank"],
                    "since": trail[r]["first_commit"][:10], "floor": floors_head.get(r),
                    "first_snapshot": A["repo_windows"][r]["first"], "head": A["repo_windows"][r]["head"]}
                   for r in corpus["selected"]]

    ev_by_year = []
    for y, cnt in N["intent_by_year"].items():
        ev_by_year.append({"year": int(y),
                           "diff": cnt.get("create (diff)", 0) + cnt.get("status (diff)", 0) + cnt.get("retarget (diff)", 0),
                           "content": cnt.get("content edit", 0),
                           "meta": cnt.get("header / meta", 0) + cnt.get("infrastructure", 0),
                           "other": cnt.get("other", 0)})

    tp = {r["year"]: r for r in L["topics"]["per_year"]}
    topics3 = [{"year": y, "packaging": tp.get(y, {}).get("packaging", 0), "typing": tp.get(y, {}).get("typing", 0),
                "govrel": tp.get(y, {}).get("governance", 0) + tp.get(y, {}).get("release", 0)}
               for y in range(2000, snap_year + 1)]
    vp = {r["year"]: r for r in L["posting_venues"]["per_year"]}
    venues = [{"year": y, "mail.python.org": vp.get(y, {}).get("mail.python.org", 0),
               "discuss.python.org": vp.get(y, {}).get("discuss.python.org", 0)} for y in range(2007, snap_year + 1)]

    vol = F["volume"]
    rc = F["release_content"]
    comp = F["competing"]
    env = F["adoption"]["envelope"]
    recent_obs = {kk: F["adoption"]["curves"][kk] for kk in ("typeparams", "except_star", "match", "walrus", "union", "generics")
                  if kk in F["adoption"]["curves"]}

    hyp_rows = []
    labels = {
        "H1": "Has the yearly number of new PEPs trended up or down (2001–2025)?",
        "H2": "Has the chance that a decided Standards Track PEP is accepted changed over time?",
        "H3": "Does time from creation to decision differ across eras?",
        "H4": "Did outcomes differ before Guido's 2018 step-down vs after the first Steering Council election?",
        "H5": "Do acceptances cluster just before each release's feature freeze?",
        "H6": "Do commit messages reliably say when a PEP's status changes?",
        "H7": "Are PEPs revised more before their decision more likely to be accepted?",
        "H8": "Did newer idioms reach first use in popular packages faster than older ones?",
        "H9": "Do packages first use new syntax only once their requires-python floor allows it?",
    }
    ev = {
        "H1": f"Mann–Kendall τ = {H['H1']['tau']:.2f}; Theil–Sen +{H['H1']['theil_sen_slope_per_year']:.2f} PEPs/yr "
              f"(95% CI {H['H1']['theil_sen_ci95'][0]:.2f} to {H['H1']['theil_sen_ci95'][1]:.2f})",
        "H2": f"odds ratio {H['H2']['odds_ratio_per_decade']:.2f} per decade (95% CI {H['H2']['or_ci95'][0]:.2f}–{H['H2']['or_ci95'][1]:.2f}), n = {H['H2']['n']}",
        "H3": f"log-rank χ²(3) = {H['H3']['primary']['chi2']:.1f}; without bulk sweeps χ² = {H['H3']['without_sweep_decisions']['chi2']:.1f}",
        "H4": f"accepted {pct(H['H4']['acceptance']['bdfl_rate'])} → {pct(H['H4']['acceptance']['sc_rate'])} "
              f"(Fisher); decision time log-rank p = {H['H4']['decision_time']['p']:.3f}",
        "H5": f"{pct(H['H5']['share_in_last_quarter_of_cycle'])} of {H['H5']['n']} acceptances in the last quarter of the cycle (25% expected); KS D = {H['H5']['ks_stat']:.2f}",
        "H6": f"held-out F1 = {H['H6']['f1']:.2f} (95% CI {H['H6']['f1_ci95'][0]:.2f}–{H['H6']['f1_ci95'][1]:.2f}) vs bar 0.80",
        "H7": f"odds ratio {H['H7']['odds_ratio_per_log_unit']:.2f} per log-unit of commits (95% CI {H['H7']['or_ci95'][0]:.2f}–{H['H7']['or_ci95'][1]:.2f}); era-adjusted",
        "H8": f"Spearman ρ = {H['H8']['rho']:+.2f} across {H['H8']['n_idioms']} idioms (a positive ρ would mean slower, not faster)",
        "H9": f"{H['H9']['after_gate']} of {H['H9']['n']} first uses ({pct(H['H9']['share'])}; 95% CI {pct(H['H9']['ci95'][0])}–{pct(H['H9']['ci95'][1])})",
    }
    pkey = {"H1": "H1", "H2": "H2", "H3": "H3", "H4": "H4a", "H5": "H5", "H7": "H7", "H8": "H8", "H9": "H9"}
    for h in ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9"):
        hol = H["holm"].get(pkey.get(h, ""), {})
        hyp_rows.append({"id": h, "q": labels[h], "supported": H[h]["supported"], "evidence": ev[h],
                         "p": fmt_p(hol.get("p_raw")) if hol else "—", "ph": fmt_p(hol.get("p_holm")) if hol else "—",
                         "raw_differs": H[h].get("verdict_differs_under_raw_p")})

    sources = [{"file": s["file"], "url": s["final_url"], "fetched": s["fetched_at_utc"], "bytes": s["bytes"],
                "sha": s["sha256"]} for s in manifest["sources"]]

    DATA = {
        "snapshot": k["snapshot"], "yearly": yearly4, "releases": rel, "peps": pep_rows,
        "early_peps": [{"n": p["n"], "t": p["t"], "c": p["created"]} for p in peps if int(p["created"][:4]) < 2000],
        "stages": lc["stages_shipped"], "km": km, "km_medians": lc["km_medians"],
        "cohorts": L["outcomes_by_cohort"],
        "fates": {"2010": C["status_chain_2010"]["absorption_from"], "all": C["status_chain_all"]["absorption_from"]},
        "variants": C["variants_top"][:8], "n_paths": C["n_paths"], "n_variants": C["n_variants"],
        "freeze": {"deciles": H["H5"]["histogram_deciles"], "n": H["H5"]["n"]},
        "monthly": monthly, "segments": seg1, "cp_fits": {m: [c["month"] for c in f["change_points"]] for m, f in cp["fits"].items()},
        "cp_rates": {m: [s["per_year"] for s in f["segments"]] for m, f in cp["fits"].items()},
        "season": T["seasonality_created"],
        "authors": L["authors"]["per_year"], "top_authors": L["authors"]["top"],
        "venues": venues, "topics": topics3,
        "fw_status": [{"w": r["lemma"], "z": r["z"], "a": r["docs_status"], "b": r["docs_other"]} for r in N["fightin_words_status_dev"][:12]],
        "fw_other": [{"w": r["lemma"], "z": r["z"], "a": r["docs_status"], "b": r["docs_other"]} for r in N["fightin_words_other_dev"][:8]],
        "named": [{"cls": c, **v} for c, v in sorted(N["class_named_holdout"].items(), key=lambda kv: -kv[1]["share"])],
        "events": ev_by_year,
        "burst": {"full": C["burstiness_by_era"], "two_year": C["burstiness_2y_by_era"]},
        "adoption": {"meta": ad_meta, "paired": paired, "curves": curves, "h8": h8rows,
                     "h9": H["H9"], "corpus": corpus_rows},
        "forecast": {"annual": vol["annual_counts"], "now": vol["nowcast_2026"], "f2027": vol["forecast_2027"],
                     "best": vol["best_model"], "mae": vol["model_mae_2012_2025"],
                     "naive_bt": vol["backtest_rows"][vol["best_model"]],
                     "nowcast_bt": [{"year": r["year"], "actual": r["actual"], "point": r["point"]} for r in vol["nowcast_backtest"]["rows"]],
                     "rc": {t: {"targeting": v["targeting_now"], "forecast": v["forecast_shipped"],
                                "interval": v["interval_from_loo_errors"], "loo": v["loo"], "loo_mae": v["loo_mae"],
                                "rates": v["rates_by_status"], "late": v["mean_late_additions"],
                                "release_date": v["release_date"], "freeze": v["feature_freeze"],
                                "peps": v["targeting_now_peps"]} for t, v in rc.items()},
                     "open": comp["open_now"], "open_peps": comp["open_peps"][:15], "cr_bt": comp["backtests"],
                     "cif": comp["cif_at"], "envelope": env, "recent": recent_obs},
        "hypotheses": hyp_rows, "sources": sources, "peps_repo": manifest["peps_repo"],
    }

    # --------------------------------------------------------------- facts
    st = H
    cz = lc["stages_shipped"]
    acc_all = k["st_acceptance_all_decided"]
    y_all = {r["year"]: r["total"] for r in yearly4}
    max_since = max((yy for yy in y_all if 2002 <= yy < snap_year), key=lambda yy: y_all[yy])
    first_rel = [r for r in rel if r["state"] == "actual"]
    most = max(first_rel, key=lambda r: r["n"])
    annual_gaps = [r["line_gap_days"] for r in rel if r["v"] in ("3.9", "3.10", "3.11", "3.12", "3.13", "3.14") and "line_gap_days" in r]
    pre_gaps = [r["line_gap_days"] for r in rel if r["v"] in ("3.1", "3.2", "3.3", "3.4", "3.5", "3.6", "3.7", "3.8") and "line_gap_days" in r]
    frz_new = [r["freeze_days"] for r in rel if r["v"] in ("3.8", "3.9", "3.10", "3.11", "3.12", "3.13", "3.14")]
    frz_old = [r["freeze_days"] for r in rel if r["state"] == "actual" and r["v"] != "1.6"
               and r["v"] not in ("3.8", "3.9", "3.10", "3.11", "3.12", "3.13", "3.14")]  # chart starts at 2.0
    xdiff = [f"{r['v']}" for r in rel if r["xcheck"]]
    fates = C["status_chain_2010"]["absorption_from"]
    fates_all = C["status_chain_all"]["absorption_from"]
    km_m = lc["km_medians"]
    v_ = L["posting_venues"]
    n_commit = len(commits)
    n_merge = sum(1 for c in commits if c["merge"])
    n_status_commits = sum(1 for c in commits if c["status_changes"])
    # decision transitions (any status move after the first) and the bulk "sweep" commits among them
    hist = load("status_history.json")
    dec_states = {"Accepted", "Provisional", "Final", "Rejected", "Withdrawn", "Superseded"}
    per_sha: dict[str, int] = {}
    n_dec = 0
    for f_ in hist.values():
        for i, e in enumerate(f_["Status"]):
            if i > 0 and e["value"] in dec_states:
                n_dec += 1
                per_sha[e["sha"]] = per_sha.get(e["sha"], 0) + 1
    sweep = {s: n for s, n in per_sha.items() if n >= 5}
    rc15, rc16 = rc["3.15"], rc["3.16"]
    h9 = H["H9"]
    loc = h9["explanatory_location"]
    h8 = {r["idiom"]: r for r in h8rows}
    FACTS = {
        "snapshot": pepdate(k["snapshot"]), "snapshot_iso": k["snapshot"],
        "total": num(k["total"]), "st": num(k["by_type"]["Standards Track"]), "info": num(k["by_type"]["Informational"]),
        "process": num(k["by_type"]["Process"]), "shipped": num(k["shipped"]), "open_draft": num(k["open_draft"]),
        "open_deferred": num(k["open_deferred"]), "authors": num(k["distinct_authors"]),
        "first_import": pepdate(manifest["peps_repo"]["first_commit"].split("|")[1]),
        "commits": num(manifest["peps_repo"]["commit_count"]), "sha7": manifest["peps_repo"]["head_sha"][:7],
        "peak_year": str(k["peak_year"]["year"]), "peak_n": str(k["peak_year"]["n"]),
        "max_since_year": str(max_since), "max_since_n": str(y_all[max_since]),
        "ytd": str(k["created_this_year"]), "last_created": pepdate(k["last_created"]),
        "c2s_med": f"{cz['created_to_ship']['median']:.2f}", "c2s_p10": f"{cz['created_to_ship']['p10']:.2f}",
        "c2s_p90": f"{cz['created_to_ship']['p90']:.2f}", "c2a_med": f"{cz['created_to_accepted']['median']:.2f}",
        "a2s_med": f"{cz['accepted_to_ship']['median']:.2f}", "s2f_med": f"{cz['ship_to_final']['median']:.2f}",
        "s2f_p90": f"{cz['ship_to_final']['p90']:.2f}", "c2s_n": str(cz["created_to_ship"]["n"]),
        "acc_rate": pct(acc_all["acceptance_rate"]), "acc_lo": pct(acc_all["ci_lo"]), "acc_hi": pct(acc_all["ci_hi"]),
        "acc_k": str(acc_all["accepted"]), "acc_n": str(acc_all["decided"]),
        "most_v": most["v"], "most_n": str(most["n"]),
        "annual_gap_min": str(min(annual_gaps)), "annual_gap_max": str(max(annual_gaps)),
        "pre_gap_min": str(min(pre_gaps)), "pre_gap_max": str(max(pre_gaps)),
        "frz_new_min": str(min(frz_new)), "frz_new_max": str(max(frz_new)),
        "frz_old_min": str(min(frz_old)), "frz_old_max": str(max(frz_old)),
        "xcheck_versions": ", ".join(xdiff), "n_releases_actual": str(len(first_rel)),
        "km_0006": f"{km_m['2000-2006']['median_years']:.2f}", "km_0712": f"{km_m['2007-2012']['median_years']:.2f}",
        "km_1318": f"{km_m['2013-2018']['median_years']:.2f}", "km_1926": f"{km_m['2019-2026']['median_years']:.2f}",
        "km_1926_cens": str(km_m["2019-2026"]["censored"]),
        "h3_chi": f"{st['H3']['primary']['chi2']:.1f}", "h3_p": fmt_p(st['H3']['primary']['p']),
        "h3_chi_nosweep": f"{st['H3']['without_sweep_decisions']['chi2']:.1f}",
        "h2_or": f"{st['H2']['odds_ratio_per_decade']:.2f}", "h2_lo": f"{st['H2']['or_ci95'][0]:.2f}", "h2_hi": f"{st['H2']['or_ci95'][1]:.2f}",
        "h1_p": f"{st['H1']['p']:.3f}", "h1_ph": f"{st['holm']['H1']['p_holm']:.2f}", "h1_rr": f"{st['H1']['rate_ratio_per_decade']:.2f}",
        "h4_bdfl": pct(st['H4']['acceptance']['bdfl_rate']), "h4_sc": pct(st['H4']['acceptance']['sc_rate']),
        "h4_bdfl_k": str(st['H4']['acceptance']['bdfl_accepted']), "h4_bdfl_n": str(st['H4']['acceptance']['bdfl_decided']),
        "h4_sc_k": str(st['H4']['acceptance']['sc_accepted']), "h4_sc_n": str(st['H4']['acceptance']['sc_decided']),
        "h4_p": f"{st['H4']['p_acceptance']:.3f}", "h4_ph": f"{st['holm']['H4a']['p_holm']:.2f}",
        "h4_tp": f"{st['H4']['p_time']:.3f}",
        "h5_share": pct(st['H5']['share_in_last_quarter_of_cycle']), "h5_n": str(st['H5']['n']),
        "h5_ks": f"{st['H5']['ks_stat']:.2f}", "h5_p": fmt_p(st['H5']['p']),
        "h5_last2": str(sum(st['H5']['histogram_deciles'][-2:])),
        "h7_or": f"{st['H7']['odds_ratio_per_log_unit']:.2f}", "h7_lo": f"{st['H7']['or_ci95'][0]:.2f}", "h7_hi": f"{st['H7']['or_ci95'][1]:.2f}",
        "h7_med_acc": f"{st['H7']['median_commits_before_decision']['accepted']:.0f}",
        "h7_med_not": f"{st['H7']['median_commits_before_decision']['not_accepted']:.0f}",
        "h8_rho": f"{st['H8']['rho']:+.2f}", "h8_p": f"{st['H8']['p']:.2f}", "h8_n": str(st['H8']['n_idioms']),
        "h9_k": str(h9['after_gate']), "h9_n": str(h9['n']), "h9_share": pct(h9['share']),
        "h9_lo": pct(h9['ci95'][0]), "h9_hi": pct(h9['ci95'][1]),
        "h9_early": str(loc["early_nonshipped"] + loc["early_shipped"]), "h9_early_ns": str(loc["early_nonshipped"]),
        "h9_ontime_ns": str(loc["ontime_nonshipped"]), "h9_ontime": str(loc["ontime_nonshipped"] + loc["ontime_shipped"]),
        "h9_fisher": fmt_p(loc["fisher_p"]),
        "ann_before": str(h9["annotation_only"]["before_gate"]), "ann_n": str(h9["annotation_only"]["n"]),
        "ann_future": str(h9["annotation_only"]["before_gate_with_future_import"]),
        "n_dev": num(N["n_dev"]), "n_hold": num(N["n_holdout"]), "lexicon": ", ".join(N["lexicon"]),
        "nlp_p": f"{N['holdout_metrics']['precision']:.2f}", "nlp_r": f"{N['holdout_metrics']['recall']:.2f}",
        "nlp_f1": f"{N['holdout_metrics']['f1']:.2f}", "nlp_lo": f"{N['holdout_metrics']['f1_ci95'][0]:.2f}",
        "nlp_hi": f"{N['holdout_metrics']['f1_ci95'][1]:.2f}",
        "named_acc": pct(N["class_named_holdout"]["Accepted"]["share"], 0),
        "named_def": pct(N["class_named_holdout"]["Deferred"]["share"], 0),
        "named_wd": pct(N["class_named_holdout"]["Withdrawn"]["share"], 0),
        "fw_top": N["fightin_words_status_dev"][0]["lemma"], "fw_top_z": f"{N['fightin_words_status_dev'][0]['z']:.0f}",
        "n_commits_all": num(n_commit), "n_merges": num(n_merge), "n_status_commits": num(n_status_commits),
        "chain_med": f"{C['commits_per_pep']['50%']:.0f}", "chain_p90": f"{C['commits_per_pep']['90%']:.0f}",
        "bursty_share": pct(C["burstiness"]["share_bursty_gt0"], 0),
        "var1": pct(C["variants_top"][0]["share"]), "var2": pct(C["variants_top"][1]["share"]),
        "var3": pct(C["variants_top"][2]["share"]), "n_variants": str(C["n_variants"]),
        "fate_final": pct(fates["Draft"]["Final"]), "fate_rej": pct(fates["Draft"]["Rejected"]),
        "fate_wd": pct(fates["Draft"]["Withdrawn"]), "fate_all_final": pct(fates_all["Draft"]["Final"]),
        "fate_def_final": pct(fates["Deferred"]["Final"]), "fate_def_wd": pct(fates["Deferred"]["Withdrawn"]),
        "sweep_share": f"{sum(sweep.values())} of {n_dec}", "sweep_commits": str(len(sweep)),
        "val_match": f"{V['git_last_status_matches_api']} of {V['peps_with_git_history']}",
        "val_month": f"{V['resolution_month_same']} of {V['resolution_month_checks']}",
        "val_day_n": str(V["resolution_day_checks"]), "val_day_med": f"{V['resolution_day_abs_median']:.0f}",
        "val_day_7": str(V["resolution_day_within_7"]), "val_day_30": str(V["resolution_day_within_30"]),
        "cp_list": ", ".join(pepdate(c["month"] + "-01")[3:] for c in cp["fits"]["1.0"]["change_points"]),
        "cp_rate_last": f"{seg1[-1]['per_year']:.1f}", "cp_rate_first": f"{seg1[0]['per_year']:.1f}",
        "cp_rate_low": f"{min(s['per_year'] for s in seg1):.1f}",
        "season_chi": f"{T['seasonality_created']['chi2']:.1f}", "season_p": f"{T['seasonality_created']['p']:.3f}",
        "stl_fs": f"{T['stl_commits']['seasonal_strength']:.2f}",
        "venue_linked": str(v_["linked_postings"]), "venue_all": str(v_["all_postings"]),
        "topic_cov": f"{L['topics']['coverage']['tagged_peps']} of {L['topics']['coverage']['total']}",
        "now_point": f"{vol['nowcast_2026']['point']:.0f}", "now_lo": f"{vol['nowcast_2026']['pi80'][0]:.0f}",
        "now_hi": f"{vol['nowcast_2026']['pi80'][1]:.0f}", "now_ytd": str(vol["nowcast_2026"]["ytd_known"]),
        "now_mae": f"{vol['nowcast_backtest']['mae']:.1f}", "now_cov": pct(vol["nowcast_backtest"]["pi80_coverage"], 0),
        "now_under_n": str(sum(r["actual"] > r["point"] for r in vol["nowcast_backtest"]["rows"][-7:])),
        "now_under_of": str(len(vol["nowcast_backtest"]["rows"][-7:])),
        "commit_seg_min": str(min(len(f_["segments"]) for f_ in T["commits"]["fits"].values())),
        "commit_seg_max": str(max(len(f_["segments"]) for f_ in T["commits"]["fits"].values())),
        "cp2_late": pepdate(max(c["month"] for c in cp["fits"]["2.0"]["change_points"]) + "-01")[3:],
        "cp2_gap": f"{abs(max(cp['fits']['2.0']['change_points'], key=lambda c: c['month'])['months_apart']):.0f}",
        "rc15_hist_k": (lambda k_: "none" if k_ == 0 else str(k_))(sum(p_["by_status"].get("Draft", {}).get("shipped", 0) for p_ in rc15["historical"])),
        "rc15_hist_n": str(sum(p_["by_status"].get("Draft", {}).get("n", 0) for p_ in rc15["historical"])),
        "last_open": str(L["outcomes_by_cohort"][-1]["open"]), "last_n": str(L["outcomes_by_cohort"][-1]["n"]),
        "last_open_pct": pct(L["outcomes_by_cohort"][-1]["open"] / L["outcomes_by_cohort"][-1]["n"], 0),
        "draft_recent": str(sum(1 for p_ in peps if p_["status"] == "Draft" and p_["created"] >= "2023")),
        "deferred_old": str(sum(1 for p_ in peps if p_["status"] == "Deferred" and p_["created"] < "2019")),
        "open_st_all": str(sum(1 for p_ in peps if p_["type"] == "Standards Track" and p_["status"] in ("Draft", "Deferred"))),
        "brier19": f"{comp['backtests'][0]['brier_accepted']:.3f}", "brier19c": f"{comp['backtests'][0]['brier_baseline_constant']:.3f}",
        "brier22": f"{comp['backtests'][1]['brier_accepted']:.3f}", "brier22c": f"{comp['backtests'][1]['brier_baseline_constant']:.3f}",
        "h8_nr": str(sum(1 for r in h8rows if r["median"] is None)),
        "named_rej": pct(N["class_named_holdout"]["Rejected"]["share"], 0),
        "named_final": pct(N["class_named_holdout"]["Final"]["share"], 0),
        "exp_p": f"{N['exploratory_word_rule']['holdout']['precision']:.2f}",
        "exp_r": f"{N['exploratory_word_rule']['holdout']['recall']:.2f}",
        "exp_f1": f"{N['exploratory_word_rule']['holdout']['f1']:.2f}",
        "b2_1318": f"{C['burstiness_2y_by_era'][2]['median']:.2f}", "b2_1926": f"{C['burstiness_2y_by_era'][3]['median']:.2f}",
        "bf_1318": f"{C['burstiness_by_era'][2]['median']:.2f}", "bf_1926": f"{C['burstiness_by_era'][3]['median']:.2f}",
        "b2_0006": f"{C['burstiness_2y_by_era'][0]['median']:.2f}",
        "lag_med": str(vol["reporting_lag_days"]["median"]), "lag_p90": str(vol["reporting_lag_days"]["p90"]),
        "f27": f"{vol['forecast_2027']['point']:.0f}", "f27_lo": f"{vol['forecast_2027']['pi80'][0]:.0f}",
        "f27_hi": f"{vol['forecast_2027']['pi80'][1]:.0f}", "best_model": vol["best_model"],
        "mae_naive": f"{vol['model_mae_2012_2025']['naive (last year)']:.1f}",
        "mae_trend": f"{vol['model_mae_2012_2025']['NB trend, all years']:.1f}",
        "rc15": f"{rc15['forecast_shipped']:.0f}", "rc15_lo": f"{rc15['interval_from_loo_errors'][0]:.0f}",
        "rc15_hi": f"{rc15['interval_from_loo_errors'][1]:.0f}", "rc15_final": str(rc15["targeting_now"].get("Final", 0)),
        "rc15_draft": str(rc15["targeting_now"].get("Draft", 0)), "rc15_mae": f"{rc15['loo_mae']:.2f}",
        "rc15_draft_rate": pct(rc15["rates_by_status"]["Draft"], 0), "rc15_date": pepdate(rc15["release_date"]),
        "rc15_freeze": pepdate(rc15["feature_freeze"]),
        "rc16": f"{rc16['forecast_shipped']:.0f}", "rc16_lo": f"{rc16['interval_from_loo_errors'][0]:.0f}",
        "rc16_hi": f"{rc16['interval_from_loo_errors'][1]:.0f}", "rc16_draft": str(rc16["targeting_now"].get("Draft", 0)),
        "rc16_mae": f"{rc16['loo_mae']:.1f}", "rc16_late": f"{rc16['mean_late_additions']:.1f}",
        "rc16_draft_rate": pct(rc16["rates_by_status"]["Draft"], 0), "rc16_date": pepdate(rc16["release_date"]),
        "open_n": str(comp["open_now"]["n"]), "open_1y": f"{comp['open_now']['expected_accepted_1y']:.0f}",
        "open_1y_lo": f"{comp['open_now']['pi80_accepted_1y'][0]:.0f}", "open_1y_hi": f"{comp['open_now']['pi80_accepted_1y'][1]:.0f}",
        "open_ever": f"{comp['open_now']['expected_accepted_eventually']:.0f}",
        "open_ever_lo": f"{comp['open_now']['pi80_accepted_eventually'][0]:.0f}",
        "open_ever_hi": f"{comp['open_now']['pi80_accepted_eventually'][1]:.0f}",
        "open_dec_1y": f"{comp['open_now']['expected_decided_1y']:.0f}",
        "cr_bt1": f"{comp['backtests'][0]['expected_accepted']:.1f} expected vs {comp['backtests'][0]['actual_accepted']} actual",
        "cr_bt2": f"{comp['backtests'][1]['expected_accepted']:.1f} expected vs {comp['backtests'][1]['actual_accepted']} actual",
        "cif1_acc": pct(comp["cif_at"]["1y"]["accepted"], 0), "cif3_acc": pct(comp["cif_at"]["3y"]["accepted"], 0),
        "env5_lo": pct(env["5"]["min"], 0), "env5_hi": pct(env["5"]["max"], 0), "env5_med": pct(env["5"]["median"], 0),
        "tp_users": str(h8["typeparams"]["users"]), "es_users": str(h8["except_star"]["users"]),
        "match_users": str(h8["match"]["users"]), "union_med": f"{h8['union']['median']:.1f}",
        "fstr_med": f"{h8['fstring']['median']:.1f}", "generics_med": f"{h8['generics']['median']:.1f}",
        "n_repos": str(len(corpus["selected"])), "n_snapshots": num(sum(1 for _ in open(DERIVED / "adoption_snapshots.jsonl", encoding="utf-8"))),
        "n_idioms": str(len(A["idioms"])), "top_pypi_date": pepdate(corpus["top_pypi_last_update"][:10]),
        "corpus_examined": str(len(corpus["trail"])),
    }

    tpl = (SITE / "template.html").read_text(encoding="utf-8")

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in FACTS:
            raise KeyError(f"template placeholder {{{{{key}}}}} has no fact")
        return str(FACTS[key])

    html = re.sub(r"\{\{([a-z0-9_]+)\}\}", sub, tpl)
    payload = json.dumps(DATA, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = html.replace("/*__DATA__*/null", payload)
    html = html.replace("/*__REFS__*/[]", json.dumps(REFS, ensure_ascii=False).replace("</", "<\\/"))
    out = SITE / "pep-chronicle.html"
    out.write_text(html, encoding="utf-8")
    unused = set(FACTS) - set(re.findall(r"\{\{([a-z0-9_]+)\}\}", tpl))
    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB); data {len(payload) / 1024:.0f} KB; unused facts: {sorted(unused)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
