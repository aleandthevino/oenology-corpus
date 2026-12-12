import httpx
import pytest
import respx

from oenocorpus.census import crossref, europepmc
from oenocorpus.census.http import CensusError, get_json, make_client

NOSLEEP = {"sleep": lambda s: None}
CR = "https://api.crossref.org"
EP = "https://www.ebi.ac.uk/europepmc/webservices/rest"


def journal(title="OENO One"):
    return httpx.Response(200, json={"message": {"title": title}})


def works(items, cursor="next", total=0):
    return httpx.Response(200, json={
        "message": {"items": items, "next-cursor": cursor, "total-results": total}})


def lic(url, version=None):
    d = {"URL": url}
    if version:
        d["content-version"] = version
    return d


BY = "https://creativecommons.org/licenses/by/4.0/"
BYNC = "https://creativecommons.org/licenses/by-nc/4.0/"


@respx.mock
def test_crossref_counts_by_license(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal())
    respx.get(f"{CR}/journals/2494-1271/works").mock(side_effect=[
        works([{"DOI": "a", "license": [lic(BY)]},
               {"DOI": "b", "license": [lic(BYNC)]},
               {"DOI": "c"}], total=3),
        works([]),
    ])
    r = crossref.count_journal(client, "2494-1271", "OENO One", retrieved="2026-01-02", **NOSLEEP)
    assert r.total == 3
    assert r.by_license == {"CC-BY-4.0": 1, "CC-BY-NC-4.0": 1, "unknown": 1}
    assert r.words_sampled is None
    assert r.retrieved == "2026-01-02"


@respx.mock
def test_crossref_follows_cursor_until_empty_page(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal("OENO One"))
    route = respx.get(f"{CR}/journals/1111-1111/works").mock(side_effect=[
        works([{"DOI": "a", "license": [lic(BY)]}], cursor="c2", total=2),
        works([{"DOI": "b", "license": [lic(BY)]}], cursor="c3", total=2),
        works([], cursor="c4"),
    ])
    r = crossref.count_journal(client, "1111-1111", "OENO One", **NOSLEEP)
    assert r.total == 2
    assert route.call_count == 3
    cursors = [c.request.url.params["cursor"] for c in route.calls]
    assert cursors == ["*", "c2", "c3"]


@respx.mock
def test_crossref_title_mismatch_raises(client):
    respx.get(f"{CR}/journals/2494-1271").mock(return_value=journal("Journal of Dairy Science"))
    with pytest.raises(CensusError) as e:
        crossref.count_journal(client, "2494-1271", "OENO One", **NOSLEEP)
    assert "OENO One" in str(e.value)
    assert "Journal of Dairy Science" in str(e.value)


@respx.mock
def test_crossref_title_match_is_case_insensitive_inclusion(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal("OENO ONE (Online)"))
    respx.get(f"{CR}/journals/1111-1111/works").mock(return_value=works([]))
    r = crossref.count_journal(client, "1111-1111", "oeno one", **NOSLEEP)
    assert r.total == 0


@respx.mock
def test_crossref_prefers_vor_license(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal())
    respx.get(f"{CR}/journals/1111-1111/works").mock(side_effect=[
        works([{"DOI": "a", "license": [lic(BYNC, "am"), lic(BY, "vor")]}], total=1),
        works([]),
    ])
    r = crossref.count_journal(client, "1111-1111", "OENO One", **NOSLEEP)
    assert r.by_license == {"CC-BY-4.0": 1}


@respx.mock
def test_crossref_from_year_filter(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal())
    route = respx.get(f"{CR}/journals/1111-1111/works").mock(return_value=works([]))
    crossref.count_journal(client, "1111-1111", "OENO One", from_year=2020, **NOSLEEP)
    assert route.calls[0].request.url.params["filter"] == "from-issued-date:2020"


def ep_page(records, next_cursor="n", hit_count=None):
    return httpx.Response(200, json={
        "hitCount": len(records) if hit_count is None else hit_count,
        "nextCursorMark": next_cursor,
        "resultList": {"result": records},
    })


def jats(n):
    return f"<article><front><x>ignored words</x></front><body><p>{' w' * n}</p></body></article>"


@respx.mock
def test_europepmc_counts_and_samples_words(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"pmcid": "PMC1", "license": "cc by"},
                 {"pmcid": "PMC2", "license": "cc by-nc"}], "n1", hit_count=2),
        ep_page([], "n2"),
    ])
    respx.get(f"{EP}/PMC1/fullTextXML").mock(return_value=httpx.Response(200, text=jats(100)))
    respx.get(f"{EP}/PMC2/fullTextXML").mock(return_value=httpx.Response(200, text=jats(300)))
    r = europepmc.count_query(client, "epmc", "Europe PMC", "q", **NOSLEEP)
    assert r.total == 2
    assert r.by_license == {"CC-BY-4.0": 1, "CC-BY-NC-4.0": 1}
    assert r.words_sampled == 200
    assert r.sample_size == 2


@respx.mock
def test_europepmc_no_fulltext_gives_none(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"pmcid": "PMC1", "license": "cc by"}, {"id": "x"}], hit_count=2),
        ep_page([]),
    ])
    respx.get(f"{EP}/PMC1/fullTextXML").mock(return_value=httpx.Response(404))
    r = europepmc.count_query(client, "epmc", "Europe PMC", "q", **NOSLEEP)
    assert r.total == 2
    assert r.by_license == {"CC-BY-4.0": 1, "unknown": 1}
    assert r.words_sampled is None
    assert r.sample_size == 0


@respx.mock
def test_europepmc_sample_limited_to_sample_size(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"pmcid": f"PMC{i}", "license": "cc by"} for i in range(5)], hit_count=5),
        ep_page([]),
    ])
    full = respx.get(url__regex=rf"{EP}/PMC\d/fullTextXML").mock(
        return_value=httpx.Response(200, text=jats(10)))
    r = europepmc.count_query(client, "epmc", "Europe PMC", "q", sample_size=2, **NOSLEEP)
    assert full.call_count == 2
    assert r.sample_size == 2


@respx.mock
def test_crossref_total_mismatch_raises(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal())
    respx.get(f"{CR}/journals/1111-1111/works").mock(side_effect=[
        works([{"DOI": f"d{i}", "license": [lic(BY)]} for i in range(3)], total=5),
        works([]),
    ])
    with pytest.raises(CensusError) as e:
        crossref.count_journal(client, "1111-1111", "OENO One", **NOSLEEP)
    assert "1111-1111" in str(e.value)
    assert "3" in str(e.value) and "5" in str(e.value)


@respx.mock
def test_europepmc_total_mismatch_raises(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"id": str(i), "license": "cc by"} for i in range(3)], hit_count=5),
        ep_page([]),
    ])
    with pytest.raises(CensusError) as e:
        europepmc.count_query(client, "epmc", "Europe PMC", "q", **NOSLEEP)
    assert "epmc" in str(e.value)
    assert "3" in str(e.value) and "5" in str(e.value)


@respx.mock
def test_retry_then_success(client):
    route = respx.get("https://api.crossref.org/x").mock(side_effect=[
        httpx.Response(429), httpx.Response(503), httpx.Response(200, json={"ok": 1}),
    ])
    waits = []
    assert get_json(client, "https://api.crossref.org/x", {}, sleep=waits.append) == {"ok": 1}
    assert route.call_count == 3
    assert [w for w in waits if w >= 1] == [2, 4]


@respx.mock
def test_retry_exhausted_raises(client):
    route = respx.get("https://api.crossref.org/x").mock(return_value=httpx.Response(503))
    waits = []
    with pytest.raises(CensusError):
        get_json(client, "https://api.crossref.org/x", {}, sleep=waits.append)
    assert route.call_count == 4
    assert [w for w in waits if w >= 1] == [2, 4, 8]


@respx.mock
def test_client_error_is_not_retried(client):
    route = respx.get("https://api.crossref.org/x").mock(return_value=httpx.Response(400))
    with pytest.raises(CensusError):
        get_json(client, "https://api.crossref.org/x", {}, **NOSLEEP)
    assert route.call_count == 1


@respx.mock
def test_failure_mid_pagination_raises_not_partial(client):
    respx.get(f"{CR}/journals/1111-1111").mock(return_value=journal())
    respx.get(f"{CR}/journals/1111-1111/works").mock(side_effect=[
        works([{"DOI": "a", "license": [lic(BY)]}], cursor="c2", total=2),
        httpx.Response(500), httpx.Response(500), httpx.Response(500), httpx.Response(500),
    ])
    with pytest.raises(CensusError):
        crossref.count_journal(client, "1111-1111", "OENO One", **NOSLEEP)


@respx.mock
def test_rate_limit_is_five_per_second_per_service(client):
    respx.get(url__regex=r"https://api\.crossref\.org/.*").mock(
        return_value=httpx.Response(200, json={}))
    respx.get(url__regex=r"https://www\.ebi\.ac\.uk/.*").mock(
        return_value=httpx.Response(200, json={}))
    now = [100.0]
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        now[0] += s

    kw = {"sleep": sleep, "clock": lambda: now[0]}
    for _ in range(6):
        get_json(client, "https://api.crossref.org/a", {}, **kw)
    # first call free, then 5 waits of 0.2 s
    assert sleeps == pytest.approx([0.2] * 5)
    # a different service has its own budget
    sleeps.clear()
    get_json(client, f"{EP}/search", {}, **kw)
    assert sleeps == []


def test_user_agent_uses_env_mailto(monkeypatch):
    monkeypatch.setenv("OENOCORPUS_MAILTO", "someone@example.com")
    with make_client() as c:
        assert "mailto:someone@example.com" in c.headers["User-Agent"]


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_mailto_env_raises(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("OENOCORPUS_MAILTO", raising=False)
    else:
        monkeypatch.setenv("OENOCORPUS_MAILTO", value)
    with pytest.raises(CensusError):
        make_client()


@respx.mock
def test_europepmc_malformed_fulltext_is_skipped(client):
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"pmcid": "PMC1", "license": "cc by"},
                 {"pmcid": "PMC2", "license": "cc by"}], hit_count=2),
        ep_page([]),
    ])
    respx.get(f"{EP}/PMC1/fullTextXML").mock(
        return_value=httpx.Response(200, text="<article><body><p>rotto</body>"))
    respx.get(f"{EP}/PMC2/fullTextXML").mock(return_value=httpx.Response(200, text=jats(100)))
    r = europepmc.count_query(client, "epmc", "Europe PMC", "q", **NOSLEEP)
    assert r.words_sampled == 100
    assert r.sample_size == 1


@respx.mock
def test_europepmc_oversized_fulltext_is_skipped(client, monkeypatch):
    monkeypatch.setattr(europepmc, "MAX_XML_BYTES", 50)
    respx.get(f"{EP}/search").mock(side_effect=[
        ep_page([{"pmcid": "PMC1", "license": "cc by"},
                 {"pmcid": "PMC2", "license": "cc by"}], hit_count=2),
        ep_page([]),
    ])
    respx.get(f"{EP}/PMC1/fullTextXML").mock(return_value=httpx.Response(200, text=jats(100)))
    respx.get(f"{EP}/PMC2/fullTextXML").mock(
        return_value=httpx.Response(200, text="<article><body><p>w w</p></body></article>"))
    r = europepmc.count_query(client, "epmc", "Europe PMC", "q", **NOSLEEP)
    assert r.words_sampled == 2
    assert r.sample_size == 1
