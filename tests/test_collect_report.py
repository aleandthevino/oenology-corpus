import json
from pathlib import Path

from oenocorpus.collect.doclicense import PAGE_SOURCE
from oenocorpus.collect.report import collect_stats, mb, render_collection_report, write_report

PAGE_EV = f"{PAGE_SOURCE} (https://example.com/a)"
JATS_EV = "JATS da europepmc (https://example.com/x.xml)"
CONFIG = [
    {"collection": "oeno-one", "label": "OENO One", "via": "crossref", "issn": "1", "expected_title": "OENO One",
     "relevance": "not-viticulture-only"},
    {"collection": "mdpi-beverages", "label": "Beverages (MDPI)", "via": "crossref", "issn": "2",
     "expected_title": "Beverages", "relevance": "enology-terms"},
]
ONE = {"oeno-one": {"query": "q", "retrieved": "2026-03-01", "listed": 9}}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _jsonl(path: Path, rows: list[dict]) -> None:
    _write(path, "".join(json.dumps(r) + "\n" for r in rows))


def _setup(root: Path, listings=None) -> None:
    _write(root / "sources/collection.json", json.dumps(CONFIG))
    if listings is not None:
        _write(root / "sources/listings.json", json.dumps(listings))


def _row(sid, collection="oeno-one", status="collected", evidence=None, language="en"):
    return {"source_id": sid, "collection": collection, "text_status": status, "language": language,
            "in_corpus": status == "collected", **({"license_evidence": evidence} if evidence else {})}


def _record(sid, texts=("a b c",), tables=()):
    return {"source_id": sid, "sections": [{"text": t} for t in texts], "tables": list(tables)}


def _corpus(root: Path, collection: str, records: list[dict]) -> int:
    path = root / "corpus" / collection / "part-001.jsonl"
    _jsonl(path, records)
    return path.stat().st_size


def _by(stats, name):
    return next(s for s in stats if s.collection == name)


def _text(root: Path) -> str:
    return (root / "docs/collection.md").read_text(encoding="utf-8")


def test_stats_from_repo_files(tmp_path):
    _setup(tmp_path, listings={
        "oeno-one": {"query": "issn:1", "retrieved": "2026-03-01", "listed": 20},
        "mdpi-beverages": {"query": "issn:2", "retrieved": "2026-03-02", "listed": 5}})
    _jsonl(tmp_path / "sources/registry.jsonl", [
        {"source_id": "manual", "in_corpus": False},
        _row("c1", evidence=PAGE_EV), _row("c2", evidence=JATS_EV, language="fr"),
        _row("l1", status="license"), _row("n1", status="no-channel"), _row("b1", status="no-body"),
        _row("f1", status="failed"), _row("m1", "mdpi-beverages", language="fr")])
    _jsonl(tmp_path / "sources/excluded.jsonl", [
        {"source_id": "e1", "collection": "oeno-one", "code": "relevance"},
        {"source_id": "e2", "collection": "oeno-one", "code": "duplicate"},
        {"source_id": "e3", "collection": "oeno-one", "code": "preprint"},
        {"source_id": "e4", "collection": "oeno-one", "code": "notice"},
        {"source_id": "e5", "collection": "oeno-one", "code": "type"}])
    _jsonl(tmp_path / "sources/license-mismatches.jsonl", [{"collection": "oeno-one", "source_id": "c1"}])
    size = _corpus(tmp_path, "oeno-one", [_record("c1"), _record("c2")])
    stats = collect_stats(tmp_path)
    s = _by(stats, "oeno-one")
    assert (s.label, s.listed, s.query, s.listed_on) == ("OENO One", 20, "issn:1", "2026-03-01")
    assert (s.registry, s.corpus, s.license, s.no_channel, s.no_body, s.failed) == (6, 2, 1, 1, 1, 1)
    assert (s.relevance, s.duplicates, s.other_excluded) == (1, 1, 3)
    assert s.not_attempted == 20 - 6 - 1 - 1 - 3
    assert (s.non_english_kept, s.mismatches, s.words, s.bytes) == (1, 1, 6, size)
    assert (s.license_from_page, s.license_from_jats) == (1, 1)
    # the other source's rule is enology-terms: non-English documents are not counted there
    assert _by(stats, "mdpi-beverages").non_english_kept == 0


def test_licence_source_counts(tmp_path):
    _setup(tmp_path, listings=ONE)
    _jsonl(tmp_path / "sources/registry.jsonl", [
        _row("a", evidence=PAGE_EV), _row("b", evidence=PAGE_EV), _row("c", evidence=JATS_EV),
        _row("d", status="license", evidence=PAGE_EV)])
    _corpus(tmp_path, "oeno-one", [_record("a"), _record("b"), _record("c")])
    s = _by(collect_stats(tmp_path), "oeno-one")
    assert (s.license_from_page, s.license_from_jats) == (2, 1)
    assert write_report(tmp_path) == 0
    text = _text(tmp_path)
    assert "Licenza dalla pagina" in text and "Licenza dal JATS" in text
    assert "Incoerenze" not in text


def test_licence_source_incoherence(tmp_path):
    _setup(tmp_path, listings=ONE)
    _jsonl(tmp_path / "sources/registry.jsonl", [_row("a", evidence="Crossref: CC-BY")])
    _corpus(tmp_path, "oeno-one", [_record("a")])
    s = _by(collect_stats(tmp_path), "oeno-one")
    assert (s.license_from_page, s.license_from_jats) == (0, 0)
    assert write_report(tmp_path) == 1
    text = _text(tmp_path)
    assert text.index("Incoerenze") < text.index("Criteri e scelte")


def test_words_and_bytes_measured(tmp_path):
    _setup(tmp_path, listings=ONE)
    size = _corpus(tmp_path, "oeno-one", [
        _record("a", texts=("uno due tre",)), _record("b", texts=("1 2", "3 4 5"), tables=["a b c d"])])
    # a registry line is not a corpus file: only corpus/<collection>/*.jsonl counts
    _write(tmp_path / "corpus/oeno-one/note.txt", "x" * 100)
    s = _by(collect_stats(tmp_path), "oeno-one")
    assert (s.words, s.bytes) == (3 + 5 + 4, size)


def test_not_attempted(tmp_path):
    _setup(tmp_path, listings={"oeno-one": {"query": "q", "retrieved": "2026-03-01", "listed": 10}})
    _jsonl(tmp_path / "sources/registry.jsonl", [_row(f"f{i}", status="failed") for i in range(4)])
    _jsonl(tmp_path / "sources/excluded.jsonl", [
        {"source_id": f"e{i}", "collection": "oeno-one", "code": "relevance"} for i in range(3)])
    assert _by(collect_stats(tmp_path), "oeno-one").not_attempted == 3


def test_incoherence_flagged(tmp_path):
    _setup(tmp_path, listings=ONE)
    _jsonl(tmp_path / "sources/registry.jsonl", [_row("a", evidence=JATS_EV)])
    assert write_report(tmp_path) == 1
    text = _text(tmp_path)
    assert "## Incoerenze" in text and "oeno-one" in text


def test_negative_not_attempted_flagged(tmp_path):
    _setup(tmp_path, listings={"oeno-one": {"query": "q", "retrieved": "2026-03-01", "listed": 1}})
    _jsonl(tmp_path / "sources/registry.jsonl", [_row("a", status="failed"), _row("b", status="failed")])
    assert write_report(tmp_path) == 1
    assert "## Incoerenze" in _text(tmp_path)


def test_zero_sources_listed(tmp_path):
    _setup(tmp_path)
    stats = collect_stats(tmp_path)
    assert [s.collection for s in stats] == ["oeno-one", "mdpi-beverages"]
    assert all(s.listed == 0 and s.corpus == 0 and s.bytes == 0 for s in stats)
    assert write_report(tmp_path) == 0
    text = _text(tmp_path)
    assert "OENO One" in text and "Beverages (MDPI)" in text


def test_probes_section(tmp_path):
    _setup(tmp_path)
    _write(tmp_path / "docs/probes/oeno-one.json", json.dumps({
        "collection": "oeno-one", "date": "2026-03-05", "seed": 7, "n": 5, "listed": 10,
        "documents": [{"source_id": "crossref-x", "status": "ok", "channel": "europepmc", "note": "tutto bene"}],
        "summary": {"ok": 1}}))
    write_report(tmp_path)
    text = _text(tmp_path)
    assert "Prove su 5 documenti" in text
    for part in ("2026-03-05", "crossref-x", "ok", "europepmc", "tutto bene"):
        assert part in text


def test_checks_included_or_placeholder(tmp_path):
    _setup(tmp_path)
    write_report(tmp_path)
    assert "Non ancora eseguiti." in _text(tmp_path)
    _write(tmp_path / "docs/collection-checks.md", "Controllato a mano: tutto in ordine.")
    write_report(tmp_path)
    text = _text(tmp_path)
    assert "Controllato a mano: tutto in ordine." in text and "Non ancora eseguiti." not in text


def test_totals_row_with_all_sources_held(tmp_path):
    _setup(tmp_path, listings={"oeno-one": {"held": "a"}, "mdpi-beverages": {"held": "b"}})
    text = render_collection_report(collect_stats(tmp_path), {}, None)
    lines = text.splitlines()
    header = next(line for line in lines if line.startswith("| Fonte |"))
    totals = next(line for line in lines if line.startswith("| **Totale**"))
    assert totals.count("|") == header.count("|")
    cells = [c.strip() for c in totals.strip("|").split("|")]
    assert cells[1:15] == ["0"] * 14 and cells[15] == "0,0"


def test_unexpected_text_status_is_incoherent(tmp_path):
    _setup(tmp_path, listings=ONE)
    _jsonl(tmp_path / "sources/registry.jsonl", [_row("a", status="strano")])
    assert write_report(tmp_path) == 1
    assert "## Incoerenze" in _text(tmp_path)


def test_mb_italian_format():
    assert mb(1572864) == "1,5"
    assert mb(0) == "0,0"


def test_held_source_row(tmp_path):
    _setup(tmp_path, listings={
        "oeno-one": {"query": "q", "retrieved": "2026-03-01", "listed": 4},
        "mdpi-beverages": {"held": "licenza da chiarire"}})
    _jsonl(tmp_path / "sources/registry.jsonl", [_row("a", status="failed")])
    text = render_collection_report(collect_stats(tmp_path), {}, None)
    assert "sospesa: licenza da chiarire" in text
    totals = next(line for line in text.splitlines() if line.startswith("| **Totale**"))
    assert totals.split("|")[2].strip() == "4"
