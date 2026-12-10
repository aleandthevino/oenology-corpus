"""Count open-access Europe PMC records by licence and estimate words per article."""

import time
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable

import httpx

from oenocorpus.census.http import CensusError, SourceCount, get_json, get_text, today_iso
from oenocorpus.licenses import normalize_license

API = "https://www.ebi.ac.uk/europepmc/webservices/rest"
PAGE_SIZE = 1000

ENOLOGY_QUERY = (
    '(TITLE_ABS:(winemaking OR oenology OR enology OR "wine fermentation" '
    'OR "grape must" OR "malolactic fermentation" OR "wine yeast" '
    'OR "wine stabilization" OR "wine fining")) AND OPEN_ACCESS:y'
)


def _body_words(xml_text: str) -> int | None:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    body = root.find(".//body")
    if body is None:
        return None
    return len(" ".join(body.itertext()).split())


def count_query(
    client: httpx.Client,
    source_id: str,
    label: str,
    query: str,
    sample_size: int = 30,
    *,
    retrieved: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> SourceCount:
    params: dict = {
        "query": query,
        "format": "json",
        "resultType": "core",
        "pageSize": PAGE_SIZE,
        "cursorMark": "*",
    }
    counts: Counter[str] = Counter()
    pmcids: list[str] = []
    total = 0
    expected: int | None = None
    while True:
        data = get_json(client, f"{API}/search", params, sleep=sleep, clock=clock)
        if expected is None:
            expected = data.get("hitCount")
        records = (data.get("resultList") or {}).get("result") or []
        if not records:
            break
        for record in records:
            counts[normalize_license(record.get("license"))] += 1
            if record.get("pmcid") and len(pmcids) < sample_size:
                pmcids.append(record["pmcid"])
        total += len(records)
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == params["cursorMark"]:
            break
        params = {**params, "cursorMark": next_cursor}

    if total != expected:
        raise CensusError(f"{source_id}: collected {total} records, server declares {expected}")

    words: list[int] = []
    for pmcid in pmcids:
        xml_text = get_text(client, f"{API}/{pmcid}/fullTextXML", sleep=sleep, clock=clock)
        n = _body_words(xml_text) if xml_text else None
        if n is not None:
            words.append(n)

    return SourceCount(
        source_id=source_id,
        label=label,
        query=query,
        retrieved=retrieved or today_iso(),
        total=total,
        by_license=dict(counts),
        words_sampled=round(sum(words) / len(words)) if words else None,
        sample_size=len(words),
    )
