"""Render the census report (Markdown, in Italian) from the raw counts."""

from oenocorpus.census.http import SourceCount
from oenocorpus.licenses import is_admissible

UPPER_BOUND_SENTENCE = (
    "I conteggi per rivista includono tutti gli articoli, non solo quelli di enologia; "
    "la query Europe PMC è per parole chiave e può sovrapporsi alle riviste elencate. "
    "I totali sono un limite superiore."
)

NO_ESTIMATE = "—"
NOT_MEASURED = "non misurato"

HEADER = (
    "| Fonte | Totali | Ammessi | NC | ND | Altro o ignoto "
    "| Parole medie per documento | Parole stimate ammesse | Data | Query |"
)
SEPARATOR = "|---|---:|---:|---:|---:|---:|---:|---:|---|---|"


def _num(n: int) -> str:
    """Integer with the Italian thousands separator (a dot)."""
    return f"{n:,}".replace(",", ".")


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _split(by_license: dict[str, int]) -> tuple[int, int, int, int]:
    """Admissible, NC (without ND), ND (with or without NC), other or unknown."""
    admissible = nc = nd = other = 0
    for license, n in by_license.items():
        if is_admissible(license):
            admissible += n
        elif "-ND-" in license:
            nd += n
        elif "-NC-" in license:
            nc += n
        else:
            other += n
    return admissible, nc, nd, other


def _row(label: str, total: int, parts: tuple[int, int, int, int], words: str,
         estimate: str, retrieved: str, query: str) -> str:
    admissible, nc, nd, other = parts
    cells = [label, _num(total), _num(admissible), _num(nc), _num(nd), _num(other),
             words, estimate, retrieved, f"`{query}`" if query else ""]
    return "| " + " | ".join(cells) + " |"


FAILURES_NOT_RECORDED = "Non registrate nei dati salvati: per saperlo va rieseguito il censimento."


def render_report(counts: list[SourceCount], failures: dict[str, str] | None, manual_notes: str,
                  warnings: str | None = None) -> str:
    rows: list[str] = []
    sums = [0, 0, 0, 0]
    total_documents = 0
    total_estimate: int | None = None
    for c in counts:
        parts = _split(c.by_license)
        total_documents += c.total
        for i, n in enumerate(parts):
            sums[i] += n
        if c.words_sampled is None:
            words, estimate = NOT_MEASURED, NO_ESTIMATE
        else:
            words = f"{_num(c.words_sampled)} (campione: {_num(c.sample_size)})"
            estimated = parts[0] * c.words_sampled
            estimate = _num(estimated)
            total_estimate = (total_estimate or 0) + estimated
        rows.append(_row(_cell(c.label), c.total, parts, words, estimate,
                         c.retrieved, _cell(c.query)))
    totals = _row("**Totale**", total_documents, tuple(sums), NO_ESTIMATE,
                  NO_ESTIMATE if total_estimate is None else _num(total_estimate), "", "")

    out = [
        "# Censimento delle fonti aperte",
        "",
        *(["## Avvertenze", "", warnings.strip(), ""] if warnings and warnings.strip() else []),
        "## Fonti",
        "",
        HEADER,
        SEPARATOR,
        *rows,
        totals,
        "",
        UPPER_BOUND_SENTENCE,
        "",
        "Le parole stimate ammesse sono il prodotto dei documenti ammessi per le parole medie "
        "del campione, e solo per le fonti dove le parole sono state misurate; il totale somma "
        "soltanto quelle.",
        "",
        "## Fonti fallite",
        "",
    ]
    if failures is None:
        out.append(FAILURES_NOT_RECORDED)
    elif failures:
        out += [f"- `{source_id}`: {error}" for source_id, error in failures.items()]
    else:
        out.append("Nessuna.")
    out += [
        "",
        "## Verifiche manuali",
        "",
        manual_notes.strip(),
        "",
        "## Decisioni per Ale",
        "",
        "- Fonti da confermare: quali delle fonti in tabella entrano nella raccolta.",
        "- Licenze NC e ND: dentro o fuori dal corpus (oggi solo riferimento).",
        "- Dove pubblicare i testi se la stima supera 1 GB.",
        "",
    ]
    return "\n".join(out)
