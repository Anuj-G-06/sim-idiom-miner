"""What do python/peps commit messages say, and can they be trusted as event labels?

    uv run python -m peptime.nlp

Implements plan A of ANALYSIS_PLAN.md with NLTK. The ground truth is the diff:
a commit IS a status change if it rewrites a `Status:` header (commits.py).
The question is whether the MESSAGE says so, because that decides how events
may be labelled.

Pipeline
--------
clean     strip `PEP 123:` / `[pep-8001]` prefixes, PR and issue references,
          URLs and git trailers (Co-authored-by etc.)
tokenize  nltk.word_tokenize (Punkt)
tag       nltk.pos_tag (averaged perceptron); commit subjects are imperative
          ("Accept PEP 8016"), which the tagger often reads as proper nouns,
          so the FIRST token is lemmatised as a verb whenever WordNet has a
          verb sense for it - a stated heuristic, not a tagger claim
lemma     WordNetLemmatizer with the tag mapped to a WordNet POS
explore   FreqDist of lead verbs; bigram collocations ranked by likelihood
          ratio; keyword-in-context concordances
contrast  log-odds ratio with an informative Dirichlet prior (Monroe, Colaresi
          & Quinn 2008) between status-change and other commits, on document
          presence, development set only
classify  "message contains any of the top-K contrast lemmas"; K chosen by F1
          on the development set; scored ONCE on the held-out set
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import nltk

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
nltk.data.path.insert(0, str(ROOT / "data" / "nltk_data"))

from nltk import FreqDist, pos_tag, word_tokenize  # noqa: E402
from nltk.collocations import BigramAssocMeasures, BigramCollocationFinder  # noqa: E402
from nltk.corpus import stopwords, wordnet as wn  # noqa: E402
from nltk.stem import WordNetLemmatizer  # noqa: E402
from nltk.text import Text  # noqa: E402

SPLIT = "2015-01-01"
STATUS_FAMILIES = {"Accepted": r"\baccept", "Rejected": r"\breject", "Withdrawn": r"\bwithdr[ae]w",
                   "Deferred": r"\bdefer", "Final": r"\bfinal", "Superseded": r"\bsupersed",
                   "Provisional": r"\bprovisional", "Active": r"\bactive", "Draft": r"\bdraft"}
F1_BAR = 0.8
STOP = set(stopwords.words("english"))
LEM = WordNetLemmatizer()

PREFIX = re.compile(r"^\s*(\[?\s*(?:peps?[\s-]*\d+(?:\s*(?:,|&|and|/)\s*\d+)*\s*[:\]\-,]?\s*)+)", re.I)
REFS = re.compile(r"\(?#\d+\)?|\b(?:gh|bpo|GH)-\d+\b|https?://\S+|<[^>]+@[^>]+>")
TRAILER = re.compile(r"^(co-authored-by|signed-off-by|reviewed-by|reported-by|acked-by)\s*:.*$", re.I | re.M)
WORD = re.compile(r"^[a-z][a-z'-]*$")


def clean(subject: str, body: str) -> tuple[str, str]:
    s = REFS.sub(" ", PREFIX.sub("", subject)).strip(" :-")
    b = REFS.sub(" ", TRAILER.sub("", body)).strip()
    return s, b


def wn_pos(tag: str) -> str:
    return {"V": wn.VERB, "N": wn.NOUN, "J": wn.ADJ, "R": wn.ADV}.get(tag[:1], wn.NOUN)


def lemmas(text: str, lead_is_verb: bool = True) -> list[str]:
    toks = word_tokenize(text)
    out = []
    for i, (tok, tag) in enumerate(pos_tag(toks)):
        w = tok.lower()
        if not WORD.match(w):
            continue
        if i == 0 and lead_is_verb and wn.synsets(w, pos=wn.VERB):
            out.append(LEM.lemmatize(w, wn.VERB))
        else:
            out.append(LEM.lemmatize(w, wn_pos(tag)))
    return out


def lead_verb(lem: list[str]) -> str | None:
    return lem[0] if lem else None


def fightin_words(docs_a: list[set[str]], docs_b: list[set[str]], a0: float = 1000.0) -> list[dict]:
    """Log-odds ratio with informative Dirichlet prior (Monroe et al. 2008), document presence."""
    ca, cb = Counter(), Counter()
    for d in docs_a:
        ca.update(d)
    for d in docs_b:
        cb.update(d)
    total = ca + cb
    n_total = sum(total.values())
    na, nb = sum(ca.values()), sum(cb.values())
    out = []
    for w, t in total.items():
        aw = a0 * t / n_total
        ya, yb = ca[w], cb[w]
        la = math.log((ya + aw) / (na + a0 - ya - aw))
        lb = math.log((yb + aw) / (nb + a0 - yb - aw))
        z = (la - lb) / math.sqrt(1 / (ya + aw) + 1 / (yb + aw))
        out.append({"lemma": w, "z": round(z, 3), "docs_status": ya, "docs_other": yb})
    return sorted(out, key=lambda r: -r["z"])


def prf(y_true: list[int], y_pred: list[int]) -> dict:
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = len(y_true) - tp - fp - fn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 4),
            "recall": round(rec, 4), "f1": round(f1, 4)}


def bootstrap_f1(y_true: list[int], y_pred: list[int], n: int = 2000, seed: int = 7) -> tuple[float, float]:
    rng = random.Random(seed)
    idx = list(range(len(y_true)))
    vals = []
    for _ in range(n):
        s = [rng.choice(idx) for _ in idx]
        vals.append(prf([y_true[i] for i in s], [y_pred[i] for i in s])["f1"])
    vals.sort()
    return round(vals[int(0.025 * n)], 4), round(vals[int(0.975 * n)], 4)


def main() -> int:
    commits = [c for c in json.loads((DERIVED / "commits.json").read_text(encoding="utf-8")) if not c["merge"]]
    for c in commits:
        s, b = clean(c["subject"], c["body"])
        c["_subj_lem"] = lemmas(s)
        c["_body_lem"] = lemmas(b, lead_is_verb=False) if b else []
        c["_doc"] = set(c["_subj_lem"]) | set(c["_body_lem"])
        # plan A.2: stopwords are removed for frequency work (contrast, lexicon,
        # classifier); `_doc` keeps them for the descriptive categories below.
        c["_terms"] = {w for w in c["_doc"] if w not in STOP}
        c["_y"] = 1 if c["status_changes"] else 0
    dev = [c for c in commits if c["authored"] < SPLIT]
    hold = [c for c in commits if c["authored"] >= SPLIT]

    # --- exploration (development set) ---------------------------------
    lead = FreqDist(lead_verb(c["_subj_lem"]) for c in dev if c["_subj_lem"])
    lead_status = FreqDist(lead_verb(c["_subj_lem"]) for c in dev if c["_subj_lem"] and c["_y"])
    content = [[w for w in c["_subj_lem"] + c["_body_lem"] if w not in STOP] for c in dev]
    finder = BigramCollocationFinder.from_documents(content)
    finder.apply_freq_filter(5)
    collocs = [{"bigram": " ".join(bg), "llr": round(sc, 1), "freq": finder.ngram_fd[bg]}
               for bg, sc in finder.score_ngrams(BigramAssocMeasures.likelihood_ratio)[:30]]
    text = Text([w for c in dev for w in c["_subj_lem"] + ["."]])
    kwic = {term: [ln.line.strip() for ln in text.concordance_list(term, width=70, lines=6)]
            for term in ("accept", "reject", "final", "defer", "withdraw", "status")}

    # --- contrast + lexicon (development set) ---------------------------
    fw = fightin_words([c["_terms"] for c in dev if c["_y"]], [c["_terms"] for c in dev if not c["_y"]])
    positive = [r for r in fw if r["z"] > 0]
    best = None
    for k in range(1, 61):
        lex = {r["lemma"] for r in positive[:k]}
        m = prf([c["_y"] for c in dev], [1 if c["_terms"] & lex else 0 for c in dev])
        if best is None or m["f1"] > best[1]["f1"]:
            best = (k, m, lex)
    k, dev_metrics, lexicon = best

    # --- one held-out evaluation ----------------------------------------
    y_true = [c["_y"] for c in hold]
    y_pred = [1 if c["_terms"] & lexicon else 0 for c in hold]
    hold_metrics = prf(y_true, y_pred)
    hold_metrics["f1_ci95"] = bootstrap_f1(y_true, y_pred)
    semantics = "message-labelled" if hold_metrics["f1"] >= F1_BAR else "diff-only"

    # --- does the message NAME the new status? (per class, descriptive) ---
    # A plain word-family search on the raw message (accept..., reject..., defer...),
    # deliberately NOT a mined lexicon: a mined per-class list for Deferred came out as
    # {deferred, mass, deferral}, missed "defer", and made deferrals look unnamed.
    class_lex = STATUS_FAMILIES
    named = defaultdict(lambda: [0, 0])
    for c in hold:
        msg = (c["subject"] + " " + c["body"]).lower()
        for s in c["status_changes"]:
            if s["new"] in STATUS_FAMILIES:
                named[s["new"]][1] += 1
                named[s["new"]][0] += 1 if re.search(STATUS_FAMILIES[s["new"]], msg) else 0

    # --- exploratory, NOT pre-registered: a hand-built status-word search as the
    # classifier, to check whether H6's verdict is an artefact of the mined top-K rule
    any_status = re.compile("|".join(v for v in STATUS_FAMILIES.values() if v not in (r"\bactive", r"\bdraft")))
    def word_rule(rows):
        return prf([c["_y"] for c in rows],
                   [1 if any_status.search((c["subject"] + " " + c["body"]).lower()) else 0 for c in rows])
    exploratory = {"pre_registered": False, "pattern": any_status.pattern,
                   "dev": word_rule(dev), "holdout": word_rule(hold)}

    # --- event taxonomy over ALL commits ---------------------------------
    # The held-out F1 decides the framing (plan A.5). Below the bar, the DIFF
    # defines the event type (create / status / retarget); message categories,
    # built from the development-set lead verbs above, only describe the rest.
    CONTENT = {"add", "update", "fix", "remove", "clarify", "typo", "change", "make", "minor", "mention",
               "use", "rename", "correct", "reword", "expand", "improve", "rewrite", "tweak", "revise",
               "edit", "note", "document", "explain", "spell", "incorporate", "address", "respond", "include"}
    INFRA = {"build", "sphinx", "render", "rst", "convert", "ci", "lint", "pre-commit", "theme", "script",
             "makefile", "infra", "workflow", "dependabot", "html", "css", "generate", "tool", "github",
             "action", "docutils", "template", "linkcheck", "codespell", "ruff", "mypy", "pygments"}
    META = {"post", "history", "discussion", "resolution", "header", "sponsor", "delegate", "email",
            "copyright", "discourse", "discussions-to", "post-history"}

    def intent(c) -> str:
        d, lv = c["_doc"], lead_verb(c["_subj_lem"])
        if c["created_peps"]:
            return "create (diff)"
        if c["status_changes"]:
            return "status (diff)"
        if c["version_changes"]:
            return "retarget (diff)"
        if d & INFRA:
            return "infrastructure"
        if d & META:
            return "header / meta"
        if lv in CONTENT or d & {"typo", "spelling", "grammar", "wording"}:
            return "content edit"
        return "other"

    # --- who does a status-change message credit? ------------------------
    CREDIT = {"Guido / BDFL": {"guido", "bdfl", "gvr"},
              "Steering Council": {"sc", "steering", "council"},
              "PEP-Delegate": {"delegate", "pep-delegate", "bdfl-delegate"}}
    ERAS = [("2000-2006", "2000", "2007"), ("2007-2012", "2007", "2013"), ("2013-2018", "2013", "2019"),
            ("2019-2026", "2019", "2027")]
    credit = []
    for name, a, b in ERAS:
        sub = [c for c in commits if c["status_changes"] and a <= c["authored"][:4] < b
               and any(s["new"] in ("Accepted", "Rejected") for s in c["status_changes"])]
        row = {"era": name, "n": len(sub)}
        for who, terms in CREDIT.items():
            row[who] = sum(1 for c in sub if c["_doc"] & terms)
        credit.append(row)

    by_year = defaultdict(Counter)
    for c in commits:
        c["_intent"] = intent(c)
        by_year[c["authored"][:4]][c["_intent"]] += 1

    labels = {c["sha"]: {"intent": c["_intent"], "msg_status": bool(c["_terms"] & lexicon), "status": c["_y"],
                         "lead": lead_verb(c["_subj_lem"])} for c in commits}
    (DERIVED / "commit_labels.json").write_text(json.dumps(labels), encoding="utf-8")

    out = {
        "split": SPLIT, "n_dev": len(dev), "n_holdout": len(hold),
        "status_share_dev": round(sum(c["_y"] for c in dev) / len(dev), 4),
        "status_share_holdout": round(sum(y_true) / len(y_true), 4),
        "lead_verbs_dev": lead.most_common(30),
        "lead_verbs_dev_status": lead_status.most_common(15),
        "collocations_dev": collocs,
        "kwic_dev": kwic,
        "fightin_words_status_dev": positive[:30],
        "fightin_words_other_dev": sorted(fw, key=lambda r: r["z"])[:15],
        "lexicon_k": k, "lexicon": sorted(lexicon),
        "dev_metrics": dev_metrics, "holdout_metrics": hold_metrics,
        "f1_bar": F1_BAR, "semantics": semantics,
        "class_word_families": class_lex,
        "exploratory_word_rule": exploratory,
        "class_named_holdout": {k2: {"named": v[0], "n": v[1], "share": round(v[0] / v[1], 4) if v[1] else None}
                                for k2, v in named.items()},
        "intent_by_year": {y: dict(v) for y, v in sorted(by_year.items())},
        "intent_totals": dict(Counter(c["_intent"] for c in commits)),
        "decision_credit_by_era": credit,
    }
    (DERIVED / "nlp.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({x: out[x] for x in ("n_dev", "n_holdout", "status_share_dev", "status_share_holdout",
                                          "lexicon_k", "lexicon", "dev_metrics", "holdout_metrics", "semantics",
                                          "class_word_families", "class_named_holdout", "exploratory_word_rule", "intent_totals", "decision_credit_by_era")}, indent=1))
    print("lead verbs (dev):", out["lead_verbs_dev"][:20])
    print("lead verbs among status-change commits (dev):", out["lead_verbs_dev_status"])
    print("collocations (dev):", [(c["bigram"], c["freq"]) for c in collocs[:20]])
    print("fightin' words, status side (dev):", [(r["lemma"], r["z"]) for r in positive[:20]])
    print("fightin' words, other side (dev):", [(r["lemma"], r["z"]) for r in out["fightin_words_other_dev"][:10]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
