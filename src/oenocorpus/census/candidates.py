"""Read and validate sources/candidates.json, naming the faulty entry in every error."""

import json
from pathlib import Path

from oenocorpus.census.http import CensusError

VIAS = {"crossref", "europepmc"}
REQUIRED_BY_VIA = {"crossref": ("issn", "expected_title"), "europepmc": ("query",)}


def _non_empty(entry: dict, key: str) -> bool:
    value = entry.get(key)
    return isinstance(value, str) and bool(value.strip())


def _check_entry(entry: object) -> str | None:
    """The first problem with one entry (without its position), or None."""
    if not isinstance(entry, dict):
        return "non è un oggetto"
    for key in ("source_id", "label", "via"):
        if not _non_empty(entry, key):
            return f"{key} mancante o non è una stringa non vuota"
    if entry["via"] not in VIAS:
        return f"via sconosciuto {entry['via']!r}"
    for key in REQUIRED_BY_VIA[entry["via"]]:
        if not _non_empty(entry, key):
            return f"{key} mancante o non è una stringa non vuota"
    return None


def load_candidates(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CensusError(f"{path.name}: JSON non valido, riga {exc.lineno}: {exc.msg}") from exc
    if not isinstance(data, list):
        raise CensusError(f"{path.name}: atteso un elenco di voci")
    seen: set[str] = set()
    for position, entry in enumerate(data, start=1):
        name = entry["source_id"] if isinstance(entry, dict) and _non_empty(entry, "source_id") \
            else "senza source_id"
        problem = _check_entry(entry)
        if problem is None and entry["source_id"] in seen:
            problem = "source_id ripetuto"
        if problem is not None:
            raise CensusError(f"{path.name}: voce {position} ({name}): {problem}")
        seen.add(entry["source_id"])
    return data
