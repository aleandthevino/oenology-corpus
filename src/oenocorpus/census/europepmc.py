"""Count open-access Europe PMC records by licence and estimate words per article."""

import time
from collections import Counter
from collections.abc import Callable

import httpx

from oenocorpus.census.http import CensusError, SourceCount, get_bytes, get_json, today_iso
from oenocorpus.licenses import normalize_license
from oenocorpus.xmlsafe import MAX_XML_BYTES, XmlError, parse_xml

API = "https://www.ebi.ac.uk/europepmc/webservices/rest"
PAGE_SIZE = 1000

ENOLOGY_QUERY = (
    '(TITLE_ABS:(winemaking OR oenology OR enology OR "wine fermentation" '
    'OR "grape must" OR "malolactic fermentation" OR "wine yeast" '
    'OR "wine stabilization" OR "wine fining")) AND OPEN_ACCESS:y'
)


def _body_words(xml_data: bytes) -> int | None:
    try:
        root = parse_xml(xml_data, MAX_XML_BYTES)
    except XmlError:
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
        try:
            xml_data = get_bytes(
                client, f"{API}/{pmcid}/fullTextXML", max_bytes=MAX_XML_BYTES,
                sleep=sleep, clock=clock)
        except CensusError as exc:
            if f"oltre {MAX_XML_BYTES} byte" not in str(exc):
                raise
            continue  # a single oversized text is left out of the sample
        n = _body_words(xml_data) if xml_data else None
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
