"""Small, dependency-free SVG figures for reproducible experiment reports."""

from __future__ import annotations

from html import escape
from pathlib import Path
import re
from textwrap import wrap
from typing import Iterable


def _save(
    path: Path,
    title: str,
    body: list[str],
    *,
    width: int = 1050,
    height: int = 650,
    note: str = "",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    notes = wrap(note, width=max(30, (width - 44) // 6)) if note else []
    note_start = height - 12
    height += max(0, len(notes) - 1) * 15
    header = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        f"<title>{escape(title)}</title>",
        "<style>text{font:12px sans-serif;fill:#263238}.title{font-size:19px;font-weight:bold}.note{font-size:11px;fill:#546e7a}</style>",
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="22" y="30" class="title">{escape(title)}</text>',
    ]
    for index, line in enumerate(notes):
        header.append(
            f'<text x="22" y="{note_start + index * 15}" class="note">{escape(line)}</text>'
        )
    path.write_text("\n".join(header + body + ["</svg>"]), encoding="utf-8")


def placeholder(path: Path, title: str, message: str) -> None:
    _save(path, title, [f'<text x="30" y="100">{escape(message)}</text>'], height=180)


def bars(
    path: Path,
    title: str,
    data: Iterable[tuple[str, float | None]],
    *,
    note: str = "",
    limit: int = 35,
) -> None:
    rows = [(str(label), float(value)) for label, value in data if value is not None]
    rows.sort(key=lambda row: (-row[1], row[0]))
    if not rows:
        placeholder(path, title, "No comparable observations available.")
        return
    original = len(rows)
    rows = rows[:limit]
    height = max(210, 85 + len(rows) * 25)
    left = max(360, 20 + max(len(label) for label, _ in rows) * 7)
    right = left + 590
    low = min(0, min(value for _, value in rows))
    high = max(0, max(value for _, value in rows))
    span = high - low or 1
    zero = left + (0 - low) / span * (right - left)
    body = [
        f'<line x1="{zero:.2f}" y1="50" x2="{zero:.2f}" y2="{height-35}" stroke="#78909c"/>'
    ]
    for index, (label, value) in enumerate(rows):
        y = 58 + index * 25
        point = left + (value - low) / span * (right - left)
        body.extend(
            [
                f'<text x="{left - 8}" y="{y + 13}" text-anchor="end">{escape(label)}</text>',
                f'<rect x="{min(point, zero):.2f}" y="{y}" width="{abs(point-zero):.2f}" height="18" fill="#1976a3"/>',
                f'<text x="{max(point, zero) + 5:.2f}" y="{y + 13}">{value:.4g}</text>',
            ]
        )
    if original > limit:
        note = f"Top {limit} of {original}; complete data in accompanying CSV. " + note
    _save(path, title, body, width=right + 100, height=height, note=note)


def heatmap(
    path: Path,
    title: str,
    xlabels: list[str],
    ylabels: list[str],
    values: dict[tuple[str, str], float | None],
    *,
    note: str = "",
    limit: int = 45,
) -> None:
    if not xlabels or not ylabels:
        placeholder(path, title, "No comparable observations available.")
        return
    xall, yall = len(xlabels), len(ylabels)
    xlabels, ylabels = xlabels[:limit], ylabels[:limit]
    cell = max(22, min(58, 800 // max(len(xlabels), 1)))
    left = max(250, 20 + max(len(label) for label in ylabels) * 7)
    top = max(200, 70 + max(len(label) for label in xlabels) * 6)
    width, height = (
        max(650, left + cell * len(xlabels) + 40),
        top + cell * len(ylabels) + 45,
    )
    body = []
    finite = [value for value in values.values() if value is not None]
    maximum = max(finite, default=1) or 1
    for j, label in enumerate(xlabels):
        x = left + (j + 0.5) * cell
        body.append(
            f'<text transform="translate({x:.2f},{top-8}) rotate(-55)" text-anchor="start">{escape(label)}</text>'
        )
    for i, ylabel in enumerate(ylabels):
        y = top + i * cell
        body.append(
            f'<text x="{left-8}" y="{y + cell*.65:.2f}" text-anchor="end">{escape(ylabel)}</text>'
        )
        for j, xlabel in enumerate(xlabels):
            value = values.get((xlabel, ylabel))
            intensity = max(0, min(1, value / maximum)) if value is not None else 0
            color = (
                f"rgb({int(236-204*intensity)},{int(246-113*intensity)},{int(250-80*intensity)})"
                if value is not None
                else "#e4e4e4"
            )
            x = left + j * cell
            body.append(
                f'<rect x="{x}" y="{y}" width="{cell-1}" height="{cell-1}" fill="{color}"><title>{escape(xlabel)} / {escape(ylabel)}: {value if value is not None else "unavailable"}</title></rect>'
            )
            if cell >= 40:
                body.append(
                    f'<text x="{x+cell/2:.2f}" y="{y+cell*.65:.2f}" text-anchor="middle">{value:.2f}</text>'
                    if value is not None
                    else f'<text x="{x+cell/2:.2f}" y="{y+cell*.65:.2f}" text-anchor="middle">—</text>'
                )
    if xall > limit or yall > limit:
        note = (
            f"Display truncated to {limit} rows/columns; complete data in CSV. " + note
        )
    _save(
        path,
        title,
        body,
        width=width,
        height=height,
        note=note + " Gray = unavailable; color scale relative to maximum.",
    )


def lines(
    path: Path,
    title: str,
    series: dict[str, list[tuple[str, float | None]]],
    *,
    note: str = "",
) -> None:
    def order(value: str):
        return tuple(
            (1, int(part)) if part.isdigit() else (0, part)
            for part in re.split(r"(\d+)", str(value))
        )

    labels = sorted({x for values in series.values() for x, _ in values}, key=order)
    points = [
        float(v) for values in series.values() for _, v in values if v is not None
    ]
    if not labels or not points:
        placeholder(path, title, "No comparable observations available.")
        return
    left, top, right, bottom = 85, 65, 800, 500
    high = max(points) or 1
    low = min(0, min(points))
    span = high - low or 1
    xpos = {
        value: left + index / max(1, len(labels) - 1) * (right - left)
        for index, value in enumerate(labels)
    }
    body = [
        f'<path d="M {left} {top} V {bottom} H {right}" fill="none" stroke="#78909c"/>'
    ]
    for i in range(6):
        value = low + span * i / 5
        y = bottom - (value - low) / span * (bottom - top)
        body.extend(
            [
                f'<line x1="{left}" y1="{y}" x2="{right}" y2="{y}" stroke="#eeeeee"/>',
                f'<text x="{left-7}" y="{y+4}" text-anchor="end">{value:.3g}</text>',
            ]
        )
    step = max(1, len(labels) // 12)
    for label in labels[::step]:
        body.append(
            f'<text transform="translate({xpos[label]:.1f},{bottom+15}) rotate(40)">{escape(label)}</text>'
        )
    colors = [
        "#1565c0",
        "#d84315",
        "#2e7d32",
        "#6a1b9a",
        "#00838f",
        "#ad1457",
        "#6d4c41",
        "#455a64",
    ]
    for i, (name, values) in enumerate(sorted(series.items())):
        color = colors[i % len(colors)]
        run = []
        for label, value in sorted(values, key=lambda item: order(item[0])):
            if value is None:
                if run:
                    body.append(
                        f'<polyline points="{" ".join(run)}" fill="none" stroke="{color}" stroke-width="2"/>'
                    )
                    run = []
                continue
            x, y = xpos[label], bottom - (value - low) / span * (bottom - top)
            run.append(f"{x:.2f},{y:.2f}")
            body.append(
                f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{color}"><title>{escape(name)}: {escape(label)} = {value}</title></circle>'
            )
        if run:
            body.append(
                f'<polyline points="{" ".join(run)}" fill="none" stroke="{color}" stroke-width="2"/>'
            )
        body.extend(
            [
                f'<rect x="825" y="{75+i*21}" width="12" height="12" fill="{color}"/>',
                f'<text x="843" y="{85+i*21}">{escape(name)}</text>',
            ]
        )
    _save(
        path,
        title,
        body,
        height=max(650, 120 + len(series) * 21),
        width=1250,
        note=note,
    )
