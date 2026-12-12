"""Gate for the registry, corpus and facts: `python -m oenocorpus.validate [root]`.

Every check returns readable errors of the form `path:line [record id] message`.
"""

import json
import re
import sys
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator

from oenocorpus.licenses import is_admissible
from oenocorpus.units import UNITS

MAX_BYTES = 50 * 1024 * 1024
SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "schemas"
REGISTRY = "sources/registry.jsonl"

_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


def normalize_doi(raw: str) -> str:
    """Lower-case DOI without surrounding spaces or resolver/`doi:` prefix."""
    return _DOI_PREFIX.sub("", raw.strip()).strip().lower()


def _normalize_text(text: str) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFC", text)).strip()


def _is_digit(char: str) -> bool:
    return char in "0123456789"


def _splits_number(text: str, start: int, end: int) -> bool:
    """True if the span [start, end) of text cuts a number in two."""
    if _is_digit(text[start]) and start > 0:
        before = text[start - 1]
        if _is_digit(before) or (before in ".," and start > 1 and _is_digit(text[start - 2])):
            return True
    if _is_digit(text[end - 1]) and end < len(text):
        after = text[end]
        if _is_digit(after) or (after in ".," and end + 1 < len(text) and _is_digit(text[end + 1])):
            return True
    return False


def quote_found(quote: str, parts: list[str]) -> bool:
    """True if the quote lies entirely inside one part (one section or one table).

    Parts and quote are normalized (NFC, collapsed spaces). An occurrence that
    starts or ends in the middle of a number does not count.
    """
    needle = _normalize_text(quote)
    if not needle:
        return False
    for part in parts:
        text = _normalize_text(part)
        pos = text.find(needle)
        while pos != -1:
            if not _splits_number(text, pos, pos + len(needle)):
                return True
            pos = text.find(needle, pos + 1)
    return False


def _schema(name: str) -> Draft202012Validator:
    path = SCHEMAS_DIR / f"{name}.schema.json"
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


def _read_jsonl(root: Path, path: Path, errors: list[str]) -> list[tuple[int, object]]:
    """Return (line number, parsed value) for each non-blank line; report bad lines."""
    rel = path.relative_to(root).as_posix()
    records = []
    text = path.read_text(encoding="utf-8")
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        try:
            records.append((number, json.loads(line)))
        except json.JSONDecodeError as exc:
            errors.append(f"{rel}:{number} riga JSON non valida: {exc.msg}")
    return records


def _check_schema(validator, rel, number, record_id, record, errors):
    for err in sorted(validator.iter_errors(record), key=lambda e: list(e.absolute_path)):
        where = ".".join(str(p) for p in err.absolute_path) or "(record)"
        errors.append(f"{rel}:{number} [{record_id}] schema, {where}: {err.message[:200]}")


def _record_id(record, key):
    return record.get(key, "?") if isinstance(record, dict) else "?"


def validate_repo(root: Path) -> list[str]:
    """Check registry, corpus and facts under `root`; empty list means all fine."""
    root = Path(root)
    errors: list[str] = []

    skipped = set()
    for sub in ("sources", "corpus", "facts"):
        base = root / sub
        for path in sorted(base.rglob("*")) if base.is_dir() else []:
            if path.is_file() and path.stat().st_size > MAX_BYTES:
                errors.append(f"{path.relative_to(root).as_posix()} supera 50 MB")
                skipped.add(path)

    def files(directory, pattern):
        base = root / directory
        found = sorted(base.glob(pattern)) if base.is_dir() else []
        return [p for p in found if p.is_file() and p not in skipped]

    source_check, doc_check, fact_check = _schema("source"), _schema("document"), _schema("fact")

    # Registry.
    registry: dict[str, dict] = {}
    registry_line: dict[str, int] = {}
    seen_doi: dict[str, int] = {}
    seen_pmcid: dict[str, int] = {}
    for path in files("sources", "registry.jsonl"):
        for number, record in _read_jsonl(root, path, errors):
            sid = _record_id(record, "source_id")
            _check_schema(source_check, REGISTRY, number, sid, record, errors)
            if not isinstance(record, dict):
                continue
            if isinstance(sid, str):
                if sid in registry:
                    errors.append(f"{REGISTRY}:{number} [{sid}] source_id duplicato")
                if sid not in registry:
                    registry[sid] = record
                    registry_line[sid] = number
            doi = record.get("doi")
            if isinstance(doi, str) and doi.strip():
                key = normalize_doi(doi)
                if key in seen_doi:
                    errors.append(
                        f"{REGISTRY}:{number} [{sid}] DOI duplicato {key} (gia' alla riga {seen_doi[key]})"
                    )
                else:
                    seen_doi[key] = number
            pmcid = record.get("pmcid")
            if isinstance(pmcid, str):
                if pmcid in seen_pmcid:
                    errors.append(
                        f"{REGISTRY}:{number} [{sid}] PMCID duplicato {pmcid} (gia' alla riga {seen_pmcid[pmcid]})"
                    )
                else:
                    seen_pmcid[pmcid] = number
            in_corpus = record.get("in_corpus") is True
            status = record.get("text_status")
            if status is not None:
                if in_corpus != (status == "collected"):
                    errors.append(
                        f"{REGISTRY}:{number} [{sid}] text_status {status} incoerente con in_corpus "
                        f"{'vero' if in_corpus else 'falso'}"
                    )
                if status != "collected" and not str(record.get("text_note") or "").strip():
                    errors.append(f"{REGISTRY}:{number} [{sid}] text_status {status} senza text_note")
            if in_corpus:
                if not record.get("retrieved") or not record.get("sha256"):
                    errors.append(f"{REGISTRY}:{number} [{sid}] in_corpus vero senza retrieved/sha256")
                lic = record.get("license")
                if not isinstance(lic, str) or not is_admissible(lic):
                    errors.append(f"{REGISTRY}:{number} [{sid}] in_corpus vero con licenza non ammessa: {lic}")
                if not str(record.get("license_evidence") or "").strip():
                    errors.append(f"{REGISTRY}:{number} [{sid}] in_corpus vero senza license_evidence")

    # Corpus.
    doc_parts: dict[str, list[str]] = {}
    doc_place: dict[str, str] = {}
    for path in files("corpus", "**/*.jsonl"):
        rel = path.relative_to(root).as_posix()
        for number, record in _read_jsonl(root, path, errors):
            sid = _record_id(record, "source_id")
            _check_schema(doc_check, rel, number, sid, record, errors)
            if not isinstance(record, dict):
                continue
            entry = registry.get(sid) if isinstance(sid, str) else None
            if entry is None:
                errors.append(f"{rel}:{number} [{sid}] documento assente dal registro")
            elif entry.get("in_corpus") is not True:
                errors.append(f"{rel}:{number} [{sid}] documento con in_corpus non vero nel registro")
            if isinstance(sid, str):
                if sid in doc_place:
                    errors.append(f"{rel}:{number} [{sid}] documento duplicato nel corpus (gia' in {doc_place[sid]})")
                else:
                    doc_place[sid] = f"{rel}:{number}"
            lic = record.get("license")
            if not isinstance(lic, str) or not is_admissible(lic):
                errors.append(f"{rel}:{number} [{sid}] licenza del documento non ammessa: {lic}")
            elif entry is not None and entry.get("license") != lic:
                errors.append(
                    f"{rel}:{number} [{sid}] licenza del corpus {lic} diversa dal registro {entry.get('license')}"
                )
            parts = []
            for section in record.get("sections") or []:
                if isinstance(section, dict) and isinstance(section.get("text"), str):
                    parts.append(section["text"])
            parts.extend(t for t in record.get("tables") or [] if isinstance(t, str))
            if isinstance(sid, str):
                doc_parts.setdefault(sid, []).extend(parts)

    for sid, entry in registry.items():
        if entry.get("in_corpus") is True and sid not in doc_place:
            errors.append(f"{REGISTRY}:{registry_line[sid]} [{sid}] in_corpus vero ma documento assente dal corpus")

    # Facts.
    for path in files("facts", "*.jsonl"):
        rel = path.relative_to(root).as_posix()
        for number, record in _read_jsonl(root, path, errors):
            fid = _record_id(record, "fact_id")
            _check_schema(fact_check, rel, number, fid, record, errors)
            if not isinstance(record, dict):
                continue
            sid = record.get("source_id")
            source = registry.get(sid) if isinstance(sid, str) else None
            if source is None:
                errors.append(f"{rel}:{number} [{fid}] source_id inesistente nel registro: {sid}")
            quantity = record.get("quantity")
            if isinstance(quantity, dict) and quantity.get("unit") not in UNITS:
                errors.append(f"{rel}:{number} [{fid}] unita' fuori elenco: {quantity.get('unit')}")
            quote = record.get("quote")
            if source is not None and isinstance(quote, str):
                if source.get("in_corpus") is not True:
                    errors.append(f"{rel}:{number} [{fid}] quote non ammessa: la fonte {sid} e' solo riferimento")
                elif sid not in doc_parts:
                    errors.append(f"{rel}:{number} [{fid}] quote non verificabile: manca il documento {sid} nel corpus")
                elif not quote_found(quote, doc_parts[sid]):
                    errors.append(f"{rel}:{number} [{fid}] quote non trovata nel testo del documento {sid}")

    return errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    errors = validate_repo(Path(args[0]) if args else Path("."))
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
