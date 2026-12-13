import json
import re
from collections import Counter
from pathlib import Path

import pytest

from oenocorpus.collect import build as build_module
from oenocorpus.collect.build import BuildError, build
from oenocorpus.collect.config import CollectionConfig
from oenocorpus.collect.listing import Candidate, Listing
from oenocorpus.collect.store import StateLog, page_path, raw_path, save_listing, sha256_hex, write_atomic
from oenocorpus.validate import validate_repo

FIX = Path(__file__).parent / "fixtures"
ARTICLE = (FIX / "jats" / "article.xml").read_bytes()  # CC BY 4.0, English, "winemaking" keyword
NAMESPACED = (FIX / "jats" / "namespaced.xml").read_bytes()  # French, no license
NO_BODY = (FIX / "jats" / "no_body.xml").read_bytes()
PAGE = (FIX / "html" / "article_page.html").read_bytes()
PAGE_NC = (FIX / "html" / "page_nc.html").read_bytes()

BY = "https://creativecommons.org/licenses/by/4.0/"
BYNC = "https://creativecommons.org/licenses/by-nc/4.0/"
TERMS = ("wine", "winemaking")
TODAY = "2026-03-03"

OENO = CollectionConfig(
    collection="oeno-one", label="OENO One", via="crossref", relevance="not-viticulture-only",
    issn="2494-1271", expected_title="OENO One")
MDPI = CollectionConfig(
    collection="mdpi-fermentation", label="Fermentation", via="crossref", relevance="enology-terms",
    issn="2311-5637", expected_title="Fermentation")
EP = CollectionConfig(
    collection="europepmc-oa-enology", label="Europe PMC", via="europepmc", relevance="query",
    query="wine AND OPEN_ACCESS:y")


def with_title(data: bytes, title: str) -> bytes:
    return data.replace(b"Test article on must nitrogen", title.encode())


WINE = with_title(ARTICLE, "Wine fermentation")  # relevant for an enology-terms collection


def cand(cfg=OENO, source_id="10.1/a", **kw) -> Candidate:
    base = dict(
        collection=cfg.collection, source_id=source_id, doi=source_id, pmcid=None, title="Un titolo",
        abstract="", year=2020, authors=["A"], venue="V", language="en", api_license_raw=None,
        api_license_source="Crossref", links=[], work_type="journal-article", is_preprint=False,
        page_url="https://journal.example.org/article/a")
    if cfg.via == "europepmc":
        base.update(api_license_source="Europe PMC", work_type="research-article", page_url=None)
    base.update(kw)
    return Candidate(**base)


class Env:
    def __init__(self, tmp_path: Path):
        self.root = tmp_path / "repo"
        self.raw = tmp_path / "raw"
        (self.root / "sources").mkdir(parents=True)

    def listing(self, cfg, cands):
        save_listing(self.raw, Listing(cfg.collection, "q", "2026-01-01", list(cands)))

    def event(self, c, status="ok", data=None, page=None, channel="crossref-xml", **extra):
        event = {
            "source_id": c.source_id, "collection": c.collection, "doi": c.doi, "pmcid": c.pmcid,
            "status": status, "channel": None, "url": None, "note": "", "attempts": [],
            "retrieved": TODAY, "sha256": None, "page_url": None, "page_sha256": None, "page_note": None,
        }
        if data is not None:
            write_atomic(raw_path(self.raw, c.source_id), data)
            event.update(channel=channel, url="https://journal.example.org/files/a.xml", sha256=sha256_hex(data))
        if page is not None:
            write_atomic(page_path(self.raw, c.source_id), page)
            event.update(page_url=c.page_url, page_sha256=sha256_hex(page), page_note="letta")
        event.update(extra)
        StateLog(self.raw / "state" / f"{c.collection}.jsonl").append(event)
        return event

    def add(self, cfg, c, status="ok", **kw):
        """List one candidate (added to what is already listed) and record its event."""
        known = self.listed.setdefault(cfg.collection, [])
        known.append(c)
        self.listing(cfg, known)
        if status:
            self.event(c, status, **kw)

    listed: dict

    def build(self, configs, **kw):
        return build(self.root, self.raw, configs, TERMS, **kw)

    def path(self, rel):
        return self.root / rel

    def rows(self, rel):
        path = self.path(rel)
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def registry(self):
        return self.rows("sources/registry.jsonl")

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for p in sorted(self.root.rglob("*")) if p.is_file()}


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    e.listed = {}
    return e


# ---- the plain cases ----

def test_collected_document_valid_repo(env):
    c = cand()
    env.add(OENO, c, data=ARTICLE)
    result = env.build([OENO])
    (row,) = env.registry()
    assert row == {
        "source_id": "10.1/a", "title": "Un titolo", "authors": ["A"], "year": 2020,
        "venue": "V", "language": "en", "doi": "10.1/a", "url": "https://doi.org/10.1/a", "kind": "paper",
        "license": "CC-BY-4.0", "license_evidence": row["license_evidence"], "in_corpus": True,
        "retrieved": TODAY, "sha256": sha256_hex(ARTICLE), "collection": "oeno-one",
        "text_status": "collected"}
    assert row["license_evidence"].startswith("JATS da crossref-xml (")
    (doc,) = env.rows("corpus/oeno-one/part-0001.jsonl")
    assert set(doc) == {"source_id", "title", "license", "sections", "tables", "language"}
    assert doc["license"] == "CC-BY-4.0" and doc["sections"] and doc["tables"]
    assert validate_repo(env.root) == []
    assert result == {"oeno-one": Counter({"collected": 1})}


def test_review_kind(env):
    env.add(OENO, cand(), data=ARTICLE.replace(b'article-type="research-article"', b'article-type="review-article"'))
    env.build([OENO])
    assert env.registry()[0]["kind"] == "review"
    env.add(EP, cand(EP, "10.1/b", work_type="research-article; Review"), data=ARTICLE, channel="europepmc")
    env.add(EP, cand(EP, "10.1/c"), data=ARTICLE, channel="europepmc")
    env.build([OENO, EP])
    assert {r["source_id"]: r["kind"] for r in env.registry()} == {
        "10.1/a": "review", "10.1/b": "review", "10.1/c": "paper"}


def test_skipped_license_row(env):
    env.add(OENO, cand(api_license_raw=BYNC, title="Wine"), status="skipped-license", note="x")
    env.build([OENO])
    (row,) = env.registry()
    assert (row["text_status"], row["license"], row["in_corpus"]) == ("license", "CC-BY-NC-4.0", False)
    assert row["license_evidence"] == f"Crossref: {BYNC}"
    assert row["text_note"] == "licenza dichiarata dall'API: CC-BY-NC-4.0; testo non scaricato"
    assert "sha256" not in row and not env.path("corpus").exists()
    assert validate_repo(env.root) == []


def test_same_doi_two_sources_one_record(env):
    env.add(MDPI, cand(MDPI, "10.1/x", title="Wine fermentation"), data=WINE)
    env.add(EP, cand(EP, "pmc5", doi="10.1/x", pmcid="PMC5"), data=ARTICLE, channel="europepmc")
    env.build([MDPI, EP])
    (row,) = env.registry()
    assert (row["source_id"], row["collection"]) == ("10.1/x", "mdpi-fermentation")
    (excluded,) = env.rows("sources/excluded.jsonl")
    assert (excluded["source_id"], excluded["collection"], excluded["code"]) == ("pmc5", EP.collection, "duplicate")
    assert excluded["duplicate_of"] == "10.1/x" and excluded["reason"]
    assert validate_repo(env.root) == []


@pytest.mark.parametrize("ep_first", [False, True])
def test_owner_independent_of_run_order(tmp_path, ep_first):
    e = Env(tmp_path)
    e.listed = {}
    steps = [lambda: e.add(MDPI, cand(MDPI, "10.1/x", title="Wine fermentation"), data=WINE),
             lambda: e.add(EP, cand(EP, "pmc5", doi="10.1/x", pmcid="PMC5"), data=ARTICLE, channel="europepmc")]
    for step in (reversed(steps) if ep_first else steps):
        step()
    e.build([MDPI, EP])
    (row,) = e.registry()
    assert row["collection"] == "mdpi-fermentation"
    assert [x["duplicate_of"] for x in e.rows("sources/excluded.jsonl")] == ["10.1/x"]


def test_pmcid_duplicate_without_doi(env):
    env.add(OENO, cand(source_id="10.1/o"), data=ARTICLE, channel="europepmc", pmcid="PMC77")
    env.add(EP, cand(EP, "pmc77", doi=None, pmcid="PMC77"), status="no-channel", note="niente")
    env.build([OENO, EP])
    (row,) = env.registry()
    assert row["source_id"] == "10.1/o" and row["pmcid"] == "PMC77"
    (excluded,) = env.rows("sources/excluded.jsonl")
    assert (excluded["code"], excluded["duplicate_of"]) == ("duplicate", "10.1/o")
    assert validate_repo(env.root) == []


# ---- licences ----

def test_api_nc_document_by_goes_out_with_mismatch(env):
    env.add(OENO, cand(api_license_raw=BYNC), data=ARTICLE)
    env.build([OENO])
    (row,) = env.registry()
    assert (row["license"], row["text_status"], row["in_corpus"]) == ("CC-BY-NC-4.0", "license", False)
    assert row["text_note"] == "licenza del documento: CC-BY-NC-4.0"
    (mismatch,) = env.rows("sources/license-mismatches.jsonl")
    assert (mismatch["collection"], mismatch["source_id"]) == ("oeno-one", "10.1/a")
    assert mismatch["api_license"] == "CC-BY-NC-4.0" and mismatch["document_license"] == "CC-BY-4.0"
    assert not env.path("corpus").exists()
    assert validate_repo(env.root) == []


def test_api_silent_document_by_enters(env):
    env.add(OENO, cand(api_license_raw=None), data=ARTICLE)
    env.build([OENO])
    assert env.registry()[0]["in_corpus"] is True
    assert env.rows("sources/license-mismatches.jsonl") == []


def test_page_licence_enters(env):
    env.add(OENO, cand(api_license_raw=BY, language="fr"), data=NAMESPACED, page=PAGE)
    env.build([OENO])
    (row,) = env.registry()
    assert (row["in_corpus"], row["license"]) == (True, "CC-BY-4.0")
    assert row["license_evidence"].startswith("pagina dell'articolo (DC.Rights)")
    assert "https://journal.example.org/article/a" in row["license_evidence"]
    assert env.rows("sources/license-mismatches.jsonl") == []
    assert env.rows("corpus/oeno-one/part-0001.jsonl")[0]["language"] == "fr"
    assert validate_repo(env.root) == []


def test_page_licence_crossref_silent_enters(env):
    env.add(OENO, cand(api_license_raw=None, language="fr"), data=NAMESPACED, page=PAGE)
    env.build([OENO])
    assert env.registry()[0]["in_corpus"] is True
    assert env.rows("sources/license-mismatches.jsonl") == []


def test_page_unread_crossref_by_goes_out(env):
    env.add(OENO, cand(api_license_raw=BY, language="fr"), data=NAMESPACED, page_note="accesso negato (403)")
    env.build([OENO])
    (row,) = env.registry()
    assert (row["license"], row["text_status"], row["in_corpus"]) == ("unknown", "license", False)
    assert row["text_note"] == "licenza del documento: unknown"
    assert len(env.rows("sources/license-mismatches.jsonl")) == 1


def test_page_nc_goes_out(env):
    env.add(OENO, cand(api_license_raw=BY, language="fr"), data=NAMESPACED, page=PAGE_NC)
    env.build([OENO])
    (row,) = env.registry()
    assert (row["license"], row["text_status"], row["in_corpus"]) == ("CC-BY-NC-4.0", "license", False)
    assert len(env.rows("sources/license-mismatches.jsonl")) == 1


def test_europepmc_jats_without_license_is_unknown(env):
    c = cand(EP, "pmc9", doi=None, pmcid="PMC9", api_license_raw=BY)
    env.add(EP, c, data=NAMESPACED, channel="europepmc")
    write_atomic(page_path(env.raw, c.source_id), PAGE)  # left there by mistake: no event mentions it
    env.build([EP])
    (row,) = env.registry()
    assert (row["license"], row["text_status"], row["in_corpus"]) == ("unknown", "license", False)
    assert "pagina" not in row["license_evidence"]


def test_missing_page_file_raises(env):
    c = cand(api_license_raw=BY)
    env.add(OENO, c, data=NAMESPACED, page=PAGE)
    page_path(env.raw, c.source_id).unlink()
    with pytest.raises(BuildError, match="pagina dell'articolo"):
        env.build([OENO])
    assert env.snapshot() == {}


def test_changed_page_file_raises(env):
    c = cand(api_license_raw=BY)
    env.add(OENO, c, data=NAMESPACED, page=PAGE)
    write_atomic(page_path(env.raw, c.source_id), PAGE_NC)
    with pytest.raises(BuildError, match="pagina dell'articolo mancante o cambiata: rieseguire fetch"):
        env.build([OENO])


# ---- relevance and states ----

def test_pre_excluded_without_event_goes_to_excluded(env):
    env.add(MDPI, cand(MDPI, abstract="Lactic acid bacteria in kimchi", title="Kimchi"), status=None)
    result = env.build([MDPI])
    assert env.registry() == []
    (excluded,) = env.rows("sources/excluded.jsonl")
    assert (excluded["source_id"], excluded["code"]) == ("10.1/a", "relevance")
    assert excluded["reason"] and excluded["matched"] == []
    assert result["mdpi-fermentation"]["excluded-relevance"] == 1
    assert result["mdpi-fermentation"]["not-attempted"] == 0


def test_excluded_keeps_matched_terms(env):
    env.add(MDPI, cand(MDPI, title="Wine yeasts", abstract="a", is_preprint=True), status=None)
    env.build([MDPI])
    assert env.rows("sources/excluded.jsonl")[0]["code"] == "preprint"


def test_oeno_one_no_channel_not_judged_on_relevance(env):
    env.add(OENO, cand(abstract="Soil and canopy only"), status="no-channel", note="solo PDF dichiarato")
    result = env.build([OENO])
    (row,) = env.registry()
    assert (row["text_status"], row["text_note"], row["license"], row["in_corpus"]) == (
        "no-channel", "solo PDF dichiarato", "unknown", False)
    assert "license_evidence" not in row
    assert env.rows("sources/excluded.jsonl") == []
    assert result["oeno-one"]["no-channel"] == 1


def test_no_channel_with_api_license(env):
    env.add(OENO, cand(api_license_raw=BY), status="no-channel", note="niente")
    env.build([OENO])
    (row,) = env.registry()
    assert (row["license"], row["license_evidence"]) == ("CC-BY-4.0", f"Crossref: {BY}")


def test_failed_row(env):
    env.add(OENO, cand(api_license_raw=BY), status="failed", note="rete: troppi tentativi")
    env.build([OENO])
    (row,) = env.registry()
    assert (row["text_status"], row["text_note"], row["in_corpus"]) == ("failed", "rete: troppi tentativi", False)
    assert validate_repo(env.root) == []


def test_med_only_record_has_url(env):
    env.add(EP, cand(EP, "med-123", doi=None, pmcid=None), status="no-channel", note="niente")
    env.build([EP])
    (row,) = env.registry()
    assert row["url"] == "https://europepmc.org/article/MED/123"
    assert "doi" not in row and "pmcid" not in row
    assert validate_repo(env.root) == []


def test_pmcid_only_record_has_url(env):
    env.add(EP, cand(EP, "pmc8", doi=None, pmcid="PMC8"), status="no-channel", note="niente")
    env.build([EP])
    row = env.registry()[0]
    assert (row["url"], row["pmcid"]) == ("https://europepmc.org/article/PMC/PMC8", "PMC8")


def test_no_body(env):
    env.add(EP, cand(EP, "pmc3", doi=None, pmcid="PMC3"), data=NO_BODY, channel="europepmc")
    env.build([EP])
    (row,) = env.registry()
    assert (row["text_status"], row["text_note"], row["in_corpus"]) == (
        "no-body", "il JATS non contiene il corpo dell'articolo", False)
    assert not env.path("corpus").exists()
    assert validate_repo(env.root) == []


def test_irrelevant_after_fulltext(env):
    env.add(MDPI, cand(MDPI, abstract="", title="Un titolo"), data=ARTICLE)
    env.build([MDPI])
    assert env.registry() == []
    (excluded,) = env.rows("sources/excluded.jsonl")
    assert excluded["code"] == "relevance"
    assert not env.path("corpus").exists()


def test_excluded_does_not_own_its_doi(env):
    env.add(MDPI, cand(MDPI, "10.1/x", abstract="", title="Un titolo"), data=ARTICLE)  # irrelevant
    env.add(EP, cand(EP, "pmc5", doi="10.1/x", pmcid="PMC5"), data=ARTICLE, channel="europepmc")
    env.build([MDPI, EP])
    assert [r["source_id"] for r in env.registry()] == ["pmc5"]
    assert [x["code"] for x in env.rows("sources/excluded.jsonl")] == ["relevance"]


def test_not_attempted_is_nowhere(env):
    env.add(OENO, cand(source_id="10.1/a"), data=ARTICLE)
    env.add(OENO, cand(source_id="10.1/b"), status=None)
    result = env.build([OENO])
    assert [r["source_id"] for r in env.registry()] == ["10.1/a"]
    assert env.rows("sources/excluded.jsonl") == []
    assert json.loads(env.path("sources/listings.json").read_text()) == {
        "oeno-one": {"query": "q", "retrieved": "2026-01-01", "listed": 2}}
    assert result["oeno-one"]["not-attempted"] == 1


def test_oversized_record_becomes_failed(env):
    env.add(OENO, cand(), data=ARTICLE)
    env.build([OENO], max_bytes=200)
    (row,) = env.registry()
    assert (row["text_status"], row["text_note"], row["in_corpus"]) == (
        "failed", "record del corpus oltre 50 MB", False)
    assert list(env.path("corpus").rglob("*.jsonl")) == []
    assert validate_repo(env.root) == []


def test_dropped_document(env):
    env.add(OENO, cand(), data=ARTICLE)
    env.path("sources/dropped.json").write_text(
        json.dumps({"10.1/a": "testo contiene una credenziale: escluso"}), encoding="utf-8")
    env.build([OENO])
    (row,) = env.registry()
    assert (row["text_status"], row["text_note"], row["in_corpus"]) == (
        "failed", "testo contiene una credenziale: escluso", False)
    assert not env.path("corpus").exists()
    assert validate_repo(env.root) == []


# ---- the registry as a whole ----

MANUAL = {"source_id": "man-1", "title": "Regolamento", "doi": "10.9/Reg", "kind": "regulation",
          "license": "all-rights-reserved", "in_corpus": False}


def write_registry(env, *rows):
    env.path("sources/registry.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def test_manual_entries_preserved(env):
    manual2 = {"source_id": "man-2", "title": "Norma", "url": "https://example.org/n", "kind": "standard",
               "license": "unknown", "in_corpus": False}
    write_registry(env, MANUAL, manual2)
    before = env.path("sources/registry.jsonl").read_text(encoding="utf-8")
    env.add(OENO, cand(), data=ARTICLE)
    env.build([OENO])
    env.build([OENO])  # again: the collected row from the first run is rebuilt, not kept twice
    lines = env.path("sources/registry.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
    assert "".join(lines[:2]) == before
    assert [r["source_id"] for r in env.registry()] == ["man-1", "man-2", "10.1/a"]
    assert validate_repo(env.root) == []


def test_manual_entry_same_doi_raises(env):
    write_registry(env, {**MANUAL, "doi": "10.1/A"})
    env.add(OENO, cand(), data=ARTICLE)
    before = env.snapshot()
    with pytest.raises(BuildError) as info:
        env.build([OENO])
    assert "man-1" in str(info.value) and "10.1/a" in str(info.value)
    assert env.snapshot() == before


def test_manual_entry_same_pmcid_raises(env):
    write_registry(env, {**MANUAL, "pmcid": "PMC77"})
    env.add(OENO, cand(), data=ARTICLE, pmcid="PMC77", channel="europepmc")
    with pytest.raises(BuildError, match="man-1"):
        env.build([OENO])


def test_missing_listing_with_existing_data_raises(env):
    env.path("corpus/oeno-one").mkdir(parents=True)
    env.path("corpus/oeno-one/part-0001.jsonl").write_text("{}\n")
    before = env.snapshot()
    with pytest.raises(BuildError, match="manca l'elenco grezzo di oeno-one"):
        env.build([OENO])
    assert env.snapshot() == before


def test_missing_listing_with_registry_rows_raises(env):
    write_registry(env, {"source_id": "10.1/a", "title": "T", "doi": "10.1/a", "kind": "paper",
                         "license": "unknown", "in_corpus": False, "collection": "oeno-one",
                         "text_status": "no-channel", "text_note": "n"})
    before = env.snapshot()
    with pytest.raises(BuildError, match="manca l'elenco grezzo"):
        env.build([OENO])
    assert env.snapshot() == before


def test_missing_listing_without_data_is_skipped(env):
    env.add(OENO, cand(), data=ARTICLE)
    result = env.build([OENO, MDPI])
    assert list(result) == ["oeno-one"]
    assert list(json.loads(env.path("sources/listings.json").read_text())) == ["oeno-one"]


def test_registry_rows_of_unknown_collection_raise(env):
    write_registry(env, {"source_id": "10.1/a", "title": "T", "doi": "10.1/a", "kind": "paper",
                         "license": "unknown", "in_corpus": False, "collection": "gone",
                         "text_status": "no-channel", "text_note": "n"})
    with pytest.raises(BuildError, match="gone"):
        env.build([OENO])


def test_missing_raw_file_raises(env):
    c = cand()
    env.add(OENO, c, data=ARTICLE)
    raw_path(env.raw, c.source_id).unlink()
    with pytest.raises(BuildError, match="file grezzo mancante o cambiato: rieseguire fetch"):
        env.build([OENO])
    assert env.snapshot() == {}


def test_changed_raw_file_raises(env):
    c = cand()
    env.add(OENO, c, data=ARTICLE)
    write_atomic(raw_path(env.raw, c.source_id), ARTICLE + b"<!-- changed -->")
    with pytest.raises(BuildError, match="file grezzo mancante o cambiato"):
        env.build([OENO])


def test_build_is_deterministic(env):
    env.add(MDPI, cand(MDPI, "10.1/x", title="Wine fermentation"), data=WINE)
    env.add(MDPI, cand(MDPI, "10.1/k", title="Kimchi", abstract="kimchi only"), status=None)
    env.add(OENO, cand(source_id="10.1/b", api_license_raw=BYNC), data=ARTICLE)
    env.add(OENO, cand(source_id="10.1/a"), data=NAMESPACED, page=PAGE_NC)
    env.add(EP, cand(EP, "pmc5", doi="10.1/x", pmcid="PMC5"), data=ARTICLE, channel="europepmc")
    env.build([OENO, MDPI, EP])
    first = env.snapshot()
    assert first["sources/license-mismatches.jsonl"] and first["sources/excluded.jsonl"]
    env.build([OENO, MDPI, EP])
    assert env.snapshot() == first


# ---- held sources ----

def two_sources(env):
    env.add(MDPI, cand(MDPI, "10.1/x", title="Wine fermentation"), data=WINE)
    env.add(EP, cand(EP, "pmc5", doi="10.1/x", pmcid="PMC5"), data=ARTICLE, channel="europepmc")


def test_held_collection_left_out(env):
    two_sources(env)
    env.build([MDPI, EP])
    assert env.path("corpus/mdpi-fermentation/part-0001.jsonl").exists()
    env.path("sources/held.json").write_text(json.dumps({"mdpi-fermentation": "licenza da chiarire"}))
    result = env.build([MDPI, EP])
    (row,) = env.registry()
    assert (row["source_id"], row["collection"]) == ("pmc5", EP.collection)
    assert env.rows("sources/excluded.jsonl") == []
    assert list(env.path("corpus/mdpi-fermentation").glob("part-*.jsonl")) == []
    assert env.path("corpus/europepmc-oa-enology/part-0001.jsonl").exists()
    listings = json.loads(env.path("sources/listings.json").read_text())
    assert listings["mdpi-fermentation"] == {"held": "licenza da chiarire"}
    assert listings["europepmc-oa-enology"]["listed"] == 1
    assert "mdpi-fermentation" in result
    assert validate_repo(env.root) == []


def test_held_removed_restores(env):
    two_sources(env)
    env.build([MDPI, EP])
    before = env.snapshot()
    env.path("sources/held.json").write_text(json.dumps({"mdpi-fermentation": "licenza da chiarire"}))
    env.build([MDPI, EP])
    assert env.snapshot() != before
    env.path("sources/held.json").unlink()
    env.build([MDPI, EP])
    assert env.snapshot() == before


def test_held_collection_needs_no_listing(env):
    env.path("corpus/mdpi-fermentation").mkdir(parents=True)
    env.path("corpus/mdpi-fermentation/part-0001.jsonl").write_text("{}\n")
    env.path("sources/held.json").write_text(json.dumps({"mdpi-fermentation": "in attesa"}))
    env.build([MDPI])
    assert list(env.path("corpus/mdpi-fermentation").glob("part-*.jsonl")) == []


# ---- bibliographic metadata comes from the listing, the JATS is for the text ----

def jats_variant(data: bytes, title: str | None = None, abstract: str | None = None, keywords: bool = True) -> bytes:
    if title is not None:
        data = data.replace(b"Test article on must nitrogen", title.encode())
    if abstract is not None:
        body = f"<abstract><p>{abstract}</p></abstract>".encode() if abstract else b""
        data = re.sub(rb"<abstract>.*?</abstract>", body, data, flags=re.S)
    if not keywords:
        data = re.sub(rb"<kwd-group>.*?</kwd-group>", b"", data, flags=re.S)
    return data


def test_title_from_listing_not_from_jats(env):
    env.add(OENO, cand(title="Veri titolo dell'articolo"), data=jats_variant(ARTICLE, title="Abstract"))
    env.build([OENO])
    (row,) = env.registry()
    (doc,) = env.rows("corpus/oeno-one/part-0001.jsonl")
    assert row["title"] == doc["title"] == "Veri titolo dell'articolo"


def test_empty_listing_title_falls_back_to_jats(env):
    env.add(OENO, cand(title=""), data=ARTICLE)
    env.build([OENO])
    (row,) = env.registry()
    (doc,) = env.rows("corpus/oeno-one/part-0001.jsonl")
    assert row["title"] == doc["title"] == "Test article on must nitrogen"


def test_relevance_uses_listing_title_when_jats_title_is_junk(env):
    data = jats_variant(ARTICLE, title="Abstract", abstract="", keywords=False)
    env.add(OENO, cand(title="Sensory profile of wine aged in barrels", abstract=""), data=data)
    env.build([OENO])
    assert [r["source_id"] for r in env.registry()] == ["10.1/a"]
    assert env.rows("sources/excluded.jsonl") == []


def test_relevance_uses_jats_abstract_too(env):
    data = jats_variant(ARTICLE, abstract="A study of winemaking practice.", keywords=False)
    env.add(OENO, cand(title="Un titolo", abstract="Soil and canopy only"), data=data)
    env.build([OENO])
    assert [r["source_id"] for r in env.registry()] == ["10.1/a"]


def test_relevance_uses_listing_abstract_when_jats_abstract_has_no_terms(env):
    env.add(MDPI, cand(MDPI, title="Un titolo", abstract="Wine yeast strains compared"), data=ARTICLE)
    env.build([MDPI])
    assert [r["source_id"] for r in env.registry()] == ["10.1/a"]


def test_relevance_abstract_not_repeated_when_equal(env, monkeypatch):
    seen = {}
    real = build_module.judge

    def spy(cfg, **kw):
        seen.update(kw)
        return real(cfg, **kw)

    monkeypatch.setattr(build_module, "judge", spy)
    env.add(OENO, cand(abstract="Same abstract text."), data=jats_variant(ARTICLE, abstract="Same abstract text."))
    env.build([OENO])
    assert seen["abstract"] == "Same abstract text."


def test_listing_title_with_markup_loses_tags_in_registry(env):
    env.add(OENO, cand(title="Yeast <i>Saccharomyces</i> in H<sub>2</sub>S wine"), data=ARTICLE)
    env.build([OENO])
    (row,) = env.registry()
    assert "<" not in row["title"] and "Saccharomyces" in row["title"]
