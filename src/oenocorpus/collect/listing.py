"""List the documents of a collection from Crossref or Europe PMC, as metadata only."""

import html
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import httpx

from oenocorpus.census import crossref
from oenocorpus.census.crossref import check_journal_title, license_url
from oenocorpus.census.europepmc import API as EUROPEPMC_API
from oenocorpus.census.http import CensusError, get_json, today_iso
from oenocorpus.collect.config import CollectionConfig
from oenocorpus.validate import normalize_doi

PAGE_SIZE = 1000
CROSSREF_SELECT = "DOI,title,abstract,author,issued,license,link,type,container-title,resource"
LANGUAGES = {
    "eng": "en", "fre": "fr", "fra": "fr", "spa": "es", "ita": "it", "ger": "de", "deu": "de", "por": "pt",
}

_TAG = re.compile(r"<[^>]*>")
_SPACES = re.compile(r"\s+")


def strip_markup(text: str | None) -> str:
    """Text without tags (JATS included), with runs of whitespace reduced to one space."""
    if not text:
        return ""
    return _SPACES.sub(" ", html.unescape(_TAG.sub("", text))).strip()


@dataclass
class Candidate:
    collection: str
    source_id: str
    doi: str | None
    pmcid: str | None
    title: str
    abstract: str
    year: int | None
    authors: list[str]
    venue: str
    language: str | None
    api_license_raw: str | None
    api_license_source: str
    links: list[dict]
    work_type: str
    is_preprint: bool
    page_url: str | None = None
    epmc_checked: bool = False  # True: the pmcid (or its absence) comes from one Europe PMC search per ISSN

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Candidate":
        return cls(**d)  # a dict saved before page_url / epmc_checked existed falls back to the defaults


@dataclass
class Listing:
    collection: str
    query: str
    retrieved: str
    candidates: list[Candidate] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "collection": self.collection,
            "query": self.query,
            "retrieved": self.retrieved,
            "candidates": [c.to_dict() for c in self.candidates],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Listing":
        return cls(
            collection=d["collection"],
            query=d["query"],
            retrieved=d["retrieved"],
            candidates=[Candidate.from_dict(c) for c in d["candidates"]],
        )


def _year(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


def _crossref_authors(item: dict) -> list[str]:
    names = []
    for author in item.get("author") or []:
        if author.get("name"):
            names.append(author["name"])
        elif author.get("family"):
            names.append(" ".join(x for x in (author.get("given"), author["family"]) if x))
    return names


def _crossref_candidate(collection: str, item: dict) -> Candidate:
    doi = item["DOI"]
    if "type" not in item:
        raise CensusError(f"{collection}: Crossref record {doi} has no type")
    parts = (item.get("issued") or {}).get("date-parts") or [[]]
    return Candidate(
        collection=collection,
        source_id=normalize_doi(doi),
        doi=doi,
        pmcid=None,
        title=strip_markup((item.get("title") or [""])[0]),
        abstract=strip_markup(item.get("abstract")),
        year=_year((parts[0] or [None])[0]),
        authors=_crossref_authors(item),
        venue=(item.get("container-title") or [""])[0],
        language=item.get("language"),
        api_license_raw=license_url(item),
        api_license_source="Crossref",
        links=[
            {
                "url": link.get("URL"),
                "content_type": link.get("content-type"),
                "intended_application": link.get("intended-application"),
            }
            for link in item.get("link") or []
        ],
        work_type=item["type"],
        is_preprint=False,
        page_url=((item.get("resource") or {}).get("primary") or {}).get("URL"),
    )


def list_crossref(
    client: httpx.Client,
    cfg: CollectionConfig,
    *,
    retrieved: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Listing:
    issn = cfg.issn
    check_journal_title(client, issn, cfg.expected_title, sleep=sleep, clock=clock)
    params: dict = {"rows": PAGE_SIZE, "cursor": "*", "select": CROSSREF_SELECT}
    candidates: list[Candidate] = []
    expected: int | None = None
    while True:
        data = get_json(client, f"{crossref.API}/journals/{issn}/works", params, sleep=sleep, clock=clock)
        message = data.get("message") or {}
        if expected is None:
            expected = message.get("total-results")
        items = message.get("items") or []
        if not items:
            break
        candidates.extend(_crossref_candidate(cfg.collection, item) for item in items)
        cursor = message.get("next-cursor")
        if not cursor:
            break
        params = {**params, "cursor": cursor}
    if len(candidates) != expected:
        raise CensusError(f"ISSN {issn}: collected {len(candidates)} records, server declares {expected}")
    pmcids = epmc_pmcids_by_issn(client, issn, sleep=sleep, clock=clock)
    for cand in candidates:
        cand.epmc_checked = True
        cand.pmcid = pmcids.get(normalize_doi(cand.doi)) if cand.doi else None
    return Listing(cfg.collection, f"issn:{issn}", retrieved or today_iso(), candidates)


def epmc_pmcids_by_issn(
    client: httpx.Client,
    issn: str,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, str]:
    """`{normalized DOI: PMCID}` of the journal's records that Europe PMC holds in full text, in one search."""
    params: dict = {
        "query": f'ISSN:"{issn}" AND IN_EPMC:y',
        "format": "json",
        "resultType": "lite",
        "pageSize": PAGE_SIZE,
        "cursorMark": "*",
    }
    found: dict[str, str] = {}
    collected = 0
    expected: int | None = None
    while True:
        data = get_json(client, f"{EUROPEPMC_API}/search", params, sleep=sleep, clock=clock)
        if expected is None:
            expected = data.get("hitCount")
        records = (data.get("resultList") or {}).get("result") or []
        if not records:
            break
        collected += len(records)
        for record in records:
            if record.get("doi") and record.get("pmcid"):
                found[normalize_doi(record["doi"])] = record["pmcid"]
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == params["cursorMark"]:
            break
        params = {**params, "cursorMark": next_cursor}
    if collected != expected:
        raise CensusError(f"ISSN {issn}: Europe PMC collected {collected} records, server declares {expected}")
    return found


def _europepmc_source_id(record: dict) -> str:
    if record.get("doi"):
        return normalize_doi(record["doi"])
    if record.get("pmcid"):
        return record["pmcid"].lower()
    return f"{record.get('source', '')}-{record.get('id', '')}".lower()


def _europepmc_candidate(collection: str, record: dict) -> Candidate:
    language = record.get("language")
    pub_types = (record.get("pubTypeList") or {}).get("pubType") or []
    if isinstance(pub_types, str):
        pub_types = [pub_types]
    authors = (record.get("authorList") or {}).get("author") or []
    return Candidate(
        collection=collection,
        source_id=_europepmc_source_id(record),
        doi=record.get("doi"),
        pmcid=record.get("pmcid"),
        title=strip_markup(record.get("title")),
        abstract=strip_markup(record.get("abstractText")),
        year=_year(record.get("pubYear")),
        authors=[a["fullName"] for a in authors if a.get("fullName")],
        venue=((record.get("journalInfo") or {}).get("journal") or {}).get("title") or "",
        language=LANGUAGES.get(language, language) if language else None,
        api_license_raw=record.get("license"),
        api_license_source="Europe PMC",
        links=[],
        work_type="; ".join(pub_types),
        is_preprint=record.get("source") == "PPR",
    )


def list_europepmc(
    client: httpx.Client,
    cfg: CollectionConfig,
    *,
    retrieved: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Listing:
    params: dict = {
        "query": cfg.query,
        "format": "json",
        "resultType": "core",
        "pageSize": PAGE_SIZE,
        "cursorMark": "*",
    }
    candidates: list[Candidate] = []
    expected: int | None = None
    while True:
        data = get_json(client, f"{EUROPEPMC_API}/search", params, sleep=sleep, clock=clock)
        if expected is None:
            expected = data.get("hitCount")
        records = (data.get("resultList") or {}).get("result") or []
        if not records:
            break
        candidates.extend(_europepmc_candidate(cfg.collection, record) for record in records)
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == params["cursorMark"]:
            break
        params = {**params, "cursorMark": next_cursor}
    if len(candidates) != expected:
        raise CensusError(
            f"{cfg.collection}: collected {len(candidates)} records, server declares {expected}")
    return Listing(cfg.collection, cfg.query, retrieved or today_iso(), candidates)


def list_candidates(client: httpx.Client, cfg: CollectionConfig, **kw) -> Listing:
    if cfg.via == "crossref":
        return list_crossref(client, cfg, **kw)
    return list_europepmc(client, cfg, **kw)
