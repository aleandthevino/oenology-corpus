"""Fetch the full text of the listed documents from official channels, and the article page for its licence.

Channels in order: Europe PMC, then the XML declared in Crossref. A block (401/403, robots.txt) closes the
channel for good: nothing is tried to get around it.
"""

import random
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from oenocorpus.census.http import (
    CensusError,
    HttpStatusError,
    RobotsCache,
    get_bytes,
    get_json,
    today_iso,
)
from oenocorpus.collect.config import CollectionConfig
from oenocorpus.collect.doclicense import PAGE_SOURCE, LicenseDecision, decide_license, read_page_licenses
from oenocorpus.collect.jats import JatsDocument, parse_jats
from oenocorpus.collect.listing import Candidate, Listing, list_candidates
from oenocorpus.collect.relevance import Verdict, decidable_before_fetch, judge
from oenocorpus.collect.store import (
    StateLog,
    is_done,
    load_listing,
    page_path,
    raw_path,
    save_listing,
    sha256_hex,
    write_atomic,
)
from oenocorpus.licenses import is_admissible, normalize_license
from oenocorpus.xmlsafe import MAX_XML_BYTES, XmlError, parse_xml

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
MAX_PAGE_BYTES = 5 * 1024 * 1024  # the article page, read for its licence only
AGENT = "oenocorpus-collect"
PROBE_SEED = 20261212
PROGRESS_EVERY = 25

_XML_TYPES = {"application/xml", "text/xml"}
_BLOCKED = {401, 403}

NOTE_HTML_ONLY = "solo HTML dichiarato in Crossref: conversione non prevista in Fase 1"
NOTE_PDF_ONLY = "solo PDF dichiarato in Crossref: i PDF non si raccolgono"
NOTE_UNSPECIFIED = "link Crossref di tipo non dichiarato: non seguito"
NOTE_FORBIDDEN = "accesso negato (403) dal sito della rivista"
NOTE_ROBOTS = "vietato da robots.txt"
NOTE_NOT_JATS = "XML dichiarato in Crossref ma non JATS"
NOTE_NOTHING = "nessun canale ufficiale con testo completo (non in Europe PMC, nessun link in Crossref)"

Clock = Callable[[], float]
Sleep = Callable[[float], None]


@dataclass
class Attempt:
    channel: str
    url: str
    outcome: str


@dataclass
class TextResult:
    status: str  # ok, no-channel, failed
    data: bytes | None
    channel: str | None
    url: str | None
    pmcid: str | None
    note: str
    attempts: list[Attempt] = field(default_factory=list)


@dataclass
class PageResult:
    data: bytes | None
    url: str | None
    note: str


def state_path(raw_dir: Path, collection: str) -> Path:
    return raw_dir / "state" / f"{collection}.jsonl"


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# ---- the article page ----

def needs_page(channel: str | None, doc: JatsDocument) -> bool:
    """The page is read only for JATS taken from Crossref that declares no licence: no `license` element,
    or only elements with neither a URL nor text."""
    return channel == "crossref-xml" and not _declares_license(doc)


def _declares_license(doc: JatsDocument) -> bool:
    return any(raw.strip() for raw in doc.license_raws)


def fetch_page(client: httpx.Client, cand: Candidate, robots: RobotsCache, *,
               sleep: Sleep = time.sleep, clock: Clock = time.monotonic) -> PageResult:
    url = cand.page_url
    if not url:
        return PageResult(None, None, "nessun URL della pagina nei metadati Crossref")
    if not robots.allowed(url):
        return PageResult(None, url, "vietata da robots.txt")
    try:
        data = get_bytes(client, url, max_bytes=MAX_PAGE_BYTES, sleep=sleep, clock=clock)
    except HttpStatusError as exc:
        if exc.status in _BLOCKED:
            return PageResult(None, url, f"accesso negato ({exc.status})")
        return PageResult(None, url, f"pagina non letta (HTTP {exc.status})")
    if data is None:
        return PageResult(None, url, "pagina assente (404)")
    return PageResult(data, url, "letta")


def license_for_event(cand: Candidate, event: dict, doc: JatsDocument, page: bytes | None) -> LicenseDecision:
    """The licence of a downloaded document: JATS first, the article page only when the JATS has no `license`."""
    channel = event["channel"]
    jats_source = f"JATS da {channel} ({event['url']})"
    if _declares_license(doc):
        declared = [raw for raw in doc.license_raws if raw.strip()]
        return decide_license(cand.api_license_raw, cand.api_license_source, declared, jats_source)
    if needs_page(channel, doc):
        page_url = event.get("page_url") or cand.page_url
        unread = "" if page is not None else ": " + (event.get("page_note") or "non letta")
        return decide_license(
            cand.api_license_raw, cand.api_license_source,
            read_page_licenses(page) if page is not None else [],
            f"{PAGE_SOURCE} ({page_url}){unread}")
    return decide_license(cand.api_license_raw, cand.api_license_source, [], jats_source)


# ---- the full text ----

def _epmc_pmcid(client: httpx.Client, cand: Candidate, attempts: list[Attempt], sleep: Sleep, clock: Clock
                ) -> str | None:
    if cand.pmcid:
        return cand.pmcid
    if not cand.doi:
        return None
    url = f"{EPMC}/search"
    if cand.epmc_checked:  # the listing already searched Europe PMC once for the whole journal
        attempts.append(Attempt("europepmc", url, "non in Europe PMC (elenco per ISSN)"))
        return None
    data = get_json(client, url, {"query": f'DOI:"{cand.doi}"', "format": "json", "resultType": "lite"},
                    sleep=sleep, clock=clock)
    for record in (data.get("resultList") or {}).get("result") or []:
        if record.get("pmcid") and record.get("inEPMC") == "Y":
            return record["pmcid"]
    attempts.append(Attempt("europepmc", url, "non in Europe PMC"))
    return None


def _try_europepmc(client, cand, attempts, sleep, clock) -> tuple[bytes | None, str | None, str | None]:
    """(data, pmcid, url); data is None when Europe PMC has no full text or closes the channel."""
    pmcid = _epmc_pmcid(client, cand, attempts, sleep, clock)
    if not pmcid:
        return None, None, None
    url = f"{EPMC}/{pmcid}/fullTextXML"
    try:
        data = get_bytes(client, url, max_bytes=MAX_XML_BYTES, sleep=sleep, clock=clock)
    except HttpStatusError as exc:
        if exc.status not in _BLOCKED:
            raise
        attempts.append(Attempt("europepmc", url, str(exc.status)))
        return None, pmcid, url
    attempts.append(Attempt("europepmc", url, "404" if data is None else "200"))
    return data, pmcid, url


def _kind(content_type: str | None) -> str:
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind in _XML_TYPES:
        return "xml"
    if kind in ("text/html", "application/xhtml+xml"):
        return "html"
    if kind == "application/pdf":
        return "pdf"
    return "other"


def _looks_like_html(body: bytes) -> bool:
    """A page answered where XML was declared: it opens with a doctype or an html element."""
    head = body[:512].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return head.startswith((b"<!doctype html", b"<html"))


def fetch_text(client: httpx.Client, cand: Candidate, robots: RobotsCache, *,
               sleep: Sleep = time.sleep, clock: Clock = time.monotonic) -> TextResult:
    attempts: list[Attempt] = []
    pmcid = cand.pmcid
    try:
        data, found, url = _try_europepmc(client, cand, attempts, sleep, clock)
        pmcid = found or pmcid
        if data is not None:
            return TextResult("ok", data, "europepmc", url, pmcid, "", attempts)

        reasons: list[str] = []

        def add(reason: str) -> None:
            if reason not in reasons:
                reasons.append(reason)

        for link in cand.links:
            link_url = link.get("url")
            kind = _kind(link.get("content_type"))
            if not link_url:
                continue
            if kind == "html":
                add(NOTE_HTML_ONLY)
            elif kind == "pdf":
                add(NOTE_PDF_ONLY)
            elif kind == "other":
                add(NOTE_UNSPECIFIED)
            else:
                if not robots.allowed(link_url):
                    attempts.append(Attempt("crossref-xml", link_url, "robots: vietato"))
                    add(NOTE_ROBOTS)
                    continue
                try:
                    body = get_bytes(client, link_url, max_bytes=MAX_XML_BYTES, sleep=sleep, clock=clock)
                except HttpStatusError as exc:
                    if exc.status not in _BLOCKED:
                        raise
                    attempts.append(Attempt("crossref-xml", link_url, "403: non si aggira"))
                    add(NOTE_FORBIDDEN)
                    continue
                if body is None:
                    attempts.append(Attempt("crossref-xml", link_url, "404"))
                    continue
                if _looks_like_html(body):
                    attempts.append(Attempt("crossref-xml", link_url, "non JATS (HTML)"))
                    add(NOTE_NOT_JATS)
                    continue
                try:
                    root = parse_xml(body, MAX_XML_BYTES)
                except XmlError as exc:
                    attempts.append(Attempt("crossref-xml", link_url, "XML illeggibile"))
                    return TextResult("failed", None, None, None, pmcid, f"XML illeggibile: {exc}", attempts)
                if _local(root.tag) != "article":
                    attempts.append(Attempt("crossref-xml", link_url, "non JATS"))
                    add(NOTE_NOT_JATS)
                    continue
                attempts.append(Attempt("crossref-xml", link_url, "200"))
                return TextResult("ok", body, "crossref-xml", link_url, pmcid, "", attempts)
        return TextResult("no-channel", None, None, None, pmcid, "; ".join(reasons) or NOTE_NOTHING, attempts)
    except CensusError as exc:
        attempts.append(Attempt("rete", "", str(exc)))
        return TextResult("failed", None, None, None, pmcid, str(exc), attempts)


# ---- one document ----

def pre_exclusion(cfg: CollectionConfig, cand: Candidate, terms: Sequence[str]) -> Verdict | None:
    """The verdict that excludes a document before it is downloaded, if the metadata is enough to decide."""
    verdict = judge(
        cfg, title=cand.title, abstract=cand.abstract, keywords=[], language=cand.language,
        is_preprint=cand.is_preprint, work_type=cand.work_type, terms=terms)
    if verdict.keep:
        return None
    if verdict.code in ("preprint", "notice", "type"):
        return verdict
    if verdict.code == "relevance" and decidable_before_fetch(cfg, cand.abstract):
        return verdict
    return None


def _event(cand: Candidate, status: str, today: str, **extra) -> dict:
    return {
        "source_id": cand.source_id, "collection": cand.collection, "doi": cand.doi, "pmcid": cand.pmcid,
        "status": status, "channel": None, "url": None, "note": "", "attempts": [],
        "retrieved": today, "sha256": None, "page_url": None, "page_sha256": None, "page_note": None,
        **extra,
    }


def process_candidate(client: httpx.Client, cfg: CollectionConfig, cand: Candidate, raw_dir: Path,
                      state, robots: RobotsCache, *, today: str,
                      sleep: Sleep = time.sleep, clock: Clock = time.monotonic) -> dict:
    event = _process(client, cand, raw_dir, robots, today, sleep, clock)
    state.append(event)
    return event


def _process(client, cand, raw_dir, robots, today, sleep, clock) -> dict:
    if cand.api_license_raw and not is_admissible(normalize_license(cand.api_license_raw)):
        return _event(cand, "skipped-license", today,
                      note=f"licenza dichiarata da {cand.api_license_source}: {cand.api_license_raw}")
    text = fetch_text(client, cand, robots, sleep=sleep, clock=clock)
    common = {"channel": text.channel, "url": text.url, "note": text.note, "pmcid": text.pmcid,
              "attempts": [vars(a) for a in text.attempts]}
    if text.status != "ok":
        return _event(cand, text.status, today, **common)
    try:
        doc = parse_jats(text.data)
    except XmlError as exc:
        return _event(cand, "failed", today, **{**common, "note": f"XML illeggibile: {exc}"})
    write_atomic(raw_path(raw_dir, cand.source_id), text.data)
    extra = {**common, "sha256": sha256_hex(text.data)}
    if needs_page(text.channel, doc):
        try:
            page = fetch_page(client, cand, robots, sleep=sleep, clock=clock)
        except CensusError as exc:
            return _event(cand, "failed", today, **{**extra, "note": f"pagina dell'articolo: {exc}"})
        extra.update(page_url=page.url, page_note=page.note)
        if page.data is not None:
            write_atomic(page_path(raw_dir, cand.source_id), page.data)
            extra["page_sha256"] = sha256_hex(page.data)
    return _event(cand, "ok", today, **extra)


# ---- a collection ----

def _page_never_tried(event: dict | None, raw_dir: Path) -> bool:
    """An `ok` crossref-xml event whose JATS declares no licence, from before the page was read for it:
    the page was never attempted, so the document is worked again."""
    if not event or event.get("status") != "ok" or event.get("channel") != "crossref-xml":
        return False
    if event.get("page_note"):
        return False
    path = raw_path(raw_dir, event["source_id"])
    try:
        data = path.read_bytes()
        if sha256_hex(data) != event.get("sha256"):
            return False
        return needs_page("crossref-xml", parse_jats(data))
    except (OSError, XmlError):
        return False


def _listing(client, cfg, raw_dir, today, relist, sleep, clock) -> Listing:
    listing = None if relist else load_listing(raw_dir, cfg.collection)
    if listing is None:
        listing = list_candidates(client, cfg, retrieved=today, sleep=sleep, clock=clock)
        save_listing(raw_dir, listing)
    return listing


def fetch_collection(client: httpx.Client, cfg: CollectionConfig, raw_dir: Path, terms: Sequence[str], *,
                     limit: int | None = None, retry_failed: bool = False, retry_no_channel: bool = False,
                     relist: bool = False, today: str | None = None,
                     progress: Callable[[Counter], None] | None = None, agent: str = AGENT,
                     sleep: Sleep = time.sleep, clock: Clock = time.monotonic) -> Counter:
    today = today or today_iso()
    listing = _listing(client, cfg, raw_dir, today, relist, sleep, clock)
    state = StateLog(state_path(raw_dir, cfg.collection))
    latest = state.latest()
    robots = RobotsCache(client, agent, sleep=sleep, clock=clock)
    counts: Counter = Counter()
    worked = 0
    for cand in sorted(listing.candidates, key=lambda c: c.source_id):
        if pre_exclusion(cfg, cand, terms):
            counts["skipped-excluded"] += 1
            continue
        last = latest.get(cand.source_id)
        status = (last or {}).get("status")
        if (is_done(last, raw_dir) and not (retry_no_channel and status == "no-channel")
                and not _page_never_tried(last, raw_dir)):
            counts["skipped-done"] += 1
            continue
        if status == "failed" and not retry_failed:
            counts["skipped-failed"] += 1
            continue
        if limit is not None and worked >= limit:
            break
        event = process_candidate(client, cfg, cand, raw_dir, state, robots, today=today,
                                  sleep=sleep, clock=clock)
        latest[cand.source_id] = event
        counts[event["status"]] += 1
        worked += 1
        if progress and worked % PROGRESS_EVERY == 0:
            progress(counts)
    return counts


# ---- the probe ----

def select_probe(listing: Listing, cfg: CollectionConfig, terms: Sequence[str], n: int = 5,
                 seed: int = PROBE_SEED) -> list[Candidate]:
    pool = sorted((c for c in listing.candidates if pre_exclusion(cfg, c, terms) is None),
                  key=lambda c: c.source_id)
    return random.Random(seed).sample(pool, min(n, len(pool)))


def _probe_row(cand: Candidate, event: dict, raw_dir: Path) -> dict:
    row = {
        "source_id": cand.source_id, "doi": cand.doi, "pmcid": event.get("pmcid"),
        "status": event["status"], "channel": event["channel"], "url": event["url"], "note": event["note"],
        "attempts": event["attempts"], "page_url": event["page_url"], "page_note": event["page_note"],
        "api_license": normalize_license(cand.api_license_raw) if cand.api_license_raw else None,
        "document_license": None, "license_chosen": None, "license_evidence": None,
        "has_body": None, "sections": None, "words": None,
    }
    if event["status"] != "ok":
        return row
    doc = parse_jats(raw_path(raw_dir, cand.source_id).read_bytes())
    page = page_path(raw_dir, cand.source_id).read_bytes() if event.get("page_sha256") else None
    decision = license_for_event(cand, event, doc, page)
    row.update(
        document_license=decision.mismatch["document_license"] if decision.mismatch else decision.license,
        license_chosen=decision.license, license_evidence=decision.evidence,
        has_body=doc.has_body, sections=len(doc.sections),
        words=sum(len(s["text"].split()) for s in doc.sections))
    return row


def probe_collection(client: httpx.Client, cfg: CollectionConfig, raw_dir: Path, terms: Sequence[str], *,
                     n: int = 5, seed: int = PROBE_SEED, today: str | None = None, agent: str = AGENT,
                     sleep: Sleep = time.sleep, clock: Clock = time.monotonic) -> dict:
    """Fetch a few documents for real, whether or not already done. Its events go to a state file of
    their own, so the probe never marks a document as collected."""
    today = today or today_iso()
    listing = _listing(client, cfg, raw_dir, today, False, sleep, clock)
    state = StateLog(raw_dir / "state" / f"{cfg.collection}.probe.jsonl")
    robots = RobotsCache(client, agent, sleep=sleep, clock=clock)
    rows = []
    for cand in select_probe(listing, cfg, terms, n, seed):
        event = process_candidate(client, cfg, cand, raw_dir, state, robots, today=today,
                                  sleep=sleep, clock=clock)
        rows.append(_probe_row(cand, event, raw_dir))
    return {
        "collection": cfg.collection, "date": today, "seed": seed, "n": n, "listed": len(listing.candidates),
        "documents": rows, "summary": dict(Counter(r["status"] for r in rows)),
    }
