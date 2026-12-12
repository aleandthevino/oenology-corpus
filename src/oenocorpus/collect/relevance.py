"""Relevance filter: does a work belong to the enology corpus, decided on metadata only."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from oenocorpus.collect.config import CollectionConfig

NOTICE_PREFIXES = (
    "correction",
    "erratum",
    "corrigendum",
    "retraction",
    "retracted",
    "expression of concern",
    "editorial",
    "reviewer acknowledgment",
    "acknowledgment to reviewers",
    "acknowledgement to reviewers",
)


@dataclass(frozen=True)
class Verdict:
    keep: bool
    code: str  # keep, keep-non-english, relevance, preprint, notice, type
    reason: str
    matched: tuple[str, ...] = ()


def _normalise(text: str) -> str:
    """Lower case, hyphens and runs of whitespace become one space."""
    return re.sub(r"[\s-]+", " ", text.lower())


def find_terms(text: str, terms: Sequence[str]) -> list[str]:
    """The terms present in text, in list order, on word boundaries."""
    haystack = _normalise(text)
    found = []
    for term in terms:
        pattern = rf"(?<![a-z0-9]){re.escape(_normalise(term))}(?![a-z0-9])"
        if re.search(pattern, haystack):
            found.append(term)
    return found


_NOTICE_RE = re.compile(
    r"(?:" + "|".join(re.escape(p) for p in NOTICE_PREFIXES) + r")"
    r"(?:\s*$|\s*[:.‐-―-]|\s+(?:to|notice|note)\b)"
)
_NOTICE_STARTS = ("retracted:", "retracted article", "expression of concern")


def is_editorial_notice(title: str) -> bool:
    """A notice, not an article that merely begins with a notice word."""
    text = title.strip().lower()
    return text.startswith(_NOTICE_STARTS) or _NOTICE_RE.match(text) is not None


def judge(
    cfg: CollectionConfig,
    *,
    title: str,
    abstract: str,
    keywords: Sequence[str],
    language: str | None,
    is_preprint: bool,
    work_type: str,
    terms: Sequence[str],
) -> Verdict:
    if is_preprint:
        return Verdict(False, "preprint", "preprint: c'è o ci sarà la versione pubblicata")
    if cfg.via == "crossref" and work_type != "journal-article":
        return Verdict(False, "type", f"tipo di opera {work_type!r}, non journal-article")
    if is_editorial_notice(title):
        return Verdict(False, "notice", "avviso editoriale (correzione, ritrattazione o simili)")
    if cfg.relevance == "query":
        return Verdict(True, "keep", "la query Europe PMC è già il filtro")
    if cfg.relevance == "enology-terms":
        matched = find_terms(f"{title} {abstract}", terms)
        if not matched:
            return Verdict(
                False, "relevance", "nessun termine di enologia in titolo o abstract"
            )
        return Verdict(True, "keep", "termini di enologia in titolo o abstract", tuple(matched))
    # not-viticulture-only
    if language and not language.lower().startswith("en"):
        return Verdict(
            True,
            "keep-non-english",
            f"lingua {language!r}: l'elenco è in inglese e non può giudicare, entra",
        )
    matched = find_terms(" ".join([title, abstract, *keywords]), terms)
    if not matched:
        return Verdict(
            False,
            "relevance",
            "sola viticoltura: nessun termine di vino o di cantina in titolo, abstract o parole chiave",
        )
    return Verdict(True, "keep", "termini di vino o di cantina", tuple(matched))


def decidable_before_fetch(cfg: CollectionConfig, abstract: str) -> bool:
    """True when the verdict needs no JATS. not-viticulture-only also uses keywords, so never."""
    if cfg.relevance == "query":
        return True
    return cfg.relevance == "enology-terms" and bool(abstract.strip())
