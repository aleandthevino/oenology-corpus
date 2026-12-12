"""HTTP layer shared by the census clients: contact header, rate limit, retries."""

import os
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

MAILTO_ENV = "OENOCORPUS_MAILTO"
IPV4_ENV = "OENOCORPUS_IPV4"
MAX_REQUESTS_PER_SECOND = 5
RETRY_WAITS = (2, 4, 8)
MAX_RETRY_AFTER = 120  # seconds: a longer request fails the document, to be retried later
MAX_ROBOTS_BYTES = 512 * 1024

# Last request time per host (the "service"), for the rate limit.
_last_call: dict[str, float] = {}


class CensusError(Exception):
    """A census count could not be completed reliably."""


class HttpStatusError(CensusError):
    """The server answered with a 4xx status that is neither 404 nor 429."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


@dataclass
class SourceCount:
    source_id: str
    label: str
    query: str
    retrieved: str  # ISO date (YYYY-MM-DD) of the call
    total: int
    by_license: dict[str, int] = field(default_factory=dict)
    words_sampled: int | None = None
    sample_size: int = 0


def make_client(
    mailto: str | None = None,
    agent: str = "oenocorpus-census",
    *,
    timeout: float = 90.0,
    ipv4_only: bool | None = None,
) -> httpx.Client:
    """Build a client whose User-Agent carries the contact address (from the environment by default).

    `ipv4_only` binds the client to an IPv4 local address; when not given, OENOCORPUS_IPV4=1 turns it on.
    """
    if mailto is None:
        mailto = os.environ.get(MAILTO_ENV, "")
    if not mailto.strip():
        raise CensusError(f"{MAILTO_ENV} is not set: a contact address is required")
    if ipv4_only is None:
        ipv4_only = os.environ.get(IPV4_ENV, "").strip() == "1"
    options: dict = {}
    if ipv4_only:
        options["transport"] = httpx.HTTPTransport(local_address="0.0.0.0")
    return httpx.Client(
        headers={"User-Agent": f"{agent} (mailto:{mailto.strip()})"},
        timeout=timeout,
        follow_redirects=True,
        **options,
    )


def today_iso() -> str:
    return time.strftime("%Y-%m-%d")


def _throttle(host: str, sleep: Callable[[float], None], clock: Callable[[], float]) -> None:
    last = _last_call.get(host)
    if last is not None:
        wait = last + 1 / MAX_REQUESTS_PER_SECOND - clock()
        if wait > 0:
            sleep(wait)
    _last_call[host] = clock()


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Seconds to wait from a Retry-After header (integer seconds or HTTP date); None if absent or unreadable."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    if value.isdigit():
        return float(int(value))
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - now).total_seconds())


def _fetch(client: httpx.Client, url: str, params: dict, max_bytes: int | None) -> httpx.Response:
    """One request. With `max_bytes` the body is streamed and reading stops as soon as it exceeds the limit."""
    if max_bytes is None:
        return client.get(url, params=params)
    with client.stream("GET", url, params=params) as response:
        if response.status_code >= 400:
            return httpx.Response(response.status_code, headers=response.headers)
        body = bytearray()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > max_bytes:
                raise CensusError(f"{url}: risposta oltre {max_bytes} byte")
        return httpx.Response(response.status_code, headers=response.headers, content=bytes(body))


def _get(
    client: httpx.Client,
    url: str,
    params: dict,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    allow_404: bool = False,
    max_bytes: int | None = None,
) -> httpx.Response | None:
    host = httpx.URL(url).host
    for attempt in range(len(RETRY_WAITS) + 1):
        _throttle(host, sleep, clock)
        retry_after = None
        try:
            response = _fetch(client, url, params, max_bytes)
        except httpx.TransportError as exc:
            problem = f"transport error: {exc}"
        else:
            status = response.status_code
            if status == 404 and allow_404:
                return None
            if status == 429 or status >= 500:
                problem = f"HTTP {status}"
                retry_after = parse_retry_after(
                    response.headers.get("Retry-After"), datetime.now(timezone.utc))
            elif status >= 400:
                raise HttpStatusError(f"{url}: HTTP {status}", status)
            else:
                return response
        if retry_after is not None and retry_after > MAX_RETRY_AFTER:
            raise CensusError(
                f"{url}: {problem}, Retry-After {retry_after:g} s oltre il massimo di {MAX_RETRY_AFTER} s")
        if attempt == len(RETRY_WAITS):
            raise CensusError(f"{url}: {problem} after {attempt + 1} attempts")
        sleep(max(RETRY_WAITS[attempt], retry_after or 0))
    raise AssertionError("unreachable")


def get_json(
    client: httpx.Client,
    url: str,
    params: dict,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict:
    """GET a JSON document, at most 5 requests/s per host; retry 429/5xx after 2, 4, 8 s (or Retry-After)."""
    response = _get(client, url, params, sleep, clock)
    try:
        return response.json()
    except ValueError as exc:
        raise CensusError(f"{url}: response is not JSON") from exc


def get_text(
    client: httpx.Client,
    url: str,
    params: dict | None = None,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> str | None:
    """Like get_json but returns the body as text; None when the resource is missing (404)."""
    response = _get(client, url, params or {}, sleep, clock, allow_404=True)
    return None if response is None else response.text


def get_bytes(
    client: httpx.Client,
    url: str,
    params: dict | None = None,
    *,
    max_bytes: int,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bytes | None:
    """Like get_text but streams the body as bytes; CensusError once it exceeds max_bytes; None on 404."""
    response = _get(client, url, params or {}, sleep, clock, allow_404=True, max_bytes=max_bytes)
    return None if response is None else response.content


class RobotsCache:
    """robots.txt read once per host (RFC 9309): 4xx means all allowed, 5xx or network failure all disallowed."""

    def __init__(
        self,
        client: httpx.Client,
        agent: str,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._client = client
        self._agent = agent
        self._sleep = sleep
        self._clock = clock
        self._parsers: dict[str, urllib.robotparser.RobotFileParser] = {}

    def allowed(self, url: str) -> bool:
        parsed = httpx.URL(url)
        origin = f"{parsed.scheme}://{parsed.netloc.decode()}"
        if origin not in self._parsers:
            self._parsers[origin] = self._read(f"{origin}/robots.txt")
        return self._parsers[origin].can_fetch(self._agent, url)

    def _read(self, robots_url: str) -> urllib.robotparser.RobotFileParser:
        parser = urllib.robotparser.RobotFileParser()
        try:
            body = get_bytes(
                self._client, robots_url, max_bytes=MAX_ROBOTS_BYTES,
                sleep=self._sleep, clock=self._clock)
        except HttpStatusError:
            lines: list[str] = []  # other 4xx: no usable robots.txt, everything allowed
        except CensusError:
            lines = ["User-agent: *", "Disallow: /"]  # unreachable: stay out
        else:
            lines = [] if body is None else body.decode("utf-8", errors="replace").splitlines()
        parser.parse(lines)
        parser.modified()
        return parser
