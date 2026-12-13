import gzip
from datetime import datetime, timezone

import httpx
import pytest
import respx

from oenocorpus.census import http
from oenocorpus.census.http import (
    CensusError,
    HttpStatusError,
    ResponseTooLargeError,
    RobotsCache,
    get_bytes,
    get_json,
    make_client,
    parse_retry_after,
)

URL = "https://api.example.com/x"
NOW = datetime(2026, 10, 21, 7, 28, 0, tzinfo=timezone.utc)


def nosleep(s):
    pass


def long_waits(waits):
    """Waits caused by retries (the throttle's sub-second pauses are left out)."""
    return [w for w in waits if w >= 1]


@respx.mock
def test_retry_after_seconds_is_respected(client):
    respx.get(URL).mock(side_effect=[
        httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={})])
    waits = []
    get_json(client, URL, {}, sleep=waits.append)
    assert long_waits(waits) == [7]


@respx.mock
def test_retry_after_shorter_than_backoff_keeps_backoff(client):
    respx.get(URL).mock(side_effect=[
        httpx.Response(503, headers={"Retry-After": "1"}), httpx.Response(200, json={})])
    waits = []
    get_json(client, URL, {}, sleep=waits.append)
    assert long_waits(waits) == [2]


def test_retry_after_http_date():
    assert parse_retry_after("Wed, 21 Oct 2026 07:28:30 GMT", now=NOW) == 30


def test_retry_after_in_the_past_is_zero():
    assert parse_retry_after("Wed, 21 Oct 2026 07:20:00 GMT", now=NOW) == 0


def test_retry_after_non_ascii_digits_is_none():
    assert parse_retry_after("²", now=NOW) is None
    assert parse_retry_after("١٢", now=NOW) is None


def test_response_too_large_is_a_census_error():
    assert issubclass(ResponseTooLargeError, CensusError)


def test_retry_after_garbage_is_none():
    assert parse_retry_after("domani", now=NOW) is None
    assert parse_retry_after(None, now=NOW) is None


@respx.mock
def test_retry_after_too_long_raises_at_once(client):
    route = respx.get(URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "3600"}))
    with pytest.raises(CensusError, match="3600"):
        get_json(client, URL, {}, sleep=nosleep)
    assert route.call_count == 1


@respx.mock
def test_403_raises_http_status_error_with_status(client):
    respx.get(URL).mock(return_value=httpx.Response(403))
    with pytest.raises(HttpStatusError) as e:
        get_json(client, URL, {}, sleep=nosleep)
    assert e.value.status == 403
    assert isinstance(e.value, CensusError)


@respx.mock
def test_get_bytes_stops_over_limit(client):
    respx.get(URL).mock(return_value=httpx.Response(200, content=b"x" * 2000))
    with pytest.raises(ResponseTooLargeError, match="oltre 1000 byte"):
        get_bytes(client, URL, max_bytes=1000, sleep=nosleep)


@respx.mock
def test_get_bytes_returns_body(client):
    respx.get(URL).mock(return_value=httpx.Response(200, content=b"abc"))
    assert get_bytes(client, URL, max_bytes=1000, sleep=nosleep) == b"abc"


GZIP = {"Content-Encoding": "gzip"}


@respx.mock
def test_get_bytes_reads_gzip_body(client):
    respx.get(URL).mock(return_value=httpx.Response(
        200, headers=GZIP, content=gzip.compress(b"hello robots")))
    assert get_bytes(client, URL, max_bytes=1000, sleep=nosleep) == b"hello robots"


@respx.mock
def test_get_bytes_limit_applies_to_decompressed_bytes(client):
    packed = gzip.compress(b"x" * 5000)
    assert len(packed) < 1000
    respx.get(URL).mock(return_value=httpx.Response(200, headers=GZIP, content=packed))
    with pytest.raises(ResponseTooLargeError):
        get_bytes(client, URL, max_bytes=1000, sleep=nosleep)


@respx.mock
def test_rebuilt_response_keeps_content_type_drops_encoding_headers(client):
    respx.get(URL).mock(return_value=httpx.Response(
        200, headers={**GZIP, "Content-Type": "text/plain", "x-keep": "1"},
        content=gzip.compress(b"abc")))
    response = http._fetch(client, URL, {}, 1000)
    assert response.headers["Content-Type"] == "text/plain"
    assert response.headers["x-keep"] == "1"
    assert "content-encoding" not in response.headers
    assert "transfer-encoding" not in response.headers
    assert response.content == b"abc"


@respx.mock
def test_error_status_keeps_retry_after_drops_encoding_headers(client):
    respx.get(URL).mock(return_value=httpx.Response(
        503, headers={**GZIP, "Content-Length": "99", "Retry-After": "7"}))
    response = http._fetch(client, URL, {}, 1000)
    assert response.headers["Retry-After"] == "7"
    for name in ("content-encoding", "content-length", "transfer-encoding"):
        assert name not in response.headers


@respx.mock
def test_fake_gzip_body_is_a_census_error_after_retries(client):
    route = respx.get(URL).mock(return_value=httpx.Response(
        200, headers=GZIP, stream=httpx.ByteStream(b"this is not gzip")))
    waits = []
    with pytest.raises(CensusError, match=r"api\.example\.com/x.*after 4 attempts"):
        get_bytes(client, URL, max_bytes=1000, sleep=waits.append)
    assert route.call_count == 4
    assert long_waits(waits) == [2, 4, 8]


@respx.mock
def test_robots_gzip_body_is_read_and_applied(client):
    robots_url = "https://site.example.com/robots.txt"
    respx.get(robots_url).mock(return_value=httpx.Response(
        200, headers=GZIP, content=gzip.compress(b"User-agent: *\nDisallow: /article/\n")))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    assert robots.allowed("https://site.example.com/article/1") is False
    assert robots.allowed("https://site.example.com/about") is True


@respx.mock
def test_get_bytes_404_is_none(client):
    respx.get(URL).mock(return_value=httpx.Response(404))
    assert get_bytes(client, URL, max_bytes=10, sleep=nosleep) is None


def test_user_agent_agent_name():
    with make_client("tester@example.com", agent="oenocorpus-collect") as c:
        assert c.headers["User-Agent"] == "oenocorpus-collect (mailto:tester@example.com)"


def test_client_timeout_default_and_override():
    with make_client("tester@example.com") as c:
        assert c.timeout == httpx.Timeout(90.0)
    with make_client("tester@example.com", timeout=12.0) as c:
        assert c.timeout == httpx.Timeout(12.0)


def test_ipv4_env_builds_transport_with_local_address(monkeypatch):
    seen = []
    real = httpx.HTTPTransport

    def spy(*args, **kwargs):
        seen.append(kwargs.get("local_address"))
        return real(*args, **kwargs)

    monkeypatch.setattr(http.httpx, "HTTPTransport", spy)
    monkeypatch.delenv("OENOCORPUS_IPV4", raising=False)
    make_client("tester@example.com").close()
    assert seen == []
    monkeypatch.setenv("OENOCORPUS_IPV4", "1")
    make_client("tester@example.com").close()
    assert seen == ["0.0.0.0"]
    make_client("tester@example.com", ipv4_only=True).close()
    assert seen == ["0.0.0.0", "0.0.0.0"]


ROBOTS = "https://site.example.com/robots.txt"


@respx.mock
def test_robots_disallow(client):
    respx.get(ROBOTS).mock(return_value=httpx.Response(
        200, text="User-agent: *\nDisallow: /article/\n"))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    assert robots.allowed("https://site.example.com/article/1") is False
    assert robots.allowed("https://site.example.com/about") is True


@respx.mock
def test_robots_404_allows_all(client):
    respx.get(ROBOTS).mock(return_value=httpx.Response(404))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    assert robots.allowed("https://site.example.com/article/1") is True


@respx.mock
def test_robots_other_4xx_allows_all(client):
    respx.get(ROBOTS).mock(return_value=httpx.Response(403))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    assert robots.allowed("https://site.example.com/article/1") is True


@respx.mock
def test_robots_5xx_disallows_all(client):
    respx.get(ROBOTS).mock(return_value=httpx.Response(503))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    assert robots.allowed("https://site.example.com/about") is False


@respx.mock
def test_robots_read_once_per_host(client):
    route = respx.get(ROBOTS).mock(return_value=httpx.Response(200, text="User-agent: *\n"))
    robots = RobotsCache(client, "oenocorpus-collect", sleep=nosleep)
    robots.allowed("https://site.example.com/a")
    robots.allowed("https://site.example.com/b")
    assert route.call_count == 1


def robots_allowed(client, body, url, agent="oenocorpus-collect"):
    with respx.mock:
        respx.get(ROBOTS).mock(return_value=httpx.Response(200, text=body))
        return RobotsCache(client, agent, sleep=nosleep).allowed(url)


def test_robots_wildcard_and_end_anchor(client):
    body = "User-agent: *\nDisallow: */download$\n"
    assert robots_allowed(client, body, "https://site.example.com/a/b/download") is False
    assert robots_allowed(client, body, "https://site.example.com/a/b/download/x") is True


def test_robots_wildcard_matches_query(client):
    body = "User-agent: *\nDisallow: /*?\n"
    assert robots_allowed(client, body, "https://site.example.com/x?y=1") is False
    assert robots_allowed(client, body, "https://site.example.com/x") is True


def test_robots_longer_allow_beats_disallow(client):
    body = "User-agent: *\nDisallow: /article/\nAllow: /article/open/\n"
    assert robots_allowed(client, body, "https://site.example.com/article/open/1") is True
    assert robots_allowed(client, body, "https://site.example.com/article/closed/1") is False


def test_robots_tie_goes_to_allow(client):
    body = "User-agent: *\nDisallow: /a\nAllow: /a\n"
    assert robots_allowed(client, body, "https://site.example.com/a") is True


def test_robots_agent_version_is_ignored(client):
    body = "User-agent: oenocorpus-collect\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    url = "https://site.example.com/article/1"
    assert robots_allowed(client, body, url, agent="oenocorpus-collect/0.1") is False
    assert robots_allowed(client, body, url, agent="OenoCorpus-Collect (extra)") is False


def test_robots_specific_group_beats_star(client):
    body = (
        "User-agent: *\nDisallow: /\n\n"
        "User-agent: OenoCorpus-Collect\nDisallow: /private/\n"
    )
    assert robots_allowed(client, body, "https://site.example.com/article/1") is True
    assert robots_allowed(client, body, "https://site.example.com/private/1") is False


def test_robots_empty_disallow_forbids_nothing(client):
    body = "User-agent: *\nDisallow:\n"
    assert robots_allowed(client, body, "https://site.example.com/anything") is True


def test_robots_consecutive_user_agents_share_a_group(client):
    body = "User-agent: other\nUser-agent: oenocorpus-collect\nDisallow: /x\n"
    assert robots_allowed(client, body, "https://site.example.com/x") is False
