import httpx
import pytest
import respx

from oenocorpus.census import crossref
from oenocorpus.census.http import CensusError, HttpStatusError
from oenocorpus.collect.config import CollectionConfig
from oenocorpus.collect.listing import (
    Candidate,
    Listing,
    list_candidates,
    list_crossref,
    epmc_pmcids_by_issn,
    list_europepmc,
    strip_markup,
)

NOSLEEP = {"sleep": lambda s: None}
CR = "https://api.crossref.org"
EP = "https://www.ebi.ac.uk/europepmc/webservices/rest"
BY = "https://creativecommons.org/licenses/by/4.0/"
BYNC = "https://creativecommons.org/licenses/by-nc/4.0/"

CR_CFG = CollectionConfig(
    collection="oeno-one", label="OENO One", via="crossref", relevance="not-viticulture-only",
    issn="2494-1271", expected_title="OENO One")
EP_CFG = CollectionConfig(
    collection="europepmc-oa-enology", label="Europe PMC", via="europepmc", relevance="query",
    query="wine AND OPEN_ACCESS:y")


def journal(title="OENO One"):
    return httpx.Response(200, json={"message": {"title": title}})


def works(items, cursor="next", total=0):
    return httpx.Response(200, json={
        "message": {"items": items, "next-cursor": cursor, "total-results": total}})


def mock_crossref(items, epmc_records=()):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{EP}/search").mock(side_effect=[ep_page(list(epmc_records)), ep_page([])])
    return respx.get(f"{CR}/journals/2494-1271/works").mock(
        side_effect=[works(items, total=len(items)), works([])])


@respx.mock
def test_crossref_listing_fields(client):
    mock_crossref([{
        "DOI": "10.1000/ABC.1",
        "title": ["A test"],
        "abstract": "<jats:p>Wine  yeast</jats:p>",
        "author": [{"given": "Ada", "family": "Rossi"}],
        "issued": {"date-parts": [[2021, 3]]},
        "license": [{"URL": BYNC, "content-version": "am"}, {"URL": BY, "content-version": "vor"}],
        "link": [
            {"URL": "https://example.com/a.xml", "content-type": "application/xml",
             "intended-application": "text-mining"},
            {"URL": "https://example.com/a.pdf", "content-type": "application/pdf",
             "intended-application": "similarity-checking"},
        ],
        "type": "journal-article",
    }])
    listing = list_crossref(client, CR_CFG, retrieved="2026-01-02", **NOSLEEP)
    assert listing.collection == "oeno-one"
    assert listing.query == "issn:2494-1271"
    assert listing.retrieved == "2026-01-02"
    (c,) = listing.candidates
    assert c.source_id == "10.1000/abc.1"
    assert c.doi == "10.1000/ABC.1"
    assert c.collection == "oeno-one"
    assert c.abstract == "Wine yeast"
    assert c.authors == ["Ada Rossi"]
    assert c.year == 2021
    assert c.api_license_raw == BY
    assert c.api_license_source == "Crossref"
    assert c.work_type == "journal-article"
    assert c.is_preprint is False
    assert c.links == [
        {"url": "https://example.com/a.xml", "content_type": "application/xml",
         "intended_application": "text-mining"},
        {"url": "https://example.com/a.pdf", "content_type": "application/pdf",
         "intended_application": "similarity-checking"},
    ]


@respx.mock
def test_crossref_listing_no_license_is_none(client):
    mock_crossref([{"DOI": "10.1000/x", "type": "journal-article"}])
    (c,) = list_crossref(client, CR_CFG, **NOSLEEP).candidates
    assert c.api_license_raw is None


@respx.mock
def test_crossref_listing_page_url(client):
    route = mock_crossref([
        {"DOI": "10.1000/a", "type": "journal-article",
         "resource": {"primary": {"URL": "https://journal.example.org/article/view/1"}}},
        {"DOI": "10.1000/b", "type": "journal-article"},
    ])
    first, second = list_crossref(client, CR_CFG, **NOSLEEP).candidates
    assert first.page_url == "https://journal.example.org/article/view/1"
    assert second.page_url is None
    assert "resource" in route.calls[0].request.url.params["select"].split(",")


@respx.mock
def test_crossref_select_non_include_language(client):
    route = mock_crossref([{"DOI": "10.1000/a", "type": "journal-article"}])
    list_crossref(client, CR_CFG, **NOSLEEP)
    campi = route.calls[0].request.url.params["select"].split(",")
    assert "language" not in campi
    for atteso in ("resource", "abstract", "link", "license", "type"):
        assert atteso in campi


@respx.mock
def test_crossref_listing_title_venue_language(client):
    mock_crossref([
        {"DOI": "10.1000/a", "title": ["<i>Wine</i> test"], "container-title": ["OENO One"],
         "language": "fr", "type": "journal-article"},
        {"DOI": "10.1000/b", "type": "journal-article"},
    ])
    first, second = list_crossref(client, CR_CFG, **NOSLEEP).candidates
    assert first.title == "Wine test"
    assert first.venue == "OENO One"
    assert first.language == "fr"
    assert first.pmcid is None
    assert (second.title, second.venue, second.language) == ("", "", None)


@respx.mock
def test_crossref_authors_given_family_and_collective(client):
    mock_crossref([{
        "DOI": "10.1000/a", "type": "journal-article",
        "author": [{"given": "Ada", "family": "Rossi"}, {"family": "Verdi"}, {"name": "The Consortium"}],
    }])
    (c,) = list_crossref(client, CR_CFG, **NOSLEEP).candidates
    assert c.authors == ["Ada Rossi", "Verdi", "The Consortium"]


@respx.mock
def test_crossref_title_mismatch_raises(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal("Journal of Dairy Science"))
    with pytest.raises(CensusError, match="OENO One"):
        list_crossref(client, CR_CFG, **NOSLEEP)


@respx.mock
def test_crossref_total_mismatch_raises_no_partial(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(side_effect=[
        works([{"DOI": "10.1000/a", "type": "journal-article"}], total=5),
        works([]),
    ])
    with pytest.raises(CensusError, match="declares 5"):
        list_crossref(client, CR_CFG, **NOSLEEP)


@respx.mock
def test_crossref_item_without_type_raises_with_doi(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(return_value=works([{"DOI": "10.1000/notype"}]))
    with pytest.raises(CensusError, match="10.1000/notype"):
        list_crossref(client, CR_CFG, **NOSLEEP)


@respx.mock
def test_crossref_select_rejected_raises_status(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(return_value=httpx.Response(400))
    with pytest.raises(HttpStatusError) as err:
        list_crossref(client, CR_CFG, **NOSLEEP)
    assert err.value.status == 400


def ep_page(records, next_cursor="n", hit_count=None):
    return httpx.Response(200, json={
        "hitCount": len(records) if hit_count is None else hit_count,
        "nextCursorMark": next_cursor,
        "resultList": {"result": records},
    })


def mock_europepmc(records):
    return respx.get(f"{EP}/search").mock(side_effect=[ep_page(records), ep_page([])])


@respx.mock
def test_europepmc_listing_fields(client):
    route = mock_europepmc([{
        "id": "12345678", "source": "MED", "pmcid": "PMC123",
        "title": "Wine <i>fining</i>", "abstractText": "<h4>Aim</h4> Fining  agents",
        "authorList": {"author": [{"fullName": "Rossi A"}, {"fullName": "Verdi B"}]},
        "pubYear": "2020", "journalInfo": {"journal": {"title": "Some Journal"}},
        "language": "eng", "license": "cc by",
        "pubTypeList": {"pubType": ["Journal Article", "Review"]},
    }])
    listing = list_europepmc(client, EP_CFG, retrieved="2026-01-02", **NOSLEEP)
    assert listing.query == "wine AND OPEN_ACCESS:y"
    (c,) = listing.candidates
    assert c.source_id == "pmc123"
    assert c.doi is None
    assert c.pmcid == "PMC123"
    assert c.title == "Wine fining"
    assert c.abstract == "Aim Fining agents"
    assert c.authors == ["Rossi A", "Verdi B"]
    assert c.year == 2020
    assert c.venue == "Some Journal"
    assert c.language == "en"
    assert c.api_license_raw == "cc by"
    assert c.api_license_source == "Europe PMC"
    assert c.links == []
    assert c.work_type == "Journal Article; Review"
    assert c.is_preprint is False
    assert c.page_url is None
    params = route.calls[0].request.url.params
    assert params["query"] == "wine AND OPEN_ACCESS:y"
    assert params["resultType"] == "core"
    assert params["pageSize"] == "1000"


@respx.mock
def test_europepmc_source_id_fallbacks(client):
    mock_europepmc([
        {"id": "1", "source": "MED", "doi": "10.1000/X", "pmcid": "PMC9"},
        {"id": "12345678", "source": "MED"},
    ])
    first, second = list_europepmc(client, EP_CFG, **NOSLEEP).candidates
    assert first.source_id == "10.1000/x"
    assert second.source_id == "med-12345678"
    assert second.year is None
    assert second.language is None


@pytest.mark.parametrize("code, expected", [
    ("eng", "en"), ("fre", "fr"), ("fra", "fr"), ("spa", "es"), ("ita", "it"),
    ("ger", "de"), ("deu", "de"), ("por", "pt"), ("rus", "rus"),
])
@respx.mock
def test_europepmc_language_codes(client, code, expected):
    mock_europepmc([{"id": "1", "source": "MED", "language": code}])
    (c,) = list_europepmc(client, EP_CFG, **NOSLEEP).candidates
    assert c.language == expected


@respx.mock
def test_europepmc_preprint_flag(client):
    mock_europepmc([{"id": "PPR1", "source": "PPR"}, {"id": "2", "source": "MED"}])
    first, second = list_europepmc(client, EP_CFG, **NOSLEEP).candidates
    assert first.is_preprint is True
    assert first.source_id == "ppr-ppr1"
    assert second.is_preprint is False


@respx.mock
def test_europepmc_total_mismatch_raises(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"id": "1", "source": "MED"}], hit_count=3), ep_page([])])
    with pytest.raises(CensusError, match="declares 3"):
        list_europepmc(client, EP_CFG, **NOSLEEP)


@respx.mock
def test_list_candidates_dispatches_on_via(client):
    mock_crossref([{"DOI": "10.1000/a", "type": "journal-article"}])
    assert list_candidates(client, CR_CFG, **NOSLEEP).candidates[0].source_id == "10.1000/a"
    mock_europepmc([{"id": "1", "source": "MED"}])
    assert list_candidates(client, EP_CFG, **NOSLEEP).candidates[0].source_id == "med-1"


def make_candidate(**kw):
    base = dict(
        collection="oeno-one", source_id="10.1000/a", doi="10.1000/A", pmcid=None, title="T",
        abstract="A", year=2020, authors=["Ada Rossi"], venue="V", language="en",
        api_license_raw=BY, api_license_source="Crossref",
        links=[{"url": "u", "content_type": "c", "intended_application": "i"}],
        work_type="journal-article", is_preprint=False)
    base.update(kw)
    return Candidate(**base)


def test_candidate_roundtrip():
    for c in (make_candidate(), make_candidate(page_url="https://journal.example.org/a"),
              make_candidate(epmc_checked=True)):
        assert Candidate.from_dict(c.to_dict()) == c
    assert make_candidate(epmc_checked=True).to_dict()["epmc_checked"] is True
    old = make_candidate().to_dict()
    del old["page_url"]
    del old["epmc_checked"]
    assert Candidate.from_dict(old).page_url is None
    assert Candidate.from_dict(old).epmc_checked is False


def test_listing_roundtrip():
    listing = Listing(collection="oeno-one", query="issn:1", retrieved="2026-01-02",
                      candidates=[make_candidate(), make_candidate(page_url="https://x.example.org/")])
    assert Listing.from_dict(listing.to_dict()) == listing
    old = listing.to_dict()
    for cand in old["candidates"]:
        del cand["page_url"]
        del cand["epmc_checked"]
    assert all(c.page_url is None for c in Listing.from_dict(old).candidates)


@pytest.mark.parametrize("raw, expected", [
    (None, ""), ("", ""), ("<jats:p>Wine  yeast</jats:p>", "Wine yeast"),
    ("<i>a</i>\n b", "a b"), ("plain", "plain"),
    ("<jats:p>SO2 &amp; pH &lt; 3.5</jats:p>", "SO2 & pH < 3.5"),
    ("a &lt;i&gt;b&lt;/i&gt;", "a <i>b</i>"),
])
def test_strip_markup(raw, expected):
    assert strip_markup(raw) == expected


# ---- Europe PMC once per ISSN ----

@respx.mock
def test_epmc_pmcids_by_issn_two_pages(client):
    route = respx.get(f"{EP}/search").mock(side_effect=[
        httpx.Response(200, json={"hitCount": 3, "nextCursorMark": "c2", "resultList": {"result": [
            {"id": "1", "doi": "10.1000/ABC.1", "pmcid": "PMC1"},
            {"id": "2", "pmcid": "PMC2"},  # no DOI: collected but not mapped
        ]}}),
        httpx.Response(200, json={"hitCount": 3, "nextCursorMark": "c3", "resultList": {"result": [
            {"id": "3", "doi": "10.1000/def.2", "pmcid": "PMC3"},
        ]}}),
        ep_page([]),
    ])
    assert epmc_pmcids_by_issn(client, "2494-1271", **NOSLEEP) == {
        "10.1000/abc.1": "PMC1", "10.1000/def.2": "PMC3"}
    first = route.calls[0].request.url.params
    assert "2494-1271" in first["query"] and "IN_EPMC:y" in first["query"]
    assert first["format"] == "json" and first["resultType"] == "lite"
    assert first["pageSize"] == "1000" and first["cursorMark"] == "*"
    assert route.calls[1].request.url.params["cursorMark"] == "c2"


@respx.mock
def test_epmc_pmcids_by_issn_hitcount_mismatch_raises(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"id": "1", "doi": "10.1000/a", "pmcid": "PMC1"}], hit_count=4), ep_page([])])
    with pytest.raises(CensusError, match="declares 4"):
        epmc_pmcids_by_issn(client, "2494-1271", **NOSLEEP)


@respx.mock
def test_epmc_pmcids_by_issn_empty(client):
    respx.get(f"{EP}/search").mock(side_effect=[ep_page([])])
    assert epmc_pmcids_by_issn(client, "2494-1271", **NOSLEEP) == {}


@respx.mock
def test_crossref_listing_sets_pmcid_from_issn_search(client):
    mock_crossref(
        [{"DOI": "10.1000/ABC.1", "type": "journal-article"},
         {"DOI": "10.1000/other", "type": "journal-article"}],
        epmc_records=[{"id": "1", "doi": "10.1000/abc.1", "pmcid": "PMC1"}])
    first, second = list_crossref(client, CR_CFG, **NOSLEEP).candidates
    assert first.pmcid == "PMC1"
    assert second.pmcid is None
    assert first.epmc_checked is True and second.epmc_checked is True


@respx.mock
def test_crossref_listing_epmc_search_failure_gives_no_listing(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(side_effect=[
        works([{"DOI": "10.1000/a", "type": "journal-article"}], total=1), works([])])
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"id": "1", "doi": "10.1000/x", "pmcid": "PMC1"}], hit_count=9), ep_page([])])
    with pytest.raises(CensusError, match="declares 9"):
        list_crossref(client, CR_CFG, **NOSLEEP)


@respx.mock
def test_europepmc_listing_leaves_epmc_checked_false(client):
    mock_europepmc([{"id": "1", "source": "MED", "pmcid": "PMC1"}])
    (c,) = list_europepmc(client, EP_CFG, **NOSLEEP).candidates
    assert c.epmc_checked is False


@respx.mock
def test_count_journal_unchanged(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(side_effect=[
        works([{"DOI": "a", "license": [{"URL": BY}]},
               {"DOI": "b", "license": [{"URL": BYNC}]},
               {"DOI": "c"}], total=3),
        works([]),
    ])
    r = crossref.count_journal(client, "2494-1271", "OENO One", retrieved="2026-01-02", **NOSLEEP)
    assert (r.source_id, r.label, r.query, r.total) == ("2494-1271", "OENO One", "issn:2494-1271", 3)
    assert r.by_license == {"CC-BY-4.0": 1, "CC-BY-NC-4.0": 1, "unknown": 1}
    assert r.words_sampled is None and r.sample_size == 0
