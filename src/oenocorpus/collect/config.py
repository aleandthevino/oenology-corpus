"""Read sources/collection.json and the enology term list, naming the faulty entry in every error."""

import json
from dataclasses import dataclass
from pathlib import Path

VIAS = frozenset({"crossref", "europepmc"})
RELEVANCES = frozenset({"enology-terms", "not-viticulture-only", "query"})
EXCLUDED_COLLECTIONS = frozenset({"bio-web-of-conferences"})
REQUIRED_BY_VIA = {
    "crossref": ("issn", "expected_title"),
    "europepmc": ("query",),
}


class ConfigError(Exception):
    """The collection configuration or the term list is malformed."""


@dataclass(frozen=True)
class CollectionConfig:
    collection: str
    label: str
    via: str
    relevance: str
    issn: str | None = None
    expected_title: str | None = None
    query: str | None = None


def _non_empty(entry: dict, key: str) -> bool:
    value = entry.get(key)
    return isinstance(value, str) and bool(value.strip())


def _check_entry(entry: object) -> str | None:
    """The first problem with one entry (without its position), or None."""
    if not isinstance(entry, dict):
        return "non è un oggetto"
    for key in ("collection", "label", "via", "relevance"):
        if not _non_empty(entry, key):
            return f"{key} mancante o non è una stringa non vuota"
    if entry["collection"] in EXCLUDED_COLLECTIONS:
        return "collezione esclusa dalla raccolta, non va raccolta"
    if entry["via"] not in VIAS:
        return f"via sconosciuto {entry['via']!r}"
    if entry["relevance"] not in RELEVANCES:
        return f"relevance sconosciuto {entry['relevance']!r}"
    for key in REQUIRED_BY_VIA[entry["via"]]:
        if not _non_empty(entry, key):
            return f"{key} mancante o non è una stringa non vuota"
    return None


def _where(position: int, entry: object) -> str:
    name = entry.get("collection") if isinstance(entry, dict) else None
    return f"voce {position}" + (f" ({name})" if isinstance(name, str) and name else "")


def load_collection_config(path: Path) -> list[CollectionConfig]:
    """The file order is the precedence order for duplicates."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name}: JSON non valido, riga {exc.lineno}: {exc.msg}") from exc
    if not isinstance(data, list):
        raise ConfigError(f"{path.name}: atteso un elenco di voci")
    configs: list[CollectionConfig] = []
    seen: set[str] = set()
    for position, entry in enumerate(data, start=1):
        problem = _check_entry(entry)
        if problem:
            raise ConfigError(f"{path.name}: {_where(position, entry)}: {problem}")
        name = entry["collection"]
        if name in seen:
            raise ConfigError(f"{path.name}: {_where(position, entry)}: collection ripetuto")
        seen.add(name)
        if entry["via"] == "europepmc" and position != len(data):
            raise ConfigError(
                f"{path.name}: {_where(position, entry)}: la voce europepmc deve essere l'ultima"
            )
        configs.append(
            CollectionConfig(
                collection=name,
                label=entry["label"],
                via=entry["via"],
                relevance=entry["relevance"],
                issn=entry.get("issn"),
                expected_title=entry.get("expected_title"),
                query=entry.get("query"),
            )
        )
    return configs


def get_config(configs: list[CollectionConfig], collection: str) -> CollectionConfig:
    for cfg in configs:
        if cfg.collection == collection:
            return cfg
    raise ConfigError(f"collezione {collection!r} non presente nella configurazione")


def load_terms(path: Path) -> tuple[str, ...]:
    terms: list[str] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line != line.lower():
            raise ConfigError(f"{path.name}: riga {number}: il termine {line!r} ha maiuscole")
        terms.append(line)
    if not terms:
        raise ConfigError(f"{path.name}: elenco di termini vuoto")
    return tuple(terms)

