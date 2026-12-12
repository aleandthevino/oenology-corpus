"""Count the works of a journal by licence through the Crossref REST API."""

import time
from collections import Counter
from collections.abc import Callable

import httpx

from oenocorpus.census.http import CensusError, SourceCount, get_json, today_iso
from oenocorpus.licenses import normalize_license

API = "https://api.crossref.org"
ROWS = 1000


def license_url(item: dict) -> str | None:
    """URL of the version-of-record licence, else of the first one; None when the item declares none."""
    licenses = item.get("license") or []
    if not licenses:
        return None
    chosen = next((x for x in licenses if x.get("content-version") == "vor"), licenses[0])
    return chosen.get("URL")


def _license_of(item: dict) -> str:
    if not item.get("license"):
        return "unknown"
    return normalize_license(license_url(item))


def check_journal_title(
    client: httpx.Client,
    issn: str,
    expected_title: str,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> str:
    """The title Crossref holds for the ISSN; CensusError if it does not contain `expected_title`."""
    journal = get_json(client, f"{API}/journals/{issn}", {}, sleep=sleep, clock=clock)
    found = (journal.get("message") or {}).get("title") or ""
    if expected_title.lower() not in found.lower():
        raise CensusError(f"ISSN {issn}: expected title {expected_title!r}, found {found!r}")
    return found


def count_journal(
    client: httpx.Client,
    issn: str,
    expected_title: str,
    from_year: int | None = None,
    *,
    retrieved: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> SourceCount:
    found = check_journal_title(client, issn, expected_title, sleep=sleep, clock=clock)

    params: dict = {"rows": ROWS, "cursor": "*", "select": "DOI,license,title,issued"}
    if from_year is not None:
        params["filter"] = f"from-issued-date:{from_year}"
    counts: Counter[str] = Counter()
    total = 0
    expected: int | None = None
    while True:
        data = get_json(client, f"{API}/journals/{issn}/works", params, sleep=sleep, clock=clock)
        message = data.get("message") or {}
        if expected is None:
            expected = message.get("total-results")
        items = message.get("items") or []
        if not items:
            break
        for item in items:
            counts[_license_of(item)] += 1
        total += len(items)
        cursor = message.get("next-cursor")
        if not cursor:
            break
        params = {**params, "cursor": cursor}

    if total != expected:
        raise CensusError(f"ISSN {issn}: collected {total} records, server declares {expected}")

    query = f"issn:{issn}" + (f" from-issued-date:{from_year}" if from_year else "")
    return SourceCount(
        source_id=issn,
        label=found,
        query=query,
        retrieved=retrieved or today_iso(),
        total=total,
        by_license=dict(counts),
        words_sampled=None,
        sample_size=0,
    )
