from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import respx

from oenocorpus.collect import fetch
from oenocorpus.collect.config import CollectionConfig
from oenocorpus.collect.doclicense import PAGE_SOURCE
from oenocorpus.collect.fetch import (
    AGENT,
    EPMC,
    fetch_collection,
    fetch_page,
    fetch_text,
    license_for_event,
    needs_page,
    pre_exclusion,
    probe_collection,
    process_candidate,
    select_probe,
)
from oenocorpus.collect.jats import parse_jats
from oenocorpus.collect.listing import Candidate, Listing
from oenocorpus.collect.store import StateLog, page_path, raw_path, save_listing, sha256_hex, write_atomic
from oenocorpus.census.http import CensusError, RobotsCache

NOSLEEP = {"sleep": lambda s: None}
FIX = Path(__file__).parent / "fixtures"
ARTICLE = (FIX / "jats" / "article.xml").read_bytes()  # has a license
NAMESPACED = (FIX / "jats" / "namespaced.xml").read_bytes()  # no license in article-meta
MALFORMED = (FIX / "xml" / "malformed.xml").read_bytes()
PAGE = (FIX / "html" / "article_page.html").read_bytes()
PAGE_NC = (FIX / "html" / "page_nc.html").read_bytes()
PAGE_NO_RIGHTS = (FIX / "html" / "page_no_rights.html").read_bytes()
NO_LICENSE_ELEMENT = (
    b'<article><front><article-meta><title-group><article-title>T</article-title></title-group>'
    b'<permissions><license><license-p/></license></permissions></article-meta></front>'
    b'<body><sec><title>S</title><p>Testo.</p></sec></body></article>')

BY = "https://creativecommons.org/licenses/by/4.0/"
BYNC = "https://creativecommons.org/licenses/by-nc/4.0/"
XML_URL = "https://journal.example.org/files/a.xml"
PAGE_URL = "https://journal.example.org/article/a"
ROBOTS = "https://journal.example.org/robots.txt"

OENO = CollectionConfig(
    collection="oeno-one", label="OENO One", via="crossref", relevance="not-viticulture-only",
    issn="2494-1271", expected_title="OENO One")
FERM = CollectionConfig(
    collection="fermentation", label="Fermentation", via="crossref", relevance="enology-terms",
    issn="2311-5637", expected_title="Fermentation")
EP = CollectionConfig(
    collection="europepmc-oa-enology", label="Europe PMC", via="europepmc", relevance="query",
    query="wine AND OPEN_ACCESS:y")
TERMS = ("wine", "winemaking")

xml_link = {"url": XML_URL, "content_type": "application/xml", "intended_application": "text-mining"}


def cand(source_id="10.1/a", **kw) -> Candidate:
    base = dict(
        collection="oeno-one", source_id=source_id, doi=source_id, pmcid=None, title="Un titolo",
        abstract="", year=2020, authors=["A"], venue="V", language="en", api_license_raw=None,
        api_license_source="Crossref", links=[xml_link], work_type="journal-article",
        is_preprint=False, page_url=PAGE_URL)
    base.update(kw)
    return Candidate(**base)


def epmc_cand(source_id="10.1/e", **kw) -> Candidate:
    kw = {"collection": "europepmc-oa-enology", "pmcid": "PMC123", "links": [],
          "api_license_source": "Europe PMC", "page_url": None, **kw}
    return cand(source_id, **kw)


def xml(data: bytes, status=200):
    return httpx.Response(status, content=data)


def mock_robots(text=None, url=ROBOTS):
    if text is None:
        return R.get(url).mock(return_value=httpx.Response(404))
    return R.get(url).mock(return_value=httpx.Response(200, text=text))


def mock_search(results=()):
    return R.get(f"{EPMC}/search").mock(
        return_value=httpx.Response(200, json={"resultList": {"result": list(results)}}))


def make_robots(client, text=None, **kw):
    mock_robots(text, **kw)
    return RobotsCache(client, AGENT, **NOSLEEP)


R = respx.MockRouter(assert_all_called=False)


def setup_listing(tmp_path, cfg, cands):
    save_listing(tmp_path, Listing(cfg.collection, "q", "2026-01-01", list(cands)))


def events(tmp_path, cfg):
    return fetch.StateLog(fetch.state_path(tmp_path, cfg.collection)).latest()


# ---- fetch_text ----

@R
def test_europepmc_candidate_uses_pmcid(client):
    route = R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(ARTICLE))
    r = fetch_text(client, epmc_cand(), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel, r.pmcid, r.data) == ("ok", "europepmc", "PMC123", ARTICLE)
    assert route.call_count == 1


@R
def test_journal_doc_found_in_europepmc_by_doi(client):
    search = mock_search([{"pmcid": "PMC9", "inEPMC": "N"}, {"pmcid": "PMC77", "inEPMC": "Y"}])
    R.get(f"{EPMC}/PMC77/fullTextXML").mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel, r.pmcid) == ("ok", "europepmc", "PMC77")
    params = dict(search.calls[0].request.url.params)
    assert params["query"] == 'DOI:"10.1/a"'
    assert params["resultType"] == "lite" and params["format"] == "json"


@R
def test_checked_without_pmcid_skips_epmc_search(client):
    search = mock_search()
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(epmc_checked=True), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel, r.url, r.pmcid) == ("ok", "crossref-xml", XML_URL, None)
    assert search.call_count == 0
    first = r.attempts[0]
    assert (first.channel, first.outcome) == ("europepmc", "non in Europe PMC (elenco per ISSN)")
    assert first.url == f"{EPMC}/search"


@R
def test_checked_with_pmcid_goes_straight_to_fulltext(client):
    search = mock_search()
    route = R.get(f"{EPMC}/PMC8/fullTextXML").mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(epmc_checked=True, pmcid="PMC8"), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel, r.pmcid) == ("ok", "europepmc", "PMC8")
    assert route.call_count == 1 and search.call_count == 0


@R
def test_unchecked_without_pmcid_searches_by_doi(client):
    search = mock_search()
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(epmc_checked=False), make_robots(client), **NOSLEEP)
    assert r.channel == "crossref-xml" and search.call_count == 1


@R
def test_not_in_epmc_then_crossref_xml(client):
    mock_search()
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel, r.url, r.pmcid) == ("ok", "crossref-xml", XML_URL, None)
    assert [a.channel for a in r.attempts][-1] == "crossref-xml"


@R
def test_epmc_404_falls_to_crossref(client):
    mock_search([{"pmcid": "PMC5", "inEPMC": "Y"}])
    R.get(f"{EPMC}/PMC5/fullTextXML").mock(return_value=httpx.Response(404))
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert (r.status, r.channel) == ("ok", "crossref-xml")
    assert any(a.outcome == "404" for a in r.attempts)


@R
def test_crossref_xml_403_is_no_channel_not_retried(client):
    mock_search()
    route = R.get(XML_URL).mock(return_value=httpx.Response(403))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert "403" in r.note
    assert route.call_count == 1


@R
def test_robots_forbids_link(client):
    mock_search()
    route = R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(), make_robots(client, "User-agent: *\nDisallow: /files/"), **NOSLEEP)
    assert r.status == "no-channel"
    assert "robots.txt" in r.note
    assert route.call_count == 0
    assert any(a.outcome == "robots: vietato" for a in r.attempts)


@R
def test_html_only_is_no_channel(client):
    mock_search()
    c = cand(links=[{"url": "https://journal.example.org/a.html", "content_type": "text/html",
                     "intended_application": "text-mining"}])
    r = fetch_text(client, c, make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert "solo HTML dichiarato in Crossref: conversione non prevista in Fase 1" in r.note


@R
def test_pdf_only_is_no_channel(client):
    mock_search()
    c = cand(links=[{"url": "https://journal.example.org/a.pdf", "content_type": "application/pdf",
                     "intended_application": "similarity-checking"}])
    r = fetch_text(client, c, make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert "solo PDF dichiarato in Crossref: i PDF non si raccolgono" in r.note


@R
def test_unspecified_link_and_several_reasons_joined(client):
    mock_search()
    c = cand(links=[
        {"url": "https://journal.example.org/a.pdf", "content_type": "application/pdf"},
        {"url": "https://journal.example.org/a", "content_type": "unspecified"},
    ])
    r = fetch_text(client, c, make_robots(client), **NOSLEEP)
    assert r.note == ("solo PDF dichiarato in Crossref: i PDF non si raccolgono; "
                      "link Crossref di tipo non dichiarato: non seguito")


@R
def test_nothing_anywhere_note(client):
    mock_search()
    r = fetch_text(client, cand(links=[]), make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert r.note == ("nessun canale ufficiale con testo completo "
                      "(non in Europe PMC, nessun link in Crossref)")


@R
def test_xml_not_jats(client):
    mock_search()
    R.get(XML_URL).mock(return_value=xml(b"<feed><entry>x</entry></feed>"))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert "XML dichiarato in Crossref ma non JATS" in r.note
    assert any(a.outcome == "non JATS" for a in r.attempts)


@pytest.mark.parametrize("body", [
    b"<!DOCTYPE html><html><body>x</body></html>",
    b"\xef\xbb\xbf  \n<HTML lang='en'><body><br>x</body></HTML>",
    b"<!doctype HTML PUBLIC 'x'><title>t</title><p>non chiuso",
])
@R
def test_xml_link_answering_html_is_not_jats(client, body):
    mock_search()
    R.get(XML_URL).mock(return_value=xml(body))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert r.status == "no-channel"
    assert r.note == fetch.NOTE_NOT_JATS
    assert [a.outcome for a in r.attempts if a.channel == "crossref-xml"] == ["non JATS (HTML)"]


@R
def test_html_link_then_next_xml_link_is_tried(client):
    mock_search()
    other = "https://journal.example.org/files/b.xml"
    R.get(XML_URL).mock(return_value=xml(b"<html><body>x</body></html>"))
    R.get(other).mock(return_value=xml(ARTICLE))
    links = [xml_link, {**xml_link, "url": other}]
    r = fetch_text(client, cand(links=links), make_robots(client), **NOSLEEP)
    assert (r.status, r.url) == ("ok", other)


@R
def test_unreadable_crossref_xml_is_failed(client):
    mock_search()
    R.get(XML_URL).mock(return_value=xml(MALFORMED))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert r.status == "failed"
    assert r.note.startswith("XML illeggibile: ")


@R
def test_network_exhausted_is_failed(client):
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=httpx.Response(503))
    r = fetch_text(client, epmc_cand(), make_robots(client), **NOSLEEP)
    assert r.status == "failed"
    assert "503" in r.note


@R
def test_failure_on_epmc_does_not_try_other_channels(client):
    mock_search([{"pmcid": "PMC5", "inEPMC": "Y"}])
    R.get(f"{EPMC}/PMC5/fullTextXML").mock(return_value=httpx.Response(503))
    route = R.get(XML_URL).mock(return_value=xml(ARTICLE))
    r = fetch_text(client, cand(), make_robots(client), **NOSLEEP)
    assert r.status == "failed" and route.call_count == 0


# ---- process_candidate ----

@R
def test_malformed_xml_is_failed_and_not_saved(client, tmp_path):
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(MALFORMED))
    state = StateLog(tmp_path / "s.jsonl")
    ev = process_candidate(client, EP, epmc_cand(), tmp_path, state, make_robots(client),
                           today="2026-02-02", **NOSLEEP)
    assert ev["status"] == "failed"
    assert "XML illeggibile" in ev["note"]
    assert not (tmp_path / "docs").exists() or not list((tmp_path / "docs").iterdir())
    assert state.latest()["10.1/e"]["status"] == "failed"


@R
def test_oversized_xml_is_failed(client, tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_XML_BYTES", 50)
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(ARTICLE))
    ev = process_candidate(client, EP, epmc_cand(), tmp_path, StateLog(tmp_path / "s.jsonl"),
                           make_robots(client), today="2026-02-02", **NOSLEEP)
    assert ev["status"] == "failed"
    assert "oltre" in ev["note"]


@R
def test_ok_event_fields(client, tmp_path):
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(ARTICLE))
    state = StateLog(tmp_path / "s.jsonl")
    ev = process_candidate(client, EP, epmc_cand(), tmp_path, state, make_robots(client),
                           today="2026-02-02", **NOSLEEP)
    assert ev["status"] == "ok" and ev["channel"] == "europepmc"
    assert ev["retrieved"] == "2026-02-02"
    assert ev["sha256"] == sha256_hex(ARTICLE)
    assert raw_path(tmp_path, "10.1/e").read_bytes() == ARTICLE
    assert state.latest()["10.1/e"] == ev


@R
def test_nc_api_license_skips_download(client, tmp_path):
    c = epmc_cand(api_license_raw="cc by-nc")
    state = StateLog(tmp_path / "s.jsonl")
    ev = process_candidate(client, EP, c, tmp_path, state, make_robots(client),
                           today="2026-02-02", **NOSLEEP)
    assert ev["status"] == "skipped-license"
    assert len(R.calls) == 0
    assert state.latest()["10.1/e"]["status"] == "skipped-license"


# ---- fetch_collection ----

def three(tmp_path):
    cs = [epmc_cand(f"10.1/e{i}", pmcid=f"PMC{i}") for i in (1, 2, 3)]
    setup_listing(tmp_path, EP, cs)
    for i in (1, 2, 3):
        R.get(f"{EPMC}/PMC{i}/fullTextXML").mock(return_value=xml(ARTICLE))
    return cs


@R
def test_resume_does_not_redownload(client, tmp_path):
    three(tmp_path)
    first = fetch_collection(client, EP, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert first["ok"] == 3
    R.reset()
    second = fetch_collection(client, EP, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert second["skipped-done"] == 3 and second["ok"] == 0
    assert len(R.calls) == 0


@R
def test_resume_after_interruption(client, tmp_path):
    setup_listing(tmp_path, EP, [epmc_cand(f"10.1/e{i}", pmcid=f"PMC{i}") for i in (1, 2, 3)])
    r1 = R.get(f"{EPMC}/PMC1/fullTextXML").mock(return_value=xml(ARTICLE))

    def interrupt(request):
        raise KeyboardInterrupt

    r2 = R.get(f"{EPMC}/PMC2/fullTextXML").mock(side_effect=interrupt)
    r3 = R.get(f"{EPMC}/PMC3/fullTextXML").mock(return_value=xml(ARTICLE))
    with pytest.raises(KeyboardInterrupt):
        fetch_collection(client, EP, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert r3.call_count == 0
    r2.mock(return_value=xml(ARTICLE))
    r2.side_effect = None
    R.reset()
    result = fetch_collection(client, EP, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["skipped-done"] == 1 and result["ok"] == 2
    assert r1.call_count == 0
    assert r2.call_count == 1 and r3.call_count == 1


@R
def test_failed_retried_only_with_flag(client, tmp_path):
    setup_listing(tmp_path, EP, [epmc_cand()])
    route = R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=httpx.Response(503))
    assert fetch_collection(client, EP, tmp_path, TERMS, **NOSLEEP)["failed"] == 1
    calls = route.call_count
    again = fetch_collection(client, EP, tmp_path, TERMS, **NOSLEEP)
    assert again["skipped-failed"] == 1 and route.call_count == calls
    route.mock(return_value=xml(ARTICLE))
    third = fetch_collection(client, EP, tmp_path, TERMS, retry_failed=True, **NOSLEEP)
    assert third["ok"] == 1


@R
def test_pre_exclusion_skips_irrelevant_with_abstract(client, tmp_path):
    c = cand("10.1/k", collection="fermentation", abstract="Kimchi lactic acid bacteria.")
    setup_listing(tmp_path, FERM, [c])
    result = fetch_collection(client, FERM, tmp_path, TERMS, **NOSLEEP)
    assert result["skipped-excluded"] == 1
    assert len(R.calls) == 0
    assert events(tmp_path, FERM) == {}


@R
def test_no_abstract_is_fetched_anyway(client, tmp_path):
    c = cand("10.1/k", collection="fermentation", abstract="")
    setup_listing(tmp_path, FERM, [c])
    mock_search()
    mock_robots()
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    result = fetch_collection(client, FERM, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["ok"] == 1


@R
def test_oeno_one_never_pre_excluded(client, tmp_path):
    c = cand(abstract="Vineyard soil only, nothing else.")
    assert pre_exclusion(OENO, c, TERMS) is None
    setup_listing(tmp_path, OENO, [c])
    mock_search()
    mock_robots()
    R.get(XML_URL).mock(return_value=xml(ARTICLE))
    assert fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)["ok"] == 1


def test_pre_exclusion_codes():
    assert pre_exclusion(OENO, cand(is_preprint=True), TERMS).code == "preprint"
    assert pre_exclusion(OENO, cand(work_type="book-chapter"), TERMS).code == "type"
    assert pre_exclusion(OENO, cand(title="Erratum: something"), TERMS).code == "notice"
    assert pre_exclusion(OENO, cand(), TERMS) is None
    assert pre_exclusion(
        FERM, cand(abstract="Kimchi."), TERMS).code == "relevance"
    assert pre_exclusion(FERM, cand(abstract="About wine."), TERMS) is None
    assert pre_exclusion(FERM, cand(abstract=""), TERMS) is None


@R
def test_retry_no_channel_flag(client, tmp_path):
    setup_listing(tmp_path, OENO, [cand(links=[])])
    mock_search()
    first = fetch_collection(client, OENO, tmp_path, TERMS, **NOSLEEP)
    assert first["no-channel"] == 1
    R.reset()
    assert fetch_collection(client, OENO, tmp_path, TERMS, **NOSLEEP)["skipped-done"] == 1
    assert len(R.calls) == 0
    again = fetch_collection(client, OENO, tmp_path, TERMS, retry_no_channel=True, **NOSLEEP)
    assert again["no-channel"] == 1 and again["skipped-done"] == 0


@R
def test_robots_cache_uses_agent(client, tmp_path):
    setup_listing(tmp_path, OENO, [cand()])
    mock_search()
    mock_robots(f"User-agent: {AGENT}\nDisallow: /")
    route = R.get(XML_URL).mock(return_value=xml(ARTICLE))
    result = fetch_collection(client, OENO, tmp_path, TERMS, **NOSLEEP)
    assert result["no-channel"] == 1 and route.call_count == 0
    (ev,) = events(tmp_path, OENO).values()
    assert "robots.txt" in ev["note"]


@R
def test_limit_counts_worked_documents(client, tmp_path):
    three(tmp_path)
    first = fetch_collection(client, EP, tmp_path, TERMS, limit=2, **NOSLEEP)
    assert first["ok"] == 2
    second = fetch_collection(client, EP, tmp_path, TERMS, limit=2, **NOSLEEP)
    assert second["ok"] == 1 and second["skipped-done"] == 2


@R
def test_progress_called_every_25(client, tmp_path):
    cs = [epmc_cand(f"10.1/e{i:02d}", pmcid=f"PMC{i}") for i in range(26)]
    setup_listing(tmp_path, EP, cs)
    for c in cs:
        R.get(f"{EPMC}/{c.pmcid}/fullTextXML").mock(return_value=xml(ARTICLE))
    seen = []
    fetch_collection(client, EP, tmp_path, TERMS, progress=lambda c: seen.append(c["ok"]), **NOSLEEP)
    assert seen == [25]


@R
def test_missing_listing_is_made_and_saved(client, tmp_path):
    R.get("https://api.crossref.org/journals/2494-1271").mock(
        return_value=httpx.Response(200, json={"message": {"title": "OENO One"}}))
    R.get("https://api.crossref.org/journals/2494-1271/works").mock(
        return_value=httpx.Response(200, json={"message": {"items": [], "total-results": 0}}))
    R.get(f"{EPMC}/search").mock(
        return_value=httpx.Response(200, json={"hitCount": 0, "resultList": {"result": []}}))
    result = fetch_collection(client, OENO, tmp_path, TERMS, **NOSLEEP)
    assert isinstance(result, Counter)
    assert (tmp_path / "listing" / "oeno-one.json").exists()


# ---- probe ----

def many(n):
    return [cand(f"10.1/p{i:02d}") for i in range(n)]


def test_probe_is_deterministic():
    listing = Listing("oeno-one", "q", "2026-01-01", list(reversed(many(20))))
    a = select_probe(listing, OENO, TERMS, n=5)
    b = select_probe(listing, OENO, TERMS, n=5)
    assert [c.source_id for c in a] == [c.source_id for c in b] and len(a) == 5
    assert len(select_probe(listing, OENO, TERMS, n=50)) == 20


def test_probe_skips_pre_excluded():
    cs = many(3) + [cand("10.1/pre", is_preprint=True)]
    listing = Listing("oeno-one", "q", "2026-01-01", cs)
    assert "10.1/pre" not in [c.source_id for c in select_probe(listing, OENO, TERMS, n=10)]


@R
def test_probe_report_fields(client, tmp_path):
    setup_listing(tmp_path, EP, [epmc_cand(), epmc_cand("10.1/f", pmcid="PMC9")])
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(ARTICLE))
    R.get(f"{EPMC}/PMC9/fullTextXML").mock(return_value=httpx.Response(404))
    mock_robots()
    report = probe_collection(client, EP, tmp_path, TERMS, n=5, today="2026-02-02", **NOSLEEP)
    assert report["collection"] == EP.collection and report["n"] == 5 and report["listed"] == 2
    assert report["date"] == "2026-02-02" and report["seed"] == fetch.PROBE_SEED
    assert report["summary"] == {"ok": 1, "no-channel": 1}
    keys = {"source_id", "doi", "pmcid", "status", "channel", "url", "note", "attempts", "page_url",
            "page_note", "api_license", "document_license", "license_chosen", "license_evidence",
            "has_body", "sections", "words"}
    for d in report["documents"]:
        assert set(d) == keys
    ok = next(d for d in report["documents"] if d["status"] == "ok")
    assert ok["document_license"] == "CC-BY-4.0" and ok["has_body"] is True
    assert ok["sections"] > 0 and ok["words"] > 0


@R
def test_probe_leaves_real_state_untouched(client, tmp_path):
    setup_listing(tmp_path, EP, [epmc_cand()])
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(ARTICLE))
    mock_robots()
    probe_collection(client, EP, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    real = fetch.state_path(tmp_path, EP.collection)
    assert not real.exists() or real.read_bytes() == b""


@R
def test_probe_uses_page_licence(client, tmp_path):
    setup_listing(tmp_path, OENO, [cand()])
    mock_search()
    mock_robots()
    R.get(XML_URL).mock(return_value=xml(NAMESPACED))
    R.get(PAGE_URL).mock(return_value=httpx.Response(200, content=PAGE))
    report = probe_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    (d,) = report["documents"]
    assert d["document_license"] == "CC-BY-4.0"
    assert d["license_evidence"].startswith(PAGE_SOURCE)
    assert d["page_url"] == PAGE_URL


# ---- the article page ----

def crossref_setup(page=PAGE, jats=NAMESPACED, page_status=200):
    mock_search()
    mock_robots()
    xml_route = R.get(XML_URL).mock(return_value=xml(jats))
    page_route = R.get(PAGE_URL).mock(return_value=httpx.Response(page_status, content=page))
    page_route.xml_route = xml_route
    return page_route


def run(client, tmp_path, c=None, cfg=OENO, robots=None, **kw):
    state = StateLog(tmp_path / "s.jsonl")
    return process_candidate(client, cfg, c or cand(), tmp_path, state,
                             robots or RobotsCache(client, AGENT, **NOSLEEP),
                             today="2026-02-02", **NOSLEEP, **kw)


@R
def test_crossref_xml_without_license_reads_page_once(client, tmp_path):
    page = crossref_setup()
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 1
    assert page_path(tmp_path, "10.1/a").read_bytes() == PAGE
    assert ev["page_sha256"] == sha256_hex(PAGE)
    assert ev["page_url"] == PAGE_URL and ev["page_note"] == "letta"


@R
def test_page_not_read_when_jats_has_license(client, tmp_path):
    page = crossref_setup(jats=ARTICLE)
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 0
    assert ev["page_url"] is None and ev["page_sha256"] is None


@R
def test_page_read_for_empty_license_element(client, tmp_path):
    page = crossref_setup(jats=NO_LICENSE_ELEMENT)
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 1
    assert ev["page_note"] == "letta" and ev["page_sha256"] == sha256_hex(PAGE)
    d = license_for_event(cand(), ev, parse_jats(NO_LICENSE_ELEMENT), PAGE)
    assert d.license == "CC-BY-4.0" and d.evidence.startswith(PAGE_SOURCE)


@R
def test_empty_license_element_and_silent_page_is_unknown(client, tmp_path):
    page = crossref_setup(jats=NO_LICENSE_ELEMENT, page=PAGE_NO_RIGHTS)
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 1
    d = license_for_event(cand(), ev, parse_jats(NO_LICENSE_ELEMENT), PAGE_NO_RIGHTS)
    assert d.license == "unknown"


@R
def test_page_not_read_for_europepmc_channel(client, tmp_path):
    page = R.get(PAGE_URL).mock(return_value=httpx.Response(200, content=PAGE))
    R.get(f"{EPMC}/PMC123/fullTextXML").mock(return_value=xml(NAMESPACED))
    ev = run(client, tmp_path, cand(pmcid="PMC123"))
    assert ev["channel"] == "europepmc" and ev["status"] == "ok" and page.call_count == 0


@R
def test_page_forbidden_by_robots_not_requested(client, tmp_path):
    mock_search()
    mock_robots("User-agent: *\nDisallow: /article/")
    R.get(XML_URL).mock(return_value=xml(NAMESPACED))
    page = R.get(PAGE_URL).mock(return_value=httpx.Response(200, content=PAGE))
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 0
    assert ev["page_note"] == "vietata da robots.txt" and ev["page_sha256"] is None
    assert not (tmp_path / "pages").exists()


@R
def test_page_403_not_retried(client, tmp_path):
    page = crossref_setup(page_status=403)
    ev = run(client, tmp_path)
    assert ev["status"] == "ok" and page.call_count == 1
    assert "403" in ev["page_note"] and ev["page_sha256"] is None


@R
def test_page_missing_url(client, tmp_path):
    mock_search()
    mock_robots()
    R.get(XML_URL).mock(return_value=xml(NAMESPACED))
    ev = run(client, tmp_path, cand(page_url=None))
    assert ev["status"] == "ok"
    assert ev["page_note"] == "nessun URL della pagina nei metadati Crossref"
    assert ev["page_sha256"] is None


@R
def test_fetch_page_results(client):
    mock_robots()
    R.get(PAGE_URL).mock(return_value=httpx.Response(404))
    r = fetch_page(client, cand(), RobotsCache(client, AGENT, **NOSLEEP), **NOSLEEP)
    assert r.data is None and r.note == "pagina assente (404)"


@R
def test_page_network_failure_is_failed(client, tmp_path):
    page = crossref_setup(page_status=503)
    ev = run(client, tmp_path)
    assert ev["status"] == "failed" and "pagina dell'articolo" in ev["note"]
    assert raw_path(tmp_path, "10.1/a").exists()
    page.mock(return_value=httpx.Response(200, content=PAGE))
    setup_listing(tmp_path, OENO, [cand()])
    state = StateLog(tmp_path / "s.jsonl")
    assert state.latest()["10.1/a"]["status"] == "failed"
    result = fetch_collection(client, OENO, tmp_path, TERMS, retry_failed=True, **NOSLEEP)
    assert result["ok"] == 1
    assert events(tmp_path, OENO)["10.1/a"]["page_sha256"] == sha256_hex(PAGE)


@R
def test_resume_does_not_rerequest_page(client, tmp_path):
    page = crossref_setup()
    setup_listing(tmp_path, OENO, [cand()])
    xml_route = page.xml_route
    fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    R.reset()
    again = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert again["skipped-done"] == 1
    assert xml_route.call_count == 0 and page.call_count == 0
    page_path(tmp_path, "10.1/a").unlink()
    redo = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert redo["ok"] == 1 and page.call_count == 1


def seed_ok(tmp_path, jats, **extra):
    """A past `ok` event from crossref-xml, with its raw file on disk."""
    write_atomic(raw_path(tmp_path, "10.1/a"), jats)
    event = {"source_id": "10.1/a", "collection": "oeno-one", "doi": "10.1/a", "pmcid": None,
             "status": "ok", "channel": "crossref-xml", "url": XML_URL, "note": "", "attempts": [],
             "retrieved": "2026-01-01", "sha256": sha256_hex(jats), "page_url": None,
             "page_sha256": None, "page_note": None, **extra}
    StateLog(fetch.state_path(tmp_path, "oeno-one")).append(event)
    setup_listing(tmp_path, OENO, [cand()])


@R
def test_resume_reworks_ok_event_with_empty_license_and_no_page_attempt(client, tmp_path):
    page = crossref_setup(jats=NO_LICENSE_ELEMENT)
    seed_ok(tmp_path, NO_LICENSE_ELEMENT)
    result = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["ok"] == 1 and result["skipped-done"] == 0
    assert page.call_count == 1
    ev = events(tmp_path, OENO)["10.1/a"]
    assert ev["page_note"] == "letta" and ev["page_sha256"] == sha256_hex(PAGE)
    again = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert again["skipped-done"] == 1 and page.call_count == 1


@R
def test_resume_does_not_rework_when_page_already_attempted(client, tmp_path):
    page = crossref_setup(jats=NO_LICENSE_ELEMENT)
    seed_ok(tmp_path, NO_LICENSE_ELEMENT, page_note="accesso negato (403)")
    result = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["skipped-done"] == 1 and page.call_count == 0
    assert page.xml_route.call_count == 0


@R
def test_resume_does_not_rework_when_jats_has_license(client, tmp_path):
    page = crossref_setup(jats=ARTICLE)
    seed_ok(tmp_path, ARTICLE)
    result = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["skipped-done"] == 1 and page.call_count == 0


@R
def test_resume_unreadable_raw_file_counts_as_done(client, tmp_path):
    page = crossref_setup()
    seed_ok(tmp_path, MALFORMED)
    result = fetch_collection(client, OENO, tmp_path, TERMS, today="2026-02-02", **NOSLEEP)
    assert result["skipped-done"] == 1 and page.call_count == 0


# ---- license_for_event ----

CR_EVENT = {"channel": "crossref-xml", "url": XML_URL, "page_url": PAGE_URL, "page_note": "letta"}


def test_needs_page():
    ns, art = parse_jats(NAMESPACED), parse_jats(ARTICLE)
    assert needs_page("crossref-xml", ns) is True
    assert needs_page("crossref-xml", art) is False
    assert needs_page("europepmc", ns) is False
    assert needs_page(None, ns) is False
    assert needs_page("crossref-xml", parse_jats(NO_LICENSE_ELEMENT)) is True


def test_needs_page_blank_values_only():
    assert needs_page("crossref-xml", SimpleNamespace(license_raws=["", "  \n"])) is True
    assert needs_page("crossref-xml", SimpleNamespace(license_raws=["", BY])) is False
    assert needs_page("europepmc", SimpleNamespace(license_raws=[""])) is False


def test_licence_for_event_empty_values_use_page():
    doc = SimpleNamespace(license_raws=["", " "])
    d = license_for_event(cand(), CR_EVENT, doc, PAGE)
    assert d.license == "CC-BY-4.0" and d.evidence.startswith(PAGE_SOURCE)
    d = license_for_event(cand(), CR_EVENT, SimpleNamespace(license_raws=["", BYNC]), PAGE)
    assert d.license == "CC-BY-NC-4.0" and d.evidence.startswith("JATS da crossref-xml")


def test_licence_for_event_page_by_crossref_by():
    d = license_for_event(cand(api_license_raw=BY), CR_EVENT, parse_jats(NAMESPACED), PAGE)
    assert d.license == "CC-BY-4.0" and d.mismatch is None
    assert d.evidence.startswith("pagina dell'articolo (DC.Rights) (https://")


def test_licence_for_event_page_by_crossref_silent():
    d = license_for_event(cand(api_license_raw=None), CR_EVENT, parse_jats(NAMESPACED), PAGE)
    assert d.license == "CC-BY-4.0" and d.mismatch is None


def test_licence_for_event_page_unread_crossref_by():
    event = {**CR_EVENT, "page_note": "accesso negato (403)"}
    d = license_for_event(cand(api_license_raw=BY), event, parse_jats(NAMESPACED), None)
    assert d.license == "unknown"
    assert d.mismatch["api_license"] == "CC-BY-4.0"
    assert "accesso negato (403)" in d.mismatch["document_source"]
    assert d.evidence == f"Crossref: {BY}"


def test_licence_for_event_page_without_dc_rights():
    d = license_for_event(cand(api_license_raw=BY), CR_EVENT, parse_jats(NAMESPACED), PAGE_NO_RIGHTS)
    assert d.license == "unknown"


def test_licence_for_event_page_nc():
    d = license_for_event(cand(api_license_raw=BY), CR_EVENT, parse_jats(NAMESPACED), PAGE_NC)
    assert d.license == "CC-BY-NC-4.0" and d.mismatch is not None


def test_licence_for_event_jats_wins_over_page():
    d = license_for_event(cand(api_license_raw=BY), CR_EVENT, parse_jats(ARTICLE), PAGE_NC)
    assert d.license == "CC-BY-4.0"
    assert d.evidence.startswith("JATS da crossref-xml")


def test_licence_for_event_europepmc_without_license():
    event = {"channel": "europepmc", "url": f"{EPMC}/PMC1/fullTextXML"}
    d = license_for_event(epmc_cand(api_license_raw="cc by"), event, parse_jats(NAMESPACED), PAGE)
    assert d.license == "unknown"
