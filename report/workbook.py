r"""Generic formatted-Excel writer.

Takes an ordered list of sheets and renders them. Nothing here knows about
idioms or PEPs - the pipeline decides what the sheets are.

Two hard-won rules are enforced centrally so no caller can reintroduce them:

  _force_text  openpyxl binds any str starting with "=" as a FORMULA. The
               reference regex "==\s*(True|False|None)" was written as <f> and
               Excel discarded it on open ("Removed Records: Formula"). Every
               formula-typed cell is reset to text.
  lock-tolerant  On Windows an open Excel window holds an exclusive lock, so a
               re-run would otherwise die with PermissionError after doing all
               the work. Falls back to a suffixed filename and says so.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
MAX_WIDTH, MIN_WIDTH = 78, 9

RED, AMBER, GREEN = "F8696B", "FFEB84", "63BE7B"
BAD_FILL, BAD_FONT = PatternFill("solid", fgColor="FFC7CE"), Font(color="9C0006")


def _force_text(ws) -> None:
    """Reset any cell openpyxl inferred as a formula or an error value to text.

    "f" is the one that bit us: a str starting with "=" is bound as a FORMULA.
    "e" is the same class of bug - a value like "#REF!" or "#N/A" appearing in a
    message or snippet is inferred as an Excel ERROR VALUE. Neither is ever
    intended here; every cell in this workbook is data.

    Note this does NOT neutralise the "+"/"-"/"@" spreadsheet-injection
    prefixes. openpyxl does not type those as formulas, so there is nothing to
    reset; guarding them would need quotePrefix, which is not done here.
    """
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type in ("f", "e"):
                cell.data_type = "s"


def _autosize(ws, df: pd.DataFrame) -> None:
    for i, col in enumerate(df.columns, start=1):
        header = len(str(col))
        try:
            q = df[col].astype(str).str.len().quantile(0.92)
            body = 0.0 if pd.isna(q) else float(q)
        except (TypeError, ValueError):
            body = 0.0
        ws.column_dimensions[get_column_letter(i)].width = max(
            MIN_WIDTH, min(MAX_WIDTH, int(max(header, body)) + 3)
        )


def _style(ws, df: pd.DataFrame, wrap_all: bool = False) -> None:
    for cell in ws[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    if len(df):
        ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 30
    _force_text(ws)
    _autosize(ws, df)
    if wrap_all:
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")


def _pct_scale(ws, df: pd.DataFrame, column: str) -> None:
    if column not in df.columns or not len(df):
        return
    col = get_column_letter(list(df.columns).index(column) + 1)
    ws.conditional_formatting.add(
        f"{col}2:{col}{len(df) + 1}",
        ColorScaleRule(start_type="num", start_value=0, start_color=RED,
                       mid_type="num", mid_value=75, mid_color=AMBER,
                       end_type="num", end_value=100, end_color=GREEN),
    )


def _flag(ws, df: pd.DataFrame, column: str, values: list[str]) -> None:
    if column not in df.columns or not len(df):
        return
    col = get_column_letter(list(df.columns).index(column) + 1)
    for v in values:
        ws.conditional_formatting.add(
            f"{col}2:{col}{len(df) + 1}",
            CellIsRule(operator="equal", formula=[f'"{v}"'], fill=BAD_FILL, font=BAD_FONT),
        )


def _write_to(sheets: list[dict], out_path: Path) -> Path:
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        for spec in sheets:
            df = pd.DataFrame(spec["rows"])
            if df.empty:
                df = pd.DataFrame([{"(no rows)": ""}])
            df.to_excel(writer, sheet_name=spec["name"][:31], index=False)
            ws = writer.sheets[spec["name"][:31]]
            _style(ws, df, wrap_all=spec.get("wrap", False))
            for c in spec.get("pct_columns", []):
                _pct_scale(ws, df, c)
            for c, vals in spec.get("flag_columns", {}).items():
                _flag(ws, df, c, vals)
            for c, w in spec.get("widths", {}).items():
                if c in df.columns:
                    ws.column_dimensions[get_column_letter(list(df.columns).index(c) + 1)].width = w
    return out_path


def write(sheets: list[dict], out_path: Path) -> tuple[Path, str | None]:
    """Write the workbook. Returns (path, note) - note set if a fallback was used."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return _write_to(sheets, out_path), None
    except PermissionError:
        alt = out_path.with_name(f"{out_path.stem}__locked-rerun{out_path.suffix}")
        _write_to(sheets, alt)
        return alt, (f"{out_path.name} is locked (open in Excel?); wrote {alt.name} instead. "
                     "Close the workbook and re-run to refresh in place.")
