"""JATS tables as Markdown: spans expanded, every row the same width, nothing promoted to header."""

import re
import xml.etree.ElementTree as ET


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _squash(element: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(element.itertext())).strip()


MAX_SPAN = 100  # colspan/rowspan come from untrusted XML: cap them


def _span(value: str | None) -> int:
    try:
        return min(max(int(value), 1), MAX_SPAN) if value is not None else 1
    except ValueError:
        return 1


def _cell_text(cell: ET.Element) -> str:
    return _squash(cell).replace("|", "\\|")


def _rows(table: ET.Element) -> tuple[list[list[str]], bool]:
    """Grid of rows with spans expanded; True when the first row came from thead."""
    grid: list[list[str]] = []
    first_in_head = False
    pending: dict[int, int] = {}  # column -> rows still covered by a rowspan above
    seen_head_row = False
    for tr in table.iter():
        if _name(tr) != "tr":
            continue
        cells = [c for c in tr if _name(c) in ("th", "td")]
        if not cells:
            continue
        row: list[str] = []

        def skip_covered() -> None:
            while pending.get(len(row), 0) > 0:
                pending[len(row)] -= 1
                row.append("")

        for cell in cells:
            skip_covered()
            colspan, rowspan = _span(cell.get("colspan")), _span(cell.get("rowspan"))
            start = len(row)
            row.append(_cell_text(cell))
            row.extend("" for _ in range(colspan - 1))
            if rowspan > 1:
                for col in range(start, start + colspan):
                    pending[col] = rowspan - 1
        skip_covered()
        if not seen_head_row and tr in _thead_rows(table):
            seen_head_row = True
            first_in_head = not grid
        grid.append(row)
    return grid, first_in_head


def _thead_rows(table: ET.Element) -> list[ET.Element]:
    return [tr for head in table.iter() if _name(head) == "thead" for tr in head if _name(tr) == "tr"]


def _notes(foot: ET.Element) -> list[str]:
    notes: list[str] = []
    for child in foot:
        kind = _name(child)
        if kind == "fn-group":
            notes.extend(_notes(child))
        elif kind == "fn":
            text = " ".join(t for t in (_squash(part) for part in child) if t)
            if text:
                notes.append(text)
        elif kind == "p":
            text = _squash(child)
            if text:
                notes.append(text)
    return notes


def table_to_markdown(table_wrap: ET.Element) -> str | None:
    table = next((e for e in table_wrap.iter() if _name(e) == "table"), None)
    if table is None:
        return None
    grid, header_from_thead = _rows(table)
    if not grid:
        return None
    width = max(len(row) for row in grid)
    grid = [row + [""] * (width - len(row)) for row in grid]
    header = grid.pop(0) if header_from_thead else [""] * width

    def line(cells: list[str]) -> str:
        return "| " + " | ".join(cells) + " |"

    lines = [line(header), "|" + "|".join("---" for _ in header) + "|", *map(line, grid)]

    parts = []
    label = next((_squash(e) for e in table_wrap if _name(e) == "label"), "")
    caption_el = next((e for e in table_wrap if _name(e) == "caption"), None)
    caption = ""
    if caption_el is not None:
        parts_text = [t for t in (_squash(part) for part in caption_el) if t]
        caption = " ".join(parts_text) if parts_text else _squash(caption_el)
    title = ". ".join(p for p in (label, caption) if p)
    if title:
        parts.append(title)
    parts.append("\n".join(lines))
    foot = next((e for e in table_wrap if _name(e) == "table-wrap-foot"), None)
    if foot is not None and (notes := _notes(foot)):
        parts.append("\n".join(notes))
    return "\n\n".join(parts)
