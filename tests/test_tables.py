import re
import time
from pathlib import Path

from oenocorpus.collect.tables import table_to_markdown
from oenocorpus.xmlsafe import parse_xml

FIX = Path(__file__).parent / "fixtures"


def wrap(table_id):
    root = parse_xml((FIX / "jats" / "tables.xml").read_bytes())
    return next(e for e in root.iter() if e.get("id") == table_id)


def cell_count(line):
    return len(re.findall(r"(?<!\\)\|", line)) - 1


def test_simple_table_with_header():
    assert table_to_markdown(wrap("t1")) == (
        "Table 1. Doses tested.\n\n"
        "| Dose | Outcome |\n"
        "|---|---|\n"
        "| 25 g/hL | complete |\n"
        "| 40 g/hL | complete |"
    )


def test_tricky_table_exact_markdown():
    assert table_to_markdown(wrap("t2")) == (
        "Table 2. Tricky | table\n\n"
        "|  |  |  |\n"
        "|---|---|---|\n"
        "| a\\|b | line one line two | x |\n"
        "| wide |  | y |\n"
        "| tall | p | q |\n"
        "|  | r | s |"
    )


def test_every_row_has_same_column_count():
    for table_id in ("t1", "t2"):
        lines = [
            line for line in table_to_markdown(wrap(table_id)).splitlines() if line.startswith("|")
        ]
        assert len({cell_count(line) for line in lines}) == 1


def test_image_only_table_is_none():
    assert table_to_markdown(wrap("t3")) is None


def test_footnotes_after_table():
    element = parse_xml(
        b"<table-wrap><table><tbody><tr><td>a</td></tr></tbody></table>"
        b"<table-wrap-foot><fn><label>*</label><p>First\n  note.</p></fn>"
        b"<fn><p>Second note.</p></fn></table-wrap-foot></table-wrap>"
    )
    assert table_to_markdown(element) == (
        "|  |\n|---|\n| a |\n\n* First note.\nSecond note."
    )


def test_bad_span_values_count_as_one():
    element = parse_xml(
        b'<table-wrap><table><tbody><tr><td colspan="x">a</td><td rowspan="0">b</td></tr>'
        b"<tr><td>c</td><td>d</td></tr></tbody></table></table-wrap>"
    )
    assert table_to_markdown(element) == (
        "|  |  |\n|---|---|\n| a | b |\n| c | d |"
    )


def test_huge_spans_are_capped():
    element = parse_xml(
        b'<table-wrap><table><tbody><tr><td colspan="100000000">a</td></tr>'
        b'<tr><td rowspan="100000000">b</td></tr><tr><td>c</td></tr></tbody></table></table-wrap>'
    )
    start = time.perf_counter()
    result = table_to_markdown(element)
    assert time.perf_counter() - start < 1
    assert max(cell_count(line) for line in result.splitlines() if line.startswith("|")) <= 100


def test_caption_children_joined_with_space():
    element = parse_xml(
        b"<table-wrap><label>T</label><caption><title>A</title><p>B</p></caption>"
        b"<table><tbody><tr><td>x</td></tr></tbody></table></table-wrap>"
    )
    assert table_to_markdown(element).startswith("T. A B\n\n")
