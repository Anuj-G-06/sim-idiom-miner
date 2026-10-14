"""Analyse each idiom against its official PEP text.

Source of record is peps.python.org - the PEP itself, not a summary of it. For
each PEP we pull the rendered page and extract, verbatim:

  * the official metadata block (status, python-version, topic, created,
    replaces / superseded-by / resolution)
  * the Abstract, quoted rather than paraphrased
  * whether the text mentions a `__future__` import, `typing_extensions`, or
    deprecation of a prior form - these decide eligibility and pairing
  * the first code examples from the Specification

Anything this script cannot find is reported as "not stated in the PEP" rather
than filled in from memory.

    python scripts/analyze_idioms.py            # fetch + cache + write the doc
    python scripts/analyze_idioms.py --offline  # rebuild from cache only
"""

from __future__ import annotations

import html as htmllib
import json
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".pep-cache"
OUT_MD = ROOT.parent / "docs" / "idiom-analysis.md"
OUT_JSON = ROOT.parent / "data" / "external" / "idiom-analysis.json"
SCHEDULE = ROOT.parent / "data" / "external" / "idiom-schedule.json"

UA = "sim_miner/0.2 (academic study of PEP idiom adoption)"


def fetch(pep: int, offline: bool) -> str | None:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / ("pep-%04d.html" % pep)
    if f.exists():
        return f.read_text(encoding="utf-8", errors="replace")
    if offline:
        return None
    url = "https://peps.python.org/pep-%04d/" % pep
    p = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "45", "-H", "User-Agent: " + UA, url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0 or "<html" not in (p.stdout or "").lower():
        print("   fetch failed for PEP %s" % pep)
        return None
    f.write_text(p.stdout, encoding="utf-8")
    time.sleep(0.6)
    return p.stdout


def detag(s: str) -> str:
    s = re.sub(r"(?s)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


def section(doc: str, sid: str) -> str:
    """Text of <section id="sid"> ... up to the next same-or-higher section."""
    m = re.search(r'<section[^>]*id="%s"[^>]*>' % re.escape(sid), doc)
    if not m:
        return ""
    rest = doc[m.end() :]
    # stop at the next top-level <section ...> sibling
    nxt = re.search(r'<section[^>]*id="[^"]+"', rest)
    body = rest[: nxt.start()] if nxt else rest
    body = re.sub(r"(?s)<h\d.*?</h\d>", " ", body)
    return detag(body)


def code_blocks(doc: str, limit: int = 3) -> list[str]:
    out = []
    for m in re.finditer(r"(?s)<pre[^>]*>(.*?)</pre>", doc):
        t = detag(m.group(1))
        if 12 < len(t) < 420:
            out.append(t)
        if len(out) >= limit:
            break
    return out


def meta_field(doc: str, name: str) -> str:
    """peps.python.org renders `<dt class=..>Name<span class="colon">:</span></dt><dd ..>v</dd>`."""
    m = re.search(
        r"(?is)<dt[^>]*>\s*%s\s*(?:<span[^>]*>:?</span>)?\s*:?\s*</dt>\s*<dd[^>]*>(.*?)</dd>"
        % re.escape(name),
        doc,
    )
    return detag(m.group(1)) if m else ""


SIGNALS = {
    "future_import": r"from\s+__future__\s+import\s+(\w+)",
    "typing_extensions": r"typing_extensions",
    "deprecat": r"\bdeprecat\w+",
    "backport": r"\bbackport\w*",
}


def analyse(pep: int, doc: str) -> dict:
    body_txt = detag(doc)
    rec = {
        "pep": pep,
        "url": "https://peps.python.org/pep-%04d/" % pep,
        "title": meta_field(doc, "Title") or "",
        "status": meta_field(doc, "Status"),
        "type": meta_field(doc, "Type"),
        "topic": meta_field(doc, "Topic"),
        "created": meta_field(doc, "Created"),
        "python_version": meta_field(doc, "Python-Version"),
        "replaces": meta_field(doc, "Replaces"),
        "superseded_by": meta_field(doc, "Superseded-By"),
        "resolution": meta_field(doc, "Resolution"),
        "abstract": section(doc, "abstract")[:1400],
        "examples": code_blocks(doc),
    }
    if not rec["title"]:
        # the first <h1> is the site header; the PEP's own title is the one naming it
        for m in re.finditer(r"(?s)<h1[^>]*>(.*?)</h1>", doc):
            t = detag(m.group(1))
            if re.match(r"^PEP\s*\d+", t):
                rec["title"] = re.sub(r"^PEP\s*\d+\s*[-–—]\s*", "", t)
                break
    for key, pat in SIGNALS.items():
        found = re.findall(pat, body_txt, flags=re.I)
        rec[key] = (
            sorted(set(f if isinstance(f, str) else f[0] for f in found))[:4]
            if found
            else []
        )
    return rec


def main() -> int:
    offline = "--offline" in sys.argv
    if not SCHEDULE.exists():
        sys.exit("run scripts/build_idiom_schedule.py first")
    sched = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    by_pep = {r["pep"]: r for r in sched["idioms"]}
    peps = sorted(by_pep)

    recs, missing = [], []
    for pep in peps:
        doc = fetch(pep, offline)
        if not doc:
            missing.append(pep)
            continue
        r = analyse(pep, doc)
        s = by_pep[pep]
        r.update(
            {
                "wave": s["wave"],
                "proposed": s["proposed"],
                "window_start": s["window_start"],
                "window_end": s["window_end"],
                "sim_detector": s["sim_detector"],
                "pairable": s["pairable"],
                "release_date": s["release_date"],
            }
        )
        # cross-check the official page against our stored index
        r["version_matches_our_index"] = (r["python_version"] or None) == (
            s["python_version"] or None
        )
        recs.append(r)
        print(
            "  PEP %-5s %-9s %-11s %s"
            % (pep, r["status"], r["python_version"] or "-", r["title"][:52])
        )

    OUT_JSON.write_text(
        json.dumps(
            {
                "generated": time.strftime("%Y-%m-%d"),
                "source": "https://peps.python.org/pep-NNNN/",
                "missing": missing,
                "idioms": recs,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    write_md(recs, missing)
    bad = [r["pep"] for r in recs if not r["version_matches_our_index"]]
    print(
        "\n%d analysed, %d missing, %d version mismatches vs our index %s"
        % (len(recs), len(missing), len(bad), bad or "")
    )
    return 0


def esc(s: str) -> str:
    return (s or "").replace("|", r"\|")


def write_md(recs, missing):
    md = [
        "# Idiom analysis — from the official PEPs\n",
        "**Generated from [`scripts/analyze_idioms.py`](../scripts/analyze_idioms.py), which reads",
        "`peps.python.org/pep-NNNN/` directly.** Abstracts are quoted, not summarised. Where the PEP",
        "does not state something, this says so rather than guessing.\n",
        "This is step 1 of stage 3: understand each idiom from the authoritative source before",
        "writing a detector for it.\n",
    ]

    md.append("## Summary\n")
    md.append(
        "| PEP | title | status | ver | topic | `__future__` | typing_extensions | deprecates | wave |"
    )
    md.append("|---|---|---|---|---|---|---|---|---|")
    for r in sorted(recs, key=lambda x: (x["wave"] is None, x["wave"], x["pep"])):
        md.append(
            "| [%s](%s) | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                r["pep"],
                r["url"],
                esc(r["title"][:40]),
                r["status"],
                r["python_version"] or "—",
                r["topic"] or "—",
                "`%s`" % r["future_import"][0] if r["future_import"] else "—",
                "yes" if r["typing_extensions"] else "—",
                "yes" if r["deprecat"] else "—",
                (
                    "**1**"
                    if r["wave"] == 1
                    else ("proposed" if r["proposed"] else (r["wave"] or "—"))
                ),
            )
        )

    warn = [r for r in recs if not r["version_matches_our_index"]]
    if warn:
        md.append(
            "\n> **Version mismatch against our stored index** for PEP(s) %s — the official page is "
            "authoritative; rebuild with scripts/build_pep_registry.py.\n"
            % ", ".join(str(r["pep"]) for r in warn)
        )
    if missing:
        md.append("\n> Could not fetch: %s\n" % ", ".join(map(str, missing)))

    for wave, title in [
        (1, "Wave 1 — the first five"),
        (0, "Scheduled"),
        (None, "Proposed additions"),
    ]:
        sel = (
            [r for r in recs if (r["wave"] == wave and not r["proposed"])]
            if wave is not None
            else [r for r in recs if r["proposed"]]
        )
        if not sel:
            continue
        md.append("\n---\n\n# %s\n" % title)
        for r in sorted(sel, key=lambda x: x["pep"]):
            md.append("\n## PEP %s — %s\n" % (r["pep"], esc(r["title"])))
            md.append("| | |")
            md.append("|---|---|")
            md.append("| status | **%s** |" % r["status"])
            md.append(
                "| Python version | %s, released %s |"
                % (r["python_version"] or "—", r["release_date"] or "—")
            )
            md.append(
                "| mining window | %s → %s |"
                % (r["window_start"] or "—", r["window_end"] or "—")
            )
            md.append("| topic | %s |" % (r["topic"] or "—"))
            md.append("| created | %s |" % (r["created"] or "—"))
            if r["replaces"] and r["replaces"] != "None":
                md.append("| replaces | PEP %s |" % r["replaces"])
            if r["superseded_by"] and r["superseded_by"] != "None":
                md.append("| **superseded by** | **PEP %s** |" % r["superseded_by"])
            md.append("| SIM detector | %s |" % (r["sim_detector"] or "**none yet**"))
            md.append("| rate computable | %s |" % r["pairable"])
            md.append(
                "| `__future__` | %s |"
                % (
                    "`from __future__ import %s`" % r["future_import"][0]
                    if r["future_import"]
                    else "not mentioned in the PEP"
                )
            )
            md.append(
                "| `typing_extensions` | %s |"
                % ("mentioned" if r["typing_extensions"] else "not mentioned")
            )
            md.append(
                "| deprecation language | %s |"
                % ("present" if r["deprecat"] else "absent")
            )
            if r["abstract"]:
                md.append("\n**Abstract** (quoted from the PEP):\n")
                md.append("> " + r["abstract"].replace("\n", " "))
            if r["examples"]:
                md.append("\n**From the PEP text:**\n")
                for ex in r["examples"][:2]:
                    md.append("```python\n%s\n```" % ex)
            md.append("")

    md.append("""
---

## How to read the last three columns

- **`__future__`** — this column means *the PEP text mentions that import*, which is a lead,
  not a confirmation. Two are plainly incidental: PEP 8 matches `barry_as_FLUFL` (the April
  Fools' import) and PEP 586 matches `unicode_literals`. The real ones matter a lot: where a
  feature works under `from __future__ import annotations` (3.7+), code can use it **before**
  the release that defaults it. **PEP 604 is the live case in wave 1** — `X | Y` in annotation
  position is reachable well before 3.10. That is Dyer's anticipation mechanism, in Python,
  for our first paired idiom, and it moves that idiom's eligibility cut-off earlier.
  Each hit needs one manual read of the PEP to confirm before it is used.
- **`typing_extensions`** — if the PEP mentions it, the feature is reachable on older
  interpreters through a dependency. Eligibility is then a dependency question, not only a
  version question.
- **deprecates** — if the PEP deprecates a prior form, an adoption **rate** is computable
  (modern over modern + legacy). If it does not, there is no legacy counterpart and the idiom
  can only be reported as usage over potential-use sites.
""")
    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
