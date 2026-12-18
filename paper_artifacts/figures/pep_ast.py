"""Single-column AST figure for PEP 604: fully side-by-side layout.

    python paper_artifacts/figures/pep_ast.py      # writes pep_ast.tex

Left column = legacy (tree + rule), right column = modern (tree + rule).
Trees derived from ast-grep 0.45.3 CST output.
Rules based on generated YAML from paper_artifacts/rules/.
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

TITLE = "Union Types in Annotations"
PEP = "PEP 604"
NOTE = (r"The legacy rule detects \texttt{Optional} and \texttt{Union}."
        r" The modern rule detects \texttt{|} while distinguishing it from bitwise-or.")

SECTIONS = [
    {
        "form": "legacy",
        "code": [("user: ", None), ("Optional[User]", "tok")],
        "tree": [
            (0, "", "assignment", "", None),
            (1, "left", "identifier", "user", None),
            (1, "type", "type", "", None),
            (2, "", "generic_type", "", "match"),
            (3, "", "identifier", "Optional", None),
            (3, "", "type_parameter", "[User]", None),
        ],
        "yaml": [
            ("rule:", None),
            ("  any:", None),
            ("    - kind: generic_type", "match"),
            ("      has:", None),
            ("        kind: identifier", None),
            ("        regex: '^(Optional|Union)$'", None),
            ("    - kind: subscript", None),
            ("      has:", None),
            ("        field: value", None),
            ("        regex: '^(Optional|Union)$'", None),
        ],
    },
    {
        "form": "modern",
        "code": [("user: ", None), ("User | None", "tok")],
        "tree": [
            (0, "", "assignment", "", None),
            (1, "left", "identifier", "user", None),
            (1, "type", "type", "", None),
            (2, "", "binary_operator", "", "match"),
            (3, "left", "identifier", "User", None),
            (3, "operator", '"|"', "", "cond"),
            (3, "right", "none", "None", None),
        ],
        "yaml": [
            ("rule:", None),
            ("  kind: binary_operator", "match"),
            ("  has:", None),
            ("    field: operator", None),
            ("    regex: '^\\|$'", None),
            ("  any:", None),
            ("    - inside: {kind: type}", None),
            ("    - inside: {kind: subscript}", None),
            ("    - inside: {kind: call}", None),
            ("    - has: {kind: none}", None),
        ],
    },
]

# ---------------------------------------------------------------------------
# Layout (mm)
# ---------------------------------------------------------------------------

XEND = 81.5
XL = 1.3
X0 = 3.5
COLX = [3.5, 44.5]
DIVX = 43.5
IND = 2.5
BODY_PT = 5.5
RH_TREE = 2.6
RH_YAML = 2.1
CW_YML = 0.95

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

ESC = {
    "\\": r"\textbackslash{}", "^": r"\textasciicircum{}", "$": r"\$",
    "_": r"\_", "{": r"\{", "}": r"\}", "#": r"\#",
    "'": r"\textquotesingle{}", "%": r"\%", "&": r"\&",
}


def esc(s: str) -> str:
    return "".join(ESC.get(c, c) for c in s)


def ink(form: str) -> str:
    return "delink" if form == "legacy" else "addink"


def _children(tree: list, idx: int) -> list[int]:
    d = tree[idx][0]
    kids: list[int] = []
    for j in range(idx + 1, len(tree)):
        if tree[j][0] <= d:
            break
        if tree[j][0] == d + 1:
            kids.append(j)
    return kids


def _hl_inline_map(s: str) -> str:
    """Highlight an inline YAML mapping like {kind: type}."""
    inner = s.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1].strip()
        if ": " in inner:
            k, v = inner.split(": ", 1)
            return (r"\{" +
                    rf"\textcolor{{nodeink}}{{{esc(k)}}}"
                    r"\textcolor{black!40}{: }" +
                    rf"\textcolor{{nodeink}}{{{esc(v)}}}" +
                    r"\}")
    return esc(s)


def hl_yml(txt: str, role: str | None, c: str) -> str:
    if txt.startswith("#"):
        return rf"\textcolor{{black!40}}{{\itshape {esc(txt)}}}"

    if role == "match" and "kind: " in txt:
        pre, val = txt.split("kind: ", 1)
        pre_tex = ""
        if pre.startswith("- "):
            pre_tex = r"\textcolor{black!40}{- }"
            pre = ""
        return (pre_tex +
                rf"\textcolor{{nodeink}}{{kind}}" +
                rf"\textcolor{{black!40}}{{: }}" +
                rf"\textcolor{{{c}}}{{\bfseries {esc(val)}}}")

    struct = ""
    rest = txt
    if rest.startswith("- "):
        struct = r"\textcolor{black!40}{- }"
        rest = rest[2:]

    if ": " in rest:
        idx = rest.index(": ")
        key, val = rest[:idx], rest[idx + 2:]
        val_s = val.strip()
        if val_s.startswith("{") and val_s.endswith("}"):
            val_tex = _hl_inline_map(val_s)
        else:
            val_tex = rf"\textcolor{{nodeink}}{{{esc(val)}}}"
        return (struct +
                rf"\textcolor{{nodeink}}{{{esc(key)}}}" +
                r"\textcolor{black!40}{: }" + val_tex)
    if rest.endswith(":"):
        return struct + rf"\textcolor{{nodeink}}{{{esc(rest)}}}"
    return struct + esc(rest)


# ---------------------------------------------------------------------------
# TeX preamble
# ---------------------------------------------------------------------------

def _head() -> str:
    b = f"{BODY_PT:.1f}"
    return rf"""% figures/pep_ast.tex, generated by pep_ast.py. Do not edit by hand.
% Needs \usetikzlibrary{{arrows.meta,backgrounds}}.
\begin{{figure}}[!t]
\centering
\definecolor{{nodeink}}{{RGB}}{{31,56,89}}
\definecolor{{delink}}{{RGB}}{{150,54,46}}
\definecolor{{addink}}{{RGB}}{{27,98,84}}
\DeclareFontFamily{{T1}}{{pcrn}}{{\hyphenchar\font=-1}}
\DeclareFontShape{{T1}}{{pcrn}}{{m}}{{n}}{{<-> pcrr8tn}}{{}}
\providecommand{{\crowntt}}{{\fontencoding{{T1}}\fontfamily{{pcrn}}\selectfont}}
\begin{{tikzpicture}}[
    x=1mm, y=-1mm,
    src/.style   = {{anchor=base west, font=\fontsize{{{b}}}{{{b}}}\selectfont\crowntt\frenchspacing,
                    text=black!72, inner sep=0pt}},
    tok/.style   = {{anchor=base west, font=\fontsize{{{b}}}{{{b}}}\selectfont\crowntt\frenchspacing,
                    text=nodeink, draw=nodeink!45, densely dotted, line width=0.3pt,
                    rounded corners=0.4mm, inner xsep=0.3mm, inner ysep=0.5mm}},
    fhd/.style   = {{anchor=base west, font=\fontsize{{6.4}}{{6.4}}\selectfont\crowntt\frenchspacing,
                    text=black!55, fill=black!8, rounded corners=0.55mm,
                    inner xsep=1.1mm, inner ysep=0.55mm}},
    hdr/.style   = {{anchor=base west, font=\fontsize{{7.0}}{{7.0}}\selectfont\rmfamily\bfseries,
                    text=black!80}},
    cwe/.style   = {{anchor=base east, font=\fontsize{{6.6}}{{6.6}}\selectfont\rmfamily\scshape,
                    text=nodeink}},
    vd/.style    = {{anchor=base west, font=\fontsize{{{b}}}{{{b}}}\selectfont\rmfamily\itshape,
                    text=black!62}},
    rule/.style  = {{draw=black!22, line width=0.3pt}},
    tre/.style   = {{anchor=base west, font=\fontsize{{{b}}}{{{b}}}\selectfont\crowntt\frenchspacing,
                    text=nodeink, inner sep=0pt}},
    yml/.style   = {{anchor=base west, font=\fontsize{{{b}}}{{{b}}}\selectfont\crowntt\frenchspacing,
                    text=black!72, inner sep=0pt}},
    tree/.style  = {{draw=black!45, line width=0.35pt, rounded corners=0.6mm}},
  ]
"""


def main() -> None:
    max_tree = max(len(s["tree"]) for s in SECTIONS)
    max_yaml = max(len(s["yaml"]) for s in SECTIONS)

    out: list[str] = []

    # ---- header ----
    out.append(rf"  \node[hdr] at (2.6, 0.7) {{{TITLE}}};")
    out.append(rf"  \node[cwe] at ({XEND}, 0.7) {{{PEP}}};")
    out.append(rf"  \draw[rule] (1.95, 2.5) -- ({XEND}, 2.5);")

    y = 5.0

    # ---- form chips (side by side) ----
    for s, x in zip(SECTIONS, COLX):
        c = ink(s["form"])
        out.append(rf"  \node[fhd, text={c}] at ({x - 1.1:.1f}, {y:.1f}) {{{s['form']}}};")
    y += 3.0

    # ---- code lines (side by side) ----
    for s, x in zip(SECTIONS, COLX):
        c = ink(s["form"])
        prev = None
        for i, (txt, role) in enumerate(s["code"]):
            style = rf"src, text={c}" if role == "tok" else "src"
            nm = f"c{s['form']}{i}"
            where = f"({x}, {y:.1f})" if prev is None else f"([xshift=0.3mm]{prev}.base east)"
            out.append(rf"  \node[{style}] ({nm}) at {where} {{{esc(txt)}}};")
            prev = nm
    y += 3.0

    # ---- trees (side by side) ----
    y_tree = y
    for s, x in zip(SECTIONS, COLX):
        c = ink(s["form"])
        tree = s["tree"]
        for i in range(len(tree)):
            depth = tree[i][0]
            ny = y_tree + i * RH_TREE
            kids = _children(tree, i)
            if kids:
                stem_x = x + depth * IND + 0.8
                last_y = y_tree + kids[-1] * RH_TREE
                child_x = x + (depth + 1) * IND - 0.7
                out.append(rf"  \draw[tree] ({stem_x:.1f}, {ny + 0.9:.1f}) -- "
                           rf"({stem_x:.1f}, {last_y - 0.6:.1f}) -- "
                           rf"({child_x:.1f}, {last_y - 0.6:.1f});")
                for ci in kids[:-1]:
                    cy = y_tree + ci * RH_TREE
                    out.append(rf"  \draw[tree] ({stem_x:.1f}, {cy - 0.6:.1f}) -- "
                               rf"({child_x:.1f}, {cy - 0.6:.1f});")
        for i, (depth, field, kind, tokn, role) in enumerate(tree):
            ny = y_tree + i * RH_TREE
            lbl = ""
            if field:
                lbl += rf"\textcolor{{black!45}}{{{esc(field)}: }}"
            nid = f"t{s['form']}{i}"
            if role == "match":
                kfmt = rf"\textcolor{{{c}}}{{\bfseries {esc(kind)}}}"
                out.append(rf"  \node[tre] ({nid}) at ({x + depth * IND:.1f}, {ny:.1f}) {{{lbl}{kfmt}}};")
            elif role == "cond":
                kfmt = rf"\textcolor{{{c}}}{{\bfseries {esc(kind)}}}"
                out.append(rf"  \node[tre] ({nid}) at ({x + depth * IND:.1f}, {ny:.1f}) {{{lbl}{kfmt}}};")
            else:
                kfmt = rf"\textcolor{{nodeink}}{{{esc(kind)}}}"
                out.append(rf"  \node[tre] ({nid}) at ({x + depth * IND:.1f}, {ny:.1f}) {{{lbl}{kfmt}}};")
            if tokn:
                out.append(rf"  \node[tre, text=black!72] at ([xshift=1.0mm]{nid}.base east) "
                           rf"{{{esc(tokn)}}};")

    y = y_tree + (max_tree - 1) * RH_TREE + 3.0

    # ---- dashed separator ----
    out.append(rf"  \draw[rule, densely dashed] ({XL + 0.65:.2f}, {y:.1f}) -- "
               rf"({XEND + 0.15:.2f}, {y:.1f});")
    y += 2.5

    # ---- YAML rules (side by side) ----
    y_rules = y
    for s, x in zip(SECTIONS, COLX):
        c = ink(s["form"])
        yy = y_rules

        out.append(rf"  \node[fhd, text={c}] at ({x - 1.1:.1f}, {yy:.1f}) {{{s['form']} rule}};")
        yy += 2.5

        for raw, role in s["yaml"]:
            pad = len(raw) - len(raw.lstrip())
            txt = raw.lstrip()
            x_line = x + pad * CW_YML
            body = hl_yml(txt, role, c)
            out.append(rf"  \node[yml] at ({x_line:.2f}, {yy:.1f}) {{{body}}};")
            yy += RH_YAML

    y = y_rules + 2.5 + max_yaml * RH_YAML + 0.8

    # ---- vertical divider (full height through trees and rules) ----
    out.append(rf"  \draw[rule] ({DIVX:.1f}, 2.5) -- ({DIVX:.1f}, {y:.1f});")

    # ---- bottom rule ----
    y_bot = y
    out.append(rf"  \draw[rule] (1.95, {y_bot:.1f}) -- ({XEND}, {y_bot:.1f});")
    y_note = y_bot + 1.8
    out.append(rf"  \node[vd, text width=78mm, align=left] at (2.6, {y_note:.1f}) {{{NOTE}}};")
    y_end = y_note + 4.5

    # ---- background ----
    out += [
        r"  \begin{pgfonlayer}{background}",
        rf"    \fill[black!3, rounded corners=1.2mm] ({XL}, -2.0) "
        rf"rectangle ({XEND + 0.8:.1f}, {y_end:.1f});",
        rf"    \fill[black!7, rounded corners=1.2mm] ({XL}, -2.0) "
        rf"rectangle ({XEND + 0.8:.1f}, 1.6);",
        rf"    \fill[black!7] ({XL}, 0.5) rectangle ({XEND + 0.8:.1f}, 2.5);",
        rf"    \draw[draw=black!12, line width=0.3pt, rounded corners=1.2mm] ({XL}, -2.0) "
        rf"rectangle ({XEND + 0.8:.1f}, {y_end:.1f});",
        r"  \end{pgfonlayer}",
    ]

    tail = rf"""
\end{{tikzpicture}}
\caption{{Syntax trees and agent-generated ast-grep rules for PEP~604 (union
types) from Figure~\ref{{fig:modern-vs-legacy}}. The boxed node is what the rule
matches; bold colored nodes are additionally constrained.}}
\Description{{Legacy and modern forms of union-type annotations side by side,
their ast-grep syntax trees, and the YAML rules that match them.}}
\label{{fig:pep-ast}}
\end{{figure}}
"""

    Path(__file__).with_suffix(".tex").write_text(_head() + "\n".join(out) + tail)


if __name__ == "__main__":
    main()
