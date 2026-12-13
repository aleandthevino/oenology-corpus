import json
from collections import Counter
from pathlib import Path

import pytest

from oenocorpus.census.http import CensusError
from oenocorpus.collect import __main__ as cli
from oenocorpus.collect.build import BuildError
from oenocorpus.collect.listing import Candidate, Listing
from oenocorpus.collect.store import save_listing

MAILTO = "tester@example.com"
CONFIG = [
    {"collection": "oeno-one", "label": "OENO One", "via": "crossref", "issn": "1", "expected_title": "OENO One",
     "relevance": "not-viticulture-only"},
]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _jsonl(path: Path, rows: list[dict]) -> None:
    _write(path, "".join(json.dumps(r) + "\n" for r in rows))


class FakeClient:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def root(tmp_path, monkeypatch):
    _write(tmp_path / "sources/collection.json", json.dumps(CONFIG))
    _write(tmp_path / "sources/enology-terms.txt", "wine\n")
    monkeypatch.setenv(cli.MAILTO_ENV, MAILTO)
    monkeypatch.setattr(cli, "make_client", lambda **kw: FakeClient())
    return tmp_path


def _cand(sid: str, title: str) -> Candidate:
    return Candidate(collection="oeno-one", source_id=sid, doi=None, pmcid=None, title=title, abstract="",
                     year=2020, authors=[], venue="OENO One", language="en", api_license_raw=None,
                     api_license_source="crossref", links=[], work_type="journal-article", is_preprint=False)


def test_unknown_collection_exits_two(root, capsys):
    assert cli.main(["fetch", "bio-web-of-conferences"], root) == 2
    err = capsys.readouterr().err
    assert "bio-web-of-conferences" in err and len(err.strip().splitlines()) == 1
    assert cli.main(["sample", "bio-web-of-conferences"], root) == 2


def test_missing_mailto_exits_two(root, monkeypatch, capsys):
    monkeypatch.delenv(cli.MAILTO_ENV)
    assert cli.main(["fetch", "oeno-one"], root) == 2
    assert cli.MAILTO_ENV in capsys.readouterr().err
    assert cli.main(["probe", "oeno-one"], root) == 2


def test_probe_writes_file(root, monkeypatch, capsys):
    result = {"collection": "oeno-one", "date": "2026-03-05", "seed": 1, "n": 5, "listed": 3, "summary": {},
              "documents": [{"source_id": "crossref-x", "status": "no-channel", "channel": None,
                             "note": "nessun canale è più lungo à"}]}
    seen = {}

    def fake(client, cfg, raw_dir, terms, **kw):
        seen.update(cfg=cfg.collection, raw_dir=raw_dir, n=kw["n"])
        return result

    monkeypatch.setattr(cli, "probe_collection", fake)
    assert cli.main(["probe", "oeno-one", "--n", "3"], root) == 0
    written = (root / "docs/probes/oeno-one.json").read_text(encoding="utf-8")
    assert json.loads(written) == result and "à" in written and written.startswith("{\n  ")
    assert seen == {"cfg": "oeno-one", "raw_dir": root / "raw", "n": 3}
    out = capsys.readouterr().out
    assert "crossref-x" in out and "no-channel" in out and "nessun canale" in out


def test_fetch_passes_flags(root, monkeypatch, capsys):
    seen = {}

    def fake(client, cfg, raw_dir, terms, **kw):
        seen.update(kw, terms=terms)
        kw["progress"](Counter(ok=25))
        return Counter(ok=26, **{"no-channel": 2})

    monkeypatch.setattr(cli, "fetch_collection", fake)
    args = ["fetch", "oeno-one", "--limit", "5", "--retry-failed", "--retry-no-channel"]
    assert cli.main(args, root) == 0
    assert (seen["limit"], seen["retry_failed"], seen["retry_no_channel"], seen["relist"]) == (5, True, True, False)
    assert seen["terms"] == ("wine",)
    captured = capsys.readouterr()
    assert "25" in captured.err and "ok=26" in captured.out
    assert cli.main(["fetch", "oeno-one", "--relist"], root) == 0
    assert seen["relist"] is True and seen["limit"] is None


def test_build_prints_counters(root, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build", lambda *a, **kw: {"oeno-one": Counter(collected=3)})
    assert cli.main(["build"], root) == 0
    assert "oeno-one: collected=3" in capsys.readouterr().out


def test_build_error_exits_one(root, monkeypatch, capsys):
    def fail(*a, **kw):
        raise BuildError("registro rotto\nseconda riga")

    monkeypatch.setattr(cli, "build", fail)
    assert cli.main(["build"], root) == 1
    err = capsys.readouterr().err
    assert "registro rotto" in err and len(err.strip().splitlines()) == 1


def test_listing_error_exits_one(root, monkeypatch):
    def fail(*a, **kw):
        raise CensusError("elenco incompleto")

    monkeypatch.setattr(cli, "fetch_collection", fail)
    assert cli.main(["fetch", "oeno-one"], root) == 1


def test_config_error_exits_two(root, capsys):
    _write(root / "sources/collection.json", json.dumps([{"collection": "oeno-one"}]))
    assert cli.main(["build"], root) == 2
    assert capsys.readouterr().err.strip()


def test_report_subcommand(root):
    assert cli.main(["report"], root) == 0
    assert (root / "docs/collection.md").exists()
    _jsonl(root / "sources/registry.jsonl", [{"source_id": "a", "collection": "oeno-one", "text_status": "failed"}])
    assert cli.main(["report"], root) == 1


def _corpus_and_registry(root: Path) -> None:
    _jsonl(root / "corpus/oeno-one/part-0001.jsonl", [
        {"source_id": "crossref-a", "license": "CC-BY-4.0", "sections": [
            {"heading": "Abstract", "text": "riassunto da non stampare"},
            {"heading": "Introduction", "text": "Primo paragrafo. " + "x" * 600}]},
        {"source_id": "crossref-b", "license": "CC-BY-4.0", "sections": [
            {"heading": "Methods", "text": "Metodi del secondo."}]}])
    _jsonl(root / "sources/registry.jsonl", [
        {"source_id": "crossref-a", "collection": "oeno-one", "url": "https://example.com/a",
         "license_evidence": "JATS da europepmc (https://example.com/a.xml)", "text_status": "collected"},
        {"source_id": "crossref-b", "collection": "oeno-one", "url": "https://example.com/b",
         "license_evidence": "pagina", "text_status": "collected"},
        {"source_id": "crossref-n", "collection": "oeno-one", "url": "https://example.com/n",
         "text_status": "no-channel", "text_note": "pagina risponde 403"},
        {"source_id": "crossref-f", "collection": "oeno-one", "text_status": "failed", "text_note": "rete"}])


def test_sample_prints_first_paragraph(root, capsys):
    _corpus_and_registry(root)
    assert cli.main(["sample", "oeno-one", "--n", "2"], root) == 0
    out = capsys.readouterr().out
    for part in ("crossref-a", "https://example.com/a", "JATS da europepmc", "CC-BY-4.0", "Primo paragrafo.",
                 "crossref-b", "Metodi del secondo."):
        assert part in out
    assert "riassunto da non stampare" not in out
    assert "x" * 400 not in out.replace("Primo paragrafo. ", "")[400:]
    text = next(line for line in out.splitlines() if line.startswith("Primo paragrafo."))
    assert len(text) == 400


def test_sample_by_status(root, capsys):
    _corpus_and_registry(root)
    assert cli.main(["sample", "oeno-one", "--status", "no-channel"], root) == 0
    out = capsys.readouterr().out
    assert "crossref-n" in out and "https://example.com/n" in out and "pagina risponde 403" in out
    assert "crossref-a" not in out and "crossref-f" not in out


def test_sample_excluded(root, capsys):
    save_listing(root / "raw", Listing(collection="oeno-one", query="q", retrieved="2026-03-01",
                                       candidates=[_cand("crossref-e1", "Vine pruning trials")]))
    _jsonl(root / "sources/excluded.jsonl", [
        {"source_id": "crossref-e1", "collection": "oeno-one", "code": "relevance", "reason": "solo viticoltura"},
        {"source_id": "crossref-e2", "collection": "oeno-one", "code": "duplicate", "reason": "doppione"},
        {"source_id": "crossref-e3", "collection": "other", "code": "relevance", "reason": "altra fonte"}])
    assert cli.main(["sample", "oeno-one", "--status", "excluded"], root) == 0
    out = capsys.readouterr().out
    assert "crossref-e1" in out and "Vine pruning trials" in out and "solo viticoltura" in out
    assert "doppione" not in out and "altra fonte" not in out


def test_sample_empty_says_so(root, capsys):
    assert cli.main(["sample", "oeno-one"], root) == 0
    assert "nessun documento" in capsys.readouterr().out
    assert cli.main(["sample", "oeno-one", "--status", "excluded"], root) == 0
    assert "nessun documento" in capsys.readouterr().out


def test_sample_is_deterministic(root, capsys):
    _jsonl(root / "sources/registry.jsonl", [
        {"source_id": f"crossref-{i:02d}", "collection": "oeno-one", "text_status": "no-channel"}
        for i in range(30)])
    cli.main(["sample", "oeno-one", "--status", "no-channel", "--n", "4"], root)
    first = capsys.readouterr().out
    cli.main(["sample", "oeno-one", "--status", "no-channel", "--n", "4"], root)
    assert capsys.readouterr().out == first
    cli.main(["sample", "oeno-one", "--status", "no-channel", "--n", "4", "--seed", "1"], root)
    assert capsys.readouterr().out != first


def test_mailto_never_printed(root, monkeypatch, capsys):
    def fail(*a, **kw):
        raise CensusError(f"richiesta fallita per {MAILTO}")

    monkeypatch.setattr(cli, "fetch_collection", fail)
    monkeypatch.setattr(cli, "probe_collection", fail)
    assert cli.main(["fetch", "oeno-one"], root) == 1
    assert cli.main(["probe", "oeno-one"], root) == 1
    captured = capsys.readouterr()
    assert MAILTO not in captured.out + captured.err and "richiesta fallita" in captured.err
    assert all(MAILTO not in p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file())
