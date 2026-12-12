import os

from oenocorpus.collect.listing import Candidate, Listing
from oenocorpus.collect.store import (
    DONE_STATUSES,
    StateLog,
    is_done,
    load_listing,
    page_path,
    raw_path,
    save_listing,
    sha256_hex,
    write_atomic,
)


def test_raw_path_is_safe_for_doi(tmp_path):
    p = raw_path(tmp_path, "10.1/a/b")
    assert p.parent == tmp_path / "docs"
    assert "/" not in p.name and p.name.endswith(".xml")
    assert tmp_path in p.parents


def test_page_path_in_pages_dir(tmp_path):
    p = page_path(tmp_path, "10.1/a/b")
    assert p.parent == tmp_path / "pages"
    assert "/" not in p.name and p.name.endswith(".html")
    assert tmp_path in p.parents


def test_write_atomic_leaves_no_temp(tmp_path):
    target = tmp_path / "deep" / "dir" / "f.xml"
    write_atomic(target, b"one")
    write_atomic(target, b"two")
    assert target.read_bytes() == b"two"
    assert [p.name for p in target.parent.iterdir()] == ["f.xml"]


def _event(source_id="10.1/a", status="ok", **kw):
    return {"source_id": source_id, "status": status, "sha256": None, **kw}


def test_latest_wins(tmp_path):
    log = StateLog(tmp_path / "state.jsonl")
    log.append(_event(status="failed"))
    log.append(_event(status="ok"))
    log.append(_event("10.1/b", status="no-channel"))
    latest = log.latest()
    assert latest["10.1/a"]["status"] == "ok"
    assert latest["10.1/b"]["status"] == "no-channel"
    assert log.skipped_lines == 0


def test_latest_without_file(tmp_path):
    log = StateLog(tmp_path / "missing.jsonl")
    assert log.latest() == {}
    assert log.skipped_lines == 0


def test_truncated_last_line_ignored(tmp_path):
    path = tmp_path / "state.jsonl"
    path.write_text('{"source_id": "a", "status": "ok"}\n{"source_id": "x", "sta', encoding="utf-8")
    log = StateLog(path)
    latest = log.latest()
    assert set(latest) == {"a"}
    assert log.skipped_lines == 1


def test_append_after_truncated_line_is_readable(tmp_path):
    path = tmp_path / "state.jsonl"
    path.write_text('{"source_id": "x", "sta', encoding="utf-8")
    log = StateLog(path)
    log.append(_event("10.1/n"))
    latest = log.latest()
    assert latest["10.1/n"]["status"] == "ok"
    assert log.skipped_lines == 1


def _ok_event(raw_dir, sid="10.1/a", data=b"<article/>", **kw):
    write_atomic(raw_path(raw_dir, sid), data)
    return {"source_id": sid, "status": "ok", "sha256": sha256_hex(data), **kw}


def test_is_done_ok_requires_matching_raw(tmp_path):
    ev = _ok_event(tmp_path)
    assert is_done(ev, tmp_path) is True
    write_atomic(raw_path(tmp_path, "10.1/a"), b"changed")
    assert is_done(ev, tmp_path) is False
    raw_path(tmp_path, "10.1/a").unlink()
    assert is_done(ev, tmp_path) is False


def test_is_done_ok_with_page_requires_page(tmp_path):
    page = b"<html/>"
    ev = _ok_event(tmp_path, page_sha256=sha256_hex(page))
    assert is_done(ev, tmp_path) is False  # page not saved yet
    write_atomic(page_path(tmp_path, "10.1/a"), page)
    assert is_done(ev, tmp_path) is True
    write_atomic(page_path(tmp_path, "10.1/a"), b"<html>other</html>")
    assert is_done(ev, tmp_path) is False
    page_path(tmp_path, "10.1/a").unlink()
    assert is_done(ev, tmp_path) is False


def test_is_done_ok_with_null_page_ignores_page(tmp_path):
    ev = _ok_event(tmp_path, page_sha256=None)
    assert is_done(ev, tmp_path) is True


def test_is_done_terminal_statuses_and_none(tmp_path):
    assert DONE_STATUSES == frozenset({"no-channel", "skipped-license"})
    assert is_done(_event(status="no-channel"), tmp_path) is True
    assert is_done(_event(status="skipped-license"), tmp_path) is True
    assert is_done(None, tmp_path) is False


def test_failed_is_never_done(tmp_path):
    ev = _ok_event(tmp_path)
    ev["status"] = "failed"
    assert is_done(ev, tmp_path) is False


def test_listing_roundtrip(tmp_path):
    cand = Candidate(
        collection="oeno-one", source_id="10.1/a", doi="10.1/a", pmcid=None, title="T", abstract="",
        year=2020, authors=["A"], venue="V", language="en", api_license_raw=None,
        api_license_source="Crossref", links=[], work_type="journal-article", is_preprint=False,
        page_url="https://journal.example.org/a",
    )
    listing = Listing("oeno-one", "issn:1", "2026-01-02", [cand])
    assert load_listing(tmp_path, "oeno-one") is None
    save_listing(tmp_path, listing)
    assert (tmp_path / "listing" / "oeno-one.json").exists()
    assert load_listing(tmp_path, "oeno-one") == listing
    assert not any(p.name.startswith(".") or p.suffix == ".tmp" for p in (tmp_path / "listing").iterdir())
    assert os.listdir(tmp_path / "listing") == ["oeno-one.json"]


def test_long_id_is_written_and_read_back(tmp_path):
    sid = "10.1/" + "a" * 395
    path = raw_path(tmp_path, sid)
    assert len(path.name.encode()) <= 255
    write_atomic(path, b"<x/>")
    assert path.read_bytes() == b"<x/>"


def test_long_ids_differing_only_at_the_end_have_different_names(tmp_path):
    base = "10.1/" + "a" * 395
    assert raw_path(tmp_path, base + "1").name != raw_path(tmp_path, base + "2").name
    assert page_path(tmp_path, base + "1").name != page_path(tmp_path, base + "2").name


def test_short_id_keeps_its_name(tmp_path):
    assert raw_path(tmp_path, "10.1/a b").name == "10.1%2Fa%20b.xml"
