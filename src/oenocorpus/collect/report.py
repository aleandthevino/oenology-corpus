"""Render docs/collection.md (Markdown, in Italian) from the files of the repo.

Every number is counted again from `sources/` and `corpus/`; nothing is remembered between runs.
"""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from oenocorpus.collect.config import load_collection_config
from oenocorpus.collect.doclicense import PAGE_SOURCE
from oenocorpus.collect.store import write_atomic

REPORT = "docs/collection.md"
CHECKS = "docs/collection-checks.md"
PROBES = "docs/probes"
JATS_EVIDENCE = "JATS da "
OTHER_EXCLUDED = ("preprint", "notice", "type")
NO_CHECKS = "Non ancora eseguiti."
MEGABYTE = 1048576  # same unit as validate.MAX_BYTES

HEADER = (
    "| Fonte | Elencati | Nel registro | Nel corpus | Licenza dalla pagina | Licenza dal JATS "
    "| Esclusi per licenza | Senza testo (nessun canale) | Senza corpo | Falliti | Esclusi per pertinenza "
    "| Duplicati | Altri esclusi | Non ancora tentati | Parole | MB | Data elenco |")
SEPARATOR = "|---|" + "---:|" * 14 + "---:|---|"

CRITERIA = """\
- **Filtro per Fermentation e Beverages**: entrano solo gli articoli con termini di enologia nel titolo o \
nell'abstract (elenco in `sources/enology-terms.txt`).
- **Criterio «sola viticoltura» per OENO One e IVES**: restano tutti gli articoli tranne quelli di sola \
viticoltura. Documenti in lingua diversa dall'inglese rimasti: {non_english}.
- **Duplicati**: vale l'ordine delle fonti in `sources/collection.json`; lo stesso documento resta nella prima \
fonte che lo ha e nelle altre è escluso come duplicato.
- **API muta contro documento**: la licenza dichiarata da un'API non basta mai; conta quella letta dal documento \
(JATS) o dalla pagina dell'articolo, e se le due divergono il documento prevale (la divergenza finisce nelle \
discordanze).
- **Licenza dalla pagina**: quando il JATS di `crossref-xml` non ha alcun `license`, la licenza si legge dai \
`DC.Rights` della pagina dell'articolo. È l'unica pagina letta, e solo per la licenza; una pagina non letta \
lascia la licenza `unknown`. Documenti nel corpus con licenza dalla pagina: {from_page}; dal JATS: {from_jats}.
- **HTML e PDF non convertiti**: se un canale risponde con HTML o PDF il documento non entra nel corpus.
"""


@dataclass
class CollectionStats:
    collection: str
    label: str
    listed: int
    query: str
    listed_on: str
    registry: int
    corpus: int
    license: int
    no_channel: int
    no_body: int
    failed: int
    relevance: int
    duplicates: int
    other_excluded: int
    not_attempted: int
    non_english_kept: int
    mismatches: int
    license_from_page: int
    license_from_jats: int
    words: int
    bytes: int
    collected: int = 0  # registry rows with text_status collected
    held: str | None = None  # why the source is on hold; its numbers are not counted


def num(n: int) -> str:
    """Integer with the Italian thousands separator (a dot), like the census."""
    return f"{n:,}".replace(",", ".")


def mb(size: int) -> str:
    return f"{size / MEGABYTE:.1f}".replace(".", ",")


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [row for row in rows if isinstance(row, dict)]


def _corpus_files(root: Path, collection: str) -> list[Path]:
    return sorted((root / "corpus" / collection).glob("*.jsonl"))


def _measure(files: list[Path]) -> tuple[int, int, int]:
    """Records, words and bytes of the corpus files."""
    records = words = size = 0
    for path in files:
        size += path.stat().st_size
        for record in _jsonl(path):
            records += 1
            words += sum(len(s.get("text", "").split()) for s in record.get("sections") or [])
            words += sum(len(t.split()) for t in record.get("tables") or [] if isinstance(t, str))
    return records, words, size


def collect_stats(root: Path) -> list[CollectionStats]:
    root = Path(root)
    configs = load_collection_config(root / "sources" / "collection.json")
    listings_path = root / "sources" / "listings.json"
    listings = json.loads(listings_path.read_text(encoding="utf-8")) if listings_path.exists() else {}
    registry = _jsonl(root / "sources" / "registry.jsonl")
    excluded = Counter((r.get("collection"), r.get("code")) for r in _jsonl(root / "sources" / "excluded.jsonl"))
    mismatches = Counter(r.get("collection") for r in _jsonl(root / "sources" / "license-mismatches.jsonl"))
    stats = []
    for cfg in configs:
        name = cfg.collection
        listing = listings.get(name) or {}
        rows = [r for r in registry if r.get("collection") == name]
        status = Counter(r.get("text_status") for r in rows)
        kept = [r for r in rows if r.get("in_corpus")]
        evidence = [r.get("license_evidence") or "" for r in kept]
        records, words, size = _measure(_corpus_files(root, name))
        listed = int(listing.get("listed") or 0)
        other = sum(excluded[(name, code)] for code in OTHER_EXCLUDED)
        stats.append(CollectionStats(
            collection=name, label=cfg.label, listed=listed, query=listing.get("query") or "",
            listed_on=listing.get("retrieved") or "", registry=len(rows), corpus=records,
            license=status["license"], no_channel=status["no-channel"], no_body=status["no-body"],
            failed=status["failed"], relevance=excluded[(name, "relevance")],
            duplicates=excluded[(name, "duplicate")], other_excluded=other,
            not_attempted=listed - len(rows) - excluded[(name, "relevance")] - excluded[(name, "duplicate")] - other,
            non_english_kept=(sum(1 for r in kept if r.get("language") != "en")
                              if cfg.relevance == "not-viticulture-only" else 0),
            mismatches=mismatches[name],
            license_from_page=sum(e.startswith(PAGE_SOURCE) for e in evidence),
            license_from_jats=sum(e.startswith(JATS_EVIDENCE) for e in evidence),
            words=words, bytes=size, collected=status["collected"], held=listing.get("held")))
    return stats


def _incoherences(stats: list[CollectionStats]) -> list[str]:
    problems = []
    for s in stats:
        if s.held is not None:
            continue
        parts = s.corpus + s.license + s.no_channel + s.no_body + s.failed
        if s.registry != parts:
            problems.append(f"`{s.collection}`: nel registro {num(s.registry)} voci, ma corpus + licenza + "
                            f"nessun canale + senza corpo + falliti fanno {num(parts)}.")
        if s.not_attempted < 0:
            problems.append(f"`{s.collection}`: i documenti non ancora tentati sono negativi "
                            f"({s.not_attempted}): registro ed esclusi superano l'elenco.")
        if s.corpus != s.collected:
            problems.append(f"`{s.collection}`: {num(s.corpus)} record nel corpus, ma {num(s.collected)} voci "
                            "`collected` nel registro.")
        if s.license_from_page + s.license_from_jats != s.corpus:
            problems.append(f"`{s.collection}`: licenza dalla pagina ({num(s.license_from_page)}) + dal JATS "
                            f"({num(s.license_from_jats)}) non fa i {num(s.corpus)} documenti del corpus.")
    return problems


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _stat_row(s: CollectionStats) -> str:
    if s.held is not None:
        return f"| {_cell(s.label)} | sospesa: {_cell(s.held)} |" + " |" * 15
    cells = [_cell(s.label), *(num(n) for n in (
        s.listed, s.registry, s.corpus, s.license_from_page, s.license_from_jats, s.license, s.no_channel,
        s.no_body, s.failed, s.relevance, s.duplicates, s.other_excluded, s.not_attempted, s.words)),
        mb(s.bytes), s.listed_on]
    return "| " + " | ".join(cells) + " |"


def _totals_row(stats: list[CollectionStats]) -> str:
    live = [s for s in stats if s.held is None]
    columns = [
        (s.listed, s.registry, s.corpus, s.license_from_page, s.license_from_jats, s.license, s.no_channel,
         s.no_body, s.failed, s.relevance, s.duplicates, s.other_excluded, s.not_attempted, s.words)
        for s in live]
    totals = [sum(column) for column in zip(*columns)] if columns else [0] * 14
    cells = ["**Totale**", *(num(n) for n in totals), mb(sum(s.bytes for s in live)), ""]
    return "| " + " | ".join(cells) + " |"


def _probe_section(probes: dict[str, dict]) -> list[str]:
    out = ["## Prove su 5 documenti", ""]
    if not probes:
        return out + ["Non ancora eseguite.", ""]
    for name, probe in sorted(probes.items()):
        out += [f"### `{name}`", "",
                f"Data {probe.get('date', '—')}, seed {probe.get('seed', '—')}.", "",
                "| Documento | Stato | Canale | Nota |", "|---|---|---|---|"]
        for doc in probe.get("documents") or []:
            out.append("| " + " | ".join(_cell(str(doc.get(k) or "")) for k in
                                         ("source_id", "status", "channel", "note")) + " |")
        out.append("")
    return out


def render_collection_report(stats: list[CollectionStats], probes: dict[str, dict], checks: str | None) -> str:
    live = [s for s in stats if s.held is None]
    dates = [s.listed_on for s in live if s.listed_on]
    problems = _incoherences(stats)
    out = [
        "# Rapporto della raccolta", "",
        f"Generato il {max(dates) if dates else '—'} (data dell'elenco più recente).", "",
        "Ogni numero viene dai file del repo; il rapporto si rigenera con "
        "`uv run python -m oenocorpus.collect report`.", ""]
    if problems:
        out += ["## Incoerenze", "", *(f"- {p}" for p in problems), ""]
    out += ["## Fonti", "", HEADER, SEPARATOR, *(_stat_row(s) for s in stats), _totals_row(stats), "",
            "Query di elenco:", "",
            *(f"- {_cell(s.label)}: `{s.query}`" for s in live if s.query), ""]
    out += ["## Discordanze di licenza", "",
            "Casi in cui la licenza del documento e quella dell'API divergono; il dettaglio è in "
            "`sources/license-mismatches.jsonl`.", "",
            *(f"- {_cell(s.label)}: {num(s.mismatches)}" for s in live), ""]
    out += ["## Criteri e scelte", "",
            CRITERIA.format(non_english=num(sum(s.non_english_kept for s in live)),
                            from_page=num(sum(s.license_from_page for s in live)),
                            from_jats=num(sum(s.license_from_jats for s in live)))]
    out += _probe_section(probes)
    out += ["## Controlli a campione", "", checks.strip() if checks and checks.strip() else NO_CHECKS, ""]
    return "\n".join(out)


def write_report(root: Path) -> int:
    root = Path(root)
    stats = collect_stats(root)
    probes = {}
    for path in sorted((root / PROBES).glob("*.json")):
        probes[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    checks_path = root / CHECKS
    checks = checks_path.read_text(encoding="utf-8") if checks_path.exists() else None
    text = render_collection_report(stats, probes, checks)
    write_atomic(root / REPORT, text.encode("utf-8"))
    return 1 if _incoherences(stats) else 0
