"""Inputs, deduplication and weights for the tier 3 authorship score (docs/09).

The score reads only the commit itself: its message, once every mark is
masked, the size and shape of its change, its timing, and how it compares
with the same author's earlier commits. Never code content, never the date,
never the repository's identity: code content would let idiom use feed the
score, and the date is the confound between the known-human and known-AI
years.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

# ---- masking ---------------------------------------------------------------
# Lines a tool or a workflow writes, removed whole. Every "-by:" trailer goes,
# human ones included, so a trailer block cannot tell the classes apart.
_DROP_LINE = re.compile(
    r"^\s*([A-Za-z][A-Za-z0-9-]*-by|agent-logs-url|made-with|generated-by)\s*:"
    r"|generated (with|by)\b"
    r"|https?://\S*(claude\.(ai|com)|anthropic\.com|cursor\.(com|sh)|chatgpt\.com|openai\.com|devin\.ai|jules\.google)"
    r"|\U0001F916",
    re.I,
)
# Tool names left in prose become one placeholder, so no input can key on them.
_TOOL = re.compile(
    r"\b(claude(?:[- ]code)?|copilot|cursor|codex|devin|gemini|chatgpt|gpt-?\d[\w.-]*|aider|jules|"
    r"openhands|anthropic|openai|windsurf|cline|sweep)\b",
    re.I,
)


# A trailer that does not start its line, cut from where it starts to the end of the line, or to a
# literal backslash-n. Squash merges fold "* Fix x Co-Authored-By: ..." into one bullet, and some
# messages carry "\n" as two characters instead of a line break (both found in the full dataset).
# The AI-disclosure words are cut without a colon too ("fix tests assisted-by Claude", ansible/awx);
# other -by words need the colon, so "stand-by" stays.
_INLINE = re.compile(
    r"\s*(?:(?<=\\n)|(?<![A-Za-z0-9\\-]))"
    r"(?:([A-Za-z][A-Za-z0-9-]*-by|agent-logs-url|made-with|generated-by)\s*:|(?:assisted-by|co-authored-by|made-with)\b)"
    r".*?(?=\\n|$)",
    re.I,
)


def mask_message(message) -> str:
    if not isinstance(message, str):
        return ""
    kept = [_INLINE.sub("", line) for line in message.splitlines() if not _DROP_LINE.search(line)]
    text = "\n".join(kept).strip()
    return _TOOL.sub("TOOL", text)


# ---- message inputs ----------------------------------------------------------
_BULLET = re.compile(r"^\s*([-*•+]|\d+[.)])\s+")
_HEADER = re.compile(r"^\s*#{1,6}\s+\S")
_SECTION = re.compile(
    r"^\s*(#{1,6}\s*)?(summary|changes|test plan|testing|tests|motivation|description|context|why|what|how|notes?)"
    r"\s*:?\s*$",
    re.I,
)
_CONVENTIONAL = re.compile(r"^(feat|fix|docs|chore|refactor|tests?|perf|ci|build|style|revert)(\([^)]*\))?!?:\s", re.I)

MESSAGE = ["msg_chars", "msg_words", "msg_lines", "msg_subject_chars", "msg_has_body", "msg_bullets",
           "msg_headers", "msg_code_fences", "msg_sections", "msg_conventional"]
CHANGE = ["files_changed", "files_added", "files_deleted", "lines_added", "lines_deleted", "lines_per_file",
          "py_share", "test_files_changed", "binary_files_changed"]
TIMING = ["gap_minutes", "lines_per_minute"]
RELATIVE_OF = ["msg_words", "lines_added", "files_changed"]
RELATIVE = ["rel_" + c for c in RELATIVE_OF]
FAMILIES = {"message": MESSAGE, "change": CHANGE, "timing": TIMING, "relative": RELATIVE}
BASELINE = ["msg_words", "lines_added", "files_changed"]  # Horikawa et al.'s three-number baseline


def message_features(masked: str) -> dict:
    lines = masked.splitlines()
    subject = lines[0].strip() if lines else ""
    return {
        "msg_chars": len(masked),
        "msg_words": len(masked.split()),
        "msg_lines": len(lines),
        "msg_subject_chars": len(subject),
        "msg_has_body": int(any(line.strip() for line in lines[1:])),
        "msg_bullets": sum(bool(_BULLET.match(x)) for x in lines),
        "msg_headers": sum(bool(_HEADER.match(x)) for x in lines),
        "msg_code_fences": sum(x.strip().startswith("```") for x in lines),
        "msg_sections": sum(bool(_SECTION.match(x)) for x in lines),
        "msg_conventional": int(bool(_CONVENTIONAL.match(subject))),
    }


# ---- deduplication -------------------------------------------------------------
def dedupe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One row per change: shared commit ids, then rebased or cherry-picked copies (docs/09)."""
    rows = len(df)
    d = df.drop_duplicates(["full_name", "commit_sha"])
    d = d.sort_values(["full_name", "author_timestamp", "commit_sha"], kind="mergesort")
    before = len(d)
    d = d.drop_duplicates("commit_sha", keep="first")
    shared = before - len(d)
    key = [d["author_email"].fillna("").str.lower(), d["author_timestamp"], d["subject"].fillna("")]
    dup = pd.DataFrame({"e": key[0], "t": key[1], "s": key[2]}, index=d.index).duplicated(keep="first")
    rebased = int(dup.sum())
    d = d[~dup]
    return d, {"rows": rows, "shared_commit_ids": shared, "rebased_copies": rebased, "kept": len(d)}


# ---- timing and the author's own history -------------------------------------------
def _author_order(df: pd.DataFrame) -> pd.DataFrame:
    out = df.assign(_author=df["author_email"].fillna("").str.lower())
    return out.sort_values(["full_name", "_author", "author_timestamp", "commit_sha"], kind="mergesort")


def add_timing(df: pd.DataFrame, cap_minutes: float = 1440.0) -> pd.DataFrame:
    """Minutes since the same author's previous commit in the repository, and lines per minute."""
    s = _author_order(df)
    gap = s.groupby(["full_name", "_author"], sort=False)["author_timestamp"].diff() / 60.0
    gap = gap.clip(lower=0, upper=cap_minutes)
    out = df.copy()
    out["gap_minutes"] = gap.reindex(df.index)
    out["lines_per_minute"] = out["lines_added"] / out["gap_minutes"].clip(lower=1)
    return out


def add_relative(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Each input over the median of the same author's earlier commits in the repository, plus one."""
    assert df.index.is_unique, "add_relative needs a unique index"
    s = _author_order(df)
    out = df.copy()
    for c in cols:
        # Vectorised: an expanding median per author, then shifted one commit back so a commit never
        # sees itself. Rows of each group keep their time order through both steps.
        med = s.groupby(["full_name", "_author"], sort=False)[c].expanding().median()
        med = med.reset_index(level=[0, 1], drop=True)
        keys = [s["full_name"].reindex(med.index), s["_author"].reindex(med.index)]
        earlier = med.groupby(keys, sort=False).shift(1)
        out["rel_" + c] = (s[c] / (earlier.reindex(s.index) + 1.0)).reindex(df.index)
    return out


# ---- weights ---------------------------------------------------------------------------
def training_weights(df: pd.DataFrame, label_col: str, group_col: str = "full_name", agent_col: str | None = None,
                     scheme: str | None = None) -> np.ndarray:
    """Weights that keep any class, repository or agent from dominating (docs/09).

    none: every row 1. class: each class the same total. repo: that, and each
    repository the same total within its class. repo_agent: that, and within
    the positive class each agent the same total before its repositories.
    Scaled so the weights sum to the number of rows.
    """
    scheme = scheme or ("repo_agent" if agent_col else "repo")
    n = len(df)
    if scheme == "none":
        return np.ones(n)
    y = df[label_col].to_numpy()
    w = np.zeros(n, dtype=float)
    for cls in np.unique(y):
        idx = np.flatnonzero(y == cls)
        sub = df.iloc[idx]
        if scheme == "class":
            w[idx] = 1.0 / len(idx)
            continue
        if scheme == "repo_agent" and agent_col and cls == 1:
            agents = sub[agent_col].fillna("unknown")
            for agent in agents.unique():
                a_idx = idx[(agents == agent).to_numpy()]
                a_sub = df.iloc[a_idx]
                sizes = a_sub.groupby(group_col)[group_col].transform("size").to_numpy()
                w[a_idx] = 1.0 / (sizes * a_sub[group_col].nunique() * agents.nunique())
            continue
        sizes = sub.groupby(group_col)[group_col].transform("size").to_numpy()
        w[idx] = 1.0 / (sizes * sub[group_col].nunique())
    # each class now sums to 1; scale to the number of rows
    return w * n / w.sum()
