"""HTTP layer shared by the census clients: contact header, rate limit, retries."""

import os
import re
import time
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
_BODY_ENCODING_HEADERS = frozenset({"content-encoding", "content-length", "transfer-encoding"})

# Last request time per host (the "service"), for the rate limit.
_last_call: dict[str, float] = {}


class CensusError(Exception):
    """A census count could not be completed reliably."""


class ResponseTooLargeError(CensusError):
    """The response body is larger than the allowed maximum."""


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
    if value.isascii() and value.isdigit():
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
        headers = _without_body_encoding(response.headers)
        if response.status_code >= 400:
            return httpx.Response(response.status_code, headers=headers)
        body = bytearray()
        for chunk in response.iter_bytes():  # already decoded: the limit counts decompressed bytes
            body += chunk
            if len(body) > max_bytes:
                raise ResponseTooLargeError(f"{url}: risposta oltre {max_bytes} byte")
        return httpx.Response(response.status_code, headers=headers, content=bytes(body))


def _without_body_encoding(headers: httpx.Headers) -> httpx.Headers:
    """Headers minus those describing the original (encoded) body, which no longer matches the rebuilt one."""
    return httpx.Headers(
        [(k, v) for k, v in headers.multi_items() if k.lower() not in _BODY_ENCODING_HEADERS])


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
        except (httpx.TransportError, httpx.DecodingError) as exc:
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


Rule = tuple[bool, "re.Pattern[str]", int]  # (allow, compiled pattern, pattern length)


def _compile_rule(pattern: str) -> "re.Pattern[str]":
    """RFC 9309 path pattern: `*` is any sequence, a trailing `$` anchors the end; otherwise a prefix match."""
    anchored = pattern.endswith("$")
    if anchored:
        pattern = pattern[:-1]
    body = ".*".join(re.escape(part) for part in pattern.split("*"))
    return re.compile(body + ("$" if anchored else ""), re.DOTALL)


def parse_robots(text: str, agent: str) -> list[Rule]:
    """Rules for `agent`: those of the groups naming its product token (what precedes the first `/` or space,
    case-insensitive), else those of the `*` groups."""
    product = re.split(r"[/\s]", agent.strip().lower(), maxsplit=1)[0]
    groups: list[tuple[list[str], list[Rule]]] = []
    in_rules = False
    for raw in text.splitlines():
        field, sep, value = raw.split("#", 1)[0].strip().partition(":")
        if not sep:
            continue
        field, value = field.strip().lower(), value.strip()
        if field == "user-agent":
            if in_rules or not groups:
                groups.append(([], []))
                in_rules = False
            groups[-1][0].append(value.lower())
        elif field in ("allow", "disallow") and groups:
            in_rules = True
            if value:  # an empty Disallow forbids nothing
                groups[-1][1].append((field == "allow", _compile_rule(value), len(value)))
    for name in (product, "*"):
        matching = [rules for agents, rules in groups if name in agents]
        if matching:
            return [rule for rules in matching for rule in rules]
    return []


def _is_allowed(rules: list[Rule], target: str) -> bool:
    """The longest matching pattern wins; on a tie Allow wins; no match means allowed."""
    best_length, allowed = -1, True
    for allow, pattern, length in rules:
        if pattern.match(target) and (length > best_length or (length == best_length and allow)):
            best_length, allowed = length, allow
    return allowed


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
        self._rules: dict[str, list[Rule]] = {}

    def allowed(self, url: str) -> bool:
        parsed = httpx.URL(url)
        origin = f"{parsed.scheme}://{parsed.netloc.decode()}"
        if origin not in self._rules:
            self._rules[origin] = self._read(f"{origin}/robots.txt")
        return _is_allowed(self._rules[origin], parsed.raw_path.decode())  # path plus query

    def _read(self, robots_url: str) -> list[Rule]:
        try:
            body = get_bytes(
                self._client, robots_url, max_bytes=MAX_ROBOTS_BYTES,
                sleep=self._sleep, clock=self._clock)
        except HttpStatusError:
            return []  # other 4xx: no usable robots.txt, everything allowed
        except CensusError:
            return [(False, _compile_rule("/"), 1)]  # unreachable: stay out
        if body is None:
            return []
        return parse_robots(body.decode("utf-8", errors="replace"), self._agent)
