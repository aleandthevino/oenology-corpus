"""HTTP layer shared by the census clients: contact header, rate limit, retries."""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

MAILTO_ENV = "OENOCORPUS_MAILTO"
MAX_REQUESTS_PER_SECOND = 5
RETRY_WAITS = (2, 4, 8)

# Last request time per host (the "service"), for the rate limit.
_last_call: dict[str, float] = {}


class CensusError(Exception):
    """A census count could not be completed reliably."""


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


def make_client(mailto: str | None = None) -> httpx.Client:
    """Build a client whose User-Agent carries the contact address (from the environment by default)."""
    if mailto is None:
        mailto = os.environ.get(MAILTO_ENV, "")
    if not mailto.strip():
        raise CensusError(f"{MAILTO_ENV} is not set: a contact address is required")
    return httpx.Client(
        headers={"User-Agent": f"oenocorpus-census (mailto:{mailto.strip()})"},
        timeout=60.0,
        follow_redirects=True,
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


def _get(
    client: httpx.Client,
    url: str,
    params: dict,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    allow_404: bool = False,
) -> httpx.Response | None:
    host = httpx.URL(url).host
    for attempt in range(len(RETRY_WAITS) + 1):
        _throttle(host, sleep, clock)
        try:
            response = client.get(url, params=params)
        except httpx.TransportError as exc:
            problem = f"transport error: {exc}"
        else:
            status = response.status_code
            if status == 404 and allow_404:
                return None
            if status == 429 or status >= 500:
                problem = f"HTTP {status}"
            elif status >= 400:
                raise CensusError(f"{url}: HTTP {status}")
            else:
                return response
        if attempt == len(RETRY_WAITS):
            raise CensusError(f"{url}: {problem} after {attempt + 1} attempts")
        sleep(RETRY_WAITS[attempt])
    raise AssertionError("unreachable")


def get_json(
    client: httpx.Client,
    url: str,
    params: dict,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict:
    """GET a JSON document, at most 5 requests/s per host; retry 429/5xx after 2, 4, 8 s."""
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
