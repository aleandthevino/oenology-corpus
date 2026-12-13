"""Build the versioned data (registry, corpus, excluded, licence mismatches) from what `raw/` holds.

No network: everything comes from the listings, the state logs and the raw files that `fetch` left behind.
Nothing is written until the whole build has been worked out; the final check is `validate_repo`.
"""

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from oenocorpus.collect.config import CollectionConfig
from oenocorpus.collect.fetch import license_for_event, pre_exclusion, state_path
from oenocorpus.collect.jats import JatsDocument, parse_jats
from oenocorpus.collect.listing import Candidate, strip_markup
from oenocorpus.collect.relevance import Verdict, judge
from oenocorpus.collect.shards import write_shards
from oenocorpus.collect.store import StateLog, load_listing, page_path, raw_path, sha256_hex, write_atomic
from oenocorpus.licenses import is_admissible, normalize_license
from oenocorpus.validate import MAX_BYTES, normalize_doi, validate_repo
from oenocorpus.xmlsafe import XmlError

REGISTRY = "sources/registry.jsonl"
EXCLUDED = "sources/excluded.jsonl"
MISMATCHES = "sources/license-mismatches.jsonl"
LISTINGS = "sources/listings.json"
HELD = "sources/held.json"
DROPPED = "sources/dropped.json"

NOTE_NO_BODY = "il JATS non contiene il corpo dell'articolo"
NOTE_OVERSIZED = "record del corpus oltre 50 MB"
NO_TITLE = "(senza titolo)"
MAX_SHOWN_ERRORS = 20

# registry fields in the order they are written; the ones without a value are left out
_FIELDS = ("source_id", "title", "authors", "year", "venue", "language", "doi", "url", "kind", "license",
           "license_evidence", "in_corpus", "retrieved", "sha256", "collection", "pmcid", "text_status",
           "text_note")


class BuildError(Exception):
    """The raw data and the versioned data cannot be reconciled; nothing has been (or, after the final check,
    everything has been) written."""


@dataclass
class _Collection:
    cfg: CollectionConfig
    rows: dict[str, dict] = field(default_factory=dict)  # registry rows by source_id
    documents: dict[str, dict] = field(default_factory=dict)  # corpus records by source_id
    excluded: list[dict] = field(default_factory=list)
    mismatches: list[dict] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    query: str = ""
    retrieved: str = ""
    listed: int = 0
    held: str | None = None


# ---- reading what is already there ----

def _read_map(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BuildError(f"{path.name}: JSON non valido: {exc}") from exc
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise BuildError(f"{path.name}: atteso un oggetto {{chiave: motivo}}")
    return data


def _read_registry(root: Path) -> tuple[list[str], dict[str, int]]:
    """The lines written by hand (without `collection`), and how many rows each collection has."""
    path = root / REGISTRY
    manual: list[str] = []
    per_collection: Counter = Counter()
    if not path.exists():
        return manual, dict(per_collection)
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise BuildError(f"{REGISTRY}:{number}: riga JSON non valida: {exc}") from exc
        if isinstance(record, dict) and record.get("collection"):
            per_collection[record["collection"]] += 1
        else:
            manual.append(line.rstrip())
    return manual, dict(per_collection)


def _manual_keys(lines: list[str]) -> dict[str, str]:
    keys: dict[str, str] = {}
    for line in lines:
        record = json.loads(line)
        if not isinstance(record, dict):
            continue
        sid = str(record.get("source_id"))
        if isinstance(record.get("doi"), str) and record["doi"].strip():
            keys.setdefault("doi:" + normalize_doi(record["doi"]), sid)
        if isinstance(record.get("pmcid"), str):
            keys.setdefault("pmcid:" + record["pmcid"], sid)
    return keys


def _read_checked(path: Path, sha256: str | None, message: str) -> bytes:
    if not path.is_file():
        raise BuildError(f"{message}: {path.name}")
    data = path.read_bytes()
    if sha256_hex(data) != sha256:
        raise BuildError(f"{message}: {path.name}")
    return data


# ---- one candidate ----

def _keys(cand: Candidate, event: dict | None) -> list[str]:
    keys = []
    if cand.doi:
        keys.append("doi:" + normalize_doi(cand.doi))
    for pmcid in sorted({cand.pmcid, (event or {}).get("pmcid")} - {None, ""}):
        keys.append(f"pmcid:{pmcid}")
    return keys


def _url(cand: Candidate, doi: str | None, pmcid: str | None) -> str:
    if doi:
        return f"https://doi.org/{doi}"
    if pmcid:
        return f"https://europepmc.org/article/PMC/{pmcid}"
    source, _, identifier = cand.source_id.partition("-")  # an Europe PMC record known by its own id only
    return f"https://europepmc.org/article/{source.upper()}/{identifier}"


def _api_license(cand: Candidate) -> tuple[str, str | None]:
    if not cand.api_license_raw:
        return "unknown", None
    return normalize_license(cand.api_license_raw), f"{cand.api_license_source}: {cand.api_license_raw}"


def _kind(cand: Candidate, doc: JatsDocument | None) -> str:
    if (doc and doc.article_type == "review-article") or "review" in cand.work_type.lower():
        return "review"
    return "paper"


_TAG = re.compile(r"</?[A-Za-z][^>]*>")


def _title(cand: Candidate, doc: JatsDocument | None) -> str:
    """The listing's title (the official register), the JATS one only when the listing has none."""
    title = cand.title
    if _TAG.search(title):  # listings strip markup already; this covers a candidate built by other means
        title = strip_markup(title)
    return title or (doc.title if doc else "") or NO_TITLE


def _row(cfg:CollectionConfig, cand: Candidate, event: dict, doc: JatsDocument | None, **fields) -> dict:
    doi = normalize_doi(cand.doi) if cand.doi else None
    pmcid = cand.pmcid or event.get("pmcid") or None
    row = {
        "source_id": cand.source_id,
        "title": _title(cand, doc),
        "authors": cand.authors,
        "year": cand.year,
        "venue": cand.venue,
        "language": (doc.language if doc else None) or cand.language or "und",
        "doi": doi,
        "url": _url(cand, doi, pmcid),
        "kind": _kind(cand, doc),
        "in_corpus": False,
        "collection": cfg.collection,
        "pmcid": pmcid,
        **fields,
    }
    return {key: row[key] for key in _FIELDS if row.get(key) not in (None, "", [])}


def _judge_with_text(cfg: CollectionConfig, cand: Candidate, doc: JatsDocument, terms: Sequence[str]) -> Verdict:
    """Title, abstract and language come from the listing (the official register); the JATS adds what it has."""
    abstract = " ".join(dict.fromkeys(a for a in (cand.abstract, doc.abstract) if a))
    return judge(
        cfg, title=cand.title or doc.title, abstract=abstract, keywords=doc.keywords,
        language=cand.language or doc.language, is_preprint=cand.is_preprint, work_type=cand.work_type,
        terms=terms)


def _row_without_text(cfg: CollectionConfig, cand: Candidate, event: dict) -> dict:
    status = event["status"]
    lic, evidence = _api_license(cand)
    if status == "skipped-license":
        return _row(cfg, cand, event, None, license=lic, license_evidence=evidence, text_status="license",
                    text_note=f"licenza dichiarata dall'API: {lic}; testo non scaricato")
    return _row(cfg, cand, event, None, license=lic, license_evidence=evidence, text_status=status,
                text_note=event.get("note") or "nessuna nota nello stato della raccolta")


def _row_with_text(col: _Collection, cand: Candidate, event: dict, doc: JatsDocument, page: bytes | None,
                   dropped: dict[str, str]) -> dict:
    decision = license_for_event(cand, event, doc, page)
    if decision.mismatch:
        col.mismatches.append({"collection": col.cfg.collection, "source_id": cand.source_id, **decision.mismatch})
    fields = {"license": decision.license, "license_evidence": decision.evidence}
    if not doc.has_body:
        return _row(col.cfg, cand, event, doc, **fields, text_status="no-body", text_note=NOTE_NO_BODY)
    if not is_admissible(decision.license):
        return _row(col.cfg, cand, event, doc, **fields, text_status="license",
                    text_note=f"licenza del documento: {decision.license}")
    if cand.source_id in dropped:
        return _row(col.cfg, cand, event, doc, **fields, text_status="failed", text_note=dropped[cand.source_id])
    row = _row(col.cfg, cand, event, doc, **fields, text_status="collected", in_corpus=True,
               retrieved=event["retrieved"], sha256=event["sha256"])
    col.documents[cand.source_id] = {
        "source_id": cand.source_id, "title": row["title"], "license": decision.license,
        "sections": doc.sections, "tables": doc.tables, "language": row["language"]}
    return row


def _work_on(col: _Collection, cand: Candidate, event: dict | None, raw_dir: Path, terms: Sequence[str],
             dropped: dict[str, str]) -> dict | None:
    """The registry row of a candidate, or None when it is excluded or not attempted yet."""
    doc: JatsDocument | None = None
    page: bytes | None = None
    status = event["status"] if event else None
    if status not in (None, "ok", "skipped-license", "no-channel", "failed"):
        raise BuildError(f"{cand.source_id}: stato sconosciuto {status!r} in {col.cfg.collection}")
    if status == "ok":
        data = _read_checked(raw_path(raw_dir, cand.source_id), event.get("sha256"),
                             "file grezzo mancante o cambiato: rieseguire fetch")
        if event.get("page_sha256"):
            page = _read_checked(page_path(raw_dir, cand.source_id), event["page_sha256"],
                                 "pagina dell'articolo mancante o cambiata: rieseguire fetch")
        try:
            doc = parse_jats(data)
        except XmlError as exc:
            raise BuildError(f"{cand.source_id}: file grezzo illeggibile ({exc}): rieseguire fetch") from exc
        verdict = _judge_with_text(col.cfg, cand, doc, terms)
        verdict = None if verdict.keep else verdict
    else:
        verdict = pre_exclusion(col.cfg, cand, terms)
    if verdict:
        col.excluded.append({"source_id": cand.source_id, "collection": col.cfg.collection, "code": verdict.code,
                             "reason": verdict.reason, "matched": list(verdict.matched)})
        col.counts[f"excluded-{verdict.code}"] += 1
        return None
    if event is None:
        col.counts["not-attempted"] += 1
        return None
    if doc is not None:
        return _row_with_text(col, cand, event, doc, page, dropped)
    return _row_without_text(col.cfg, cand, event)


def _collect(col: _Collection, listing_candidates: list[Candidate], events: dict[str, dict], raw_dir: Path,
             terms: Sequence[str], dropped: dict[str, str], seen: dict[str, str], manual: dict[str, str]) -> None:
    for cand in sorted(listing_candidates, key=lambda c: c.source_id):
        event = events.get(cand.source_id)
        keys = _keys(cand, event)
        owner = next((seen[k] for k in keys if k in seen), None)
        if owner:
            col.excluded.append({
                "source_id": cand.source_id, "collection": col.cfg.collection, "code": "duplicate",
                "reason": f"stesso documento di {owner}, già nel registro", "matched": [], "duplicate_of": owner})
            col.counts["excluded-duplicate"] += 1
            continue
        row = _work_on(col, cand, event, raw_dir, terms, dropped)
        if row is None:
            continue
        clash = next((manual[k] for k in keys if k in manual), None)
        if clash:
            raise BuildError(
                f"{cand.source_id} ({col.cfg.collection}) ha lo stesso DOI o PMCID della voce a mano {clash}: "
                "va tolta una delle due")
        for key in keys:
            seen[key] = cand.source_id
        col.rows[cand.source_id] = row


# ---- the whole build ----

def _jsonl(rows: list[dict]) -> bytes:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")


def build(root: Path, raw_dir: Path, configs: list[CollectionConfig], terms: Sequence[str], *,
          max_bytes: int = MAX_BYTES) -> dict[str, Counter]:
    root = Path(root)
    held = _read_map(root / HELD)
    dropped = _read_map(root / DROPPED)
    manual_lines, rows_per_collection = _read_registry(root)
    manual = _manual_keys(manual_lines)

    unknown = sorted(set(rows_per_collection) - {cfg.collection for cfg in configs})
    if unknown:
        raise BuildError(f"il registro ha voci di collezioni fuori dalla configurazione: {', '.join(unknown)}")

    collections: list[_Collection] = []
    seen: dict[str, str] = {}
    for cfg in configs:
        col = _Collection(cfg)
        if cfg.collection in held:
            col.held = held[cfg.collection]
            collections.append(col)
            continue
        listing = load_listing(raw_dir, cfg.collection)
        if listing is None:
            if rows_per_collection.get(cfg.collection) or (root / "corpus" / cfg.collection).exists():
                raise BuildError(f"manca l'elenco grezzo di {cfg.collection}: i dati versionati non si toccano")
            continue
        col.query, col.retrieved, col.listed = listing.query, listing.retrieved, len(listing.candidates)
        events = StateLog(state_path(raw_dir, cfg.collection)).latest()
        _collect(col, listing.candidates, events, raw_dir, terms, dropped, seen, manual)
        collections.append(col)

    # Everything is settled: write.
    for col in collections:
        directory = root / "corpus" / col.cfg.collection
        records = [col.documents[sid] for sid in sorted(col.documents)]
        _, too_big = write_shards(directory, [] if col.held is not None else records, max_bytes)
        for sid in too_big:
            row = col.rows[sid]
            for key in ("retrieved", "sha256"):
                row.pop(key, None)
            row.update(in_corpus=False, text_status="failed", text_note=NOTE_OVERSIZED)

    kept = [col for col in collections if col.held is None]
    manual_text = "".join(line + "\n" for line in manual_lines).encode("utf-8")
    write_atomic(root / REGISTRY, manual_text + _jsonl([col.rows[sid] for col in kept for sid in sorted(col.rows)]))
    write_atomic(root / EXCLUDED, _jsonl([row for col in kept for row in col.excluded]))
    write_atomic(root / MISMATCHES, _jsonl([row for col in kept for row in col.mismatches]))
    listings = {
        col.cfg.collection: ({"held": col.held} if col.held is not None
                             else {"query": col.query, "retrieved": col.retrieved, "listed": col.listed})
        for col in collections}
    write_atomic(root / LISTINGS, (json.dumps(listings, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))

    errors = validate_repo(root)
    if errors:
        raise BuildError(
            f"il repo non passa la validazione ({len(errors)} errori; i file sono già scritti, vedere "
            "`python -m oenocorpus.validate .` e `git diff`):\n" + "\n".join(errors[:MAX_SHOWN_ERRORS]))

    result: dict[str, Counter] = {}
    for col in collections:
        counts = Counter(col.counts)
        if col.held is not None:
            counts["held"] += 1
        counts.update(row["text_status"] for row in col.rows.values())
        result[col.cfg.collection] = counts
    return result
