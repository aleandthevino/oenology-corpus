"""Closed list of licence values and normalisation of raw licence strings.

`all-rights-reserved`, `public-domain` and `eu-reuse` are never inferred from
a string: they are assigned by hand in the registry. `eu-reuse` is a valid
value but not admissible until the EUR-Lex notice has been verified.
"""

import re

LICENSES: frozenset[str] = frozenset({
    "CC-BY-4.0",
    "CC-BY-3.0",
    "CC-BY-SA-4.0",
    "CC0-1.0",
    "public-domain",
    "eu-reuse",
    "CC-BY-NC-4.0",
    "CC-BY-NC-SA-4.0",
    "CC-BY-NC-ND-4.0",
    "CC-BY-ND-4.0",
    "all-rights-reserved",
    "unknown",
})

ADMISSIBLE: frozenset[str] = frozenset({
    "CC-BY-4.0",
    "CC-BY-3.0",
    "CC-BY-SA-4.0",
    "CC0-1.0",
    "public-domain",
})

_ZERO = re.compile(r"publicdomain/zero|\bcc[\s-]*0\b")
_URL = re.compile(r"/licenses/(by(?:-(?:nc|nd|sa))*)/(\d\.\d)")
_TEXT = re.compile(r"\bcc[\s-]*(by\b(?:[\s-]*(?:nc|nd|sa)\b)*)(?![\s-]*(?:nc|nd|sa))(?:[\s-]*(\d\.\d))?")
# "Creative Commons Attribution 4.0 International": prose, only with a version
_PROSE = re.compile(r"\bcreative\s+commons\s+attribution\s+(\d\.\d)")
# NC, ND or SA wording that the parsed elements did not capture, with any separator
_RESTRICTION = re.compile(r"\bn[cd]\b|\bsa\b|non.?commercial|no.?deriv|share.?alike")


def normalize_license(raw: str | None) -> str:
    """Map a raw licence string or URL to a value of LICENSES.

    A form without a version number means 4.0. Anything unrecognised, or
    outside the closed list, is "unknown".
    """
    if not raw:
        return "unknown"
    text = raw.strip().lower()
    if _ZERO.search(text):
        return "CC0-1.0"
    match = _URL.search(text)
    if match:
        elements, version = match.group(1), match.group(2)
    else:
        match = _TEXT.search(text)
        if match:
            elements, version = match.group(1), match.group(2) or "4.0"
            if _RESTRICTION.search(text[:match.start()] + " " + text[match.end():]):
                return "unknown"
        else:
            match = _PROSE.search(text)
            if not match or _RESTRICTION.search(text):
                return "unknown"
            elements, version = "by", match.group(1)
    elements = re.sub(r"[\s-]+", "-", elements).upper()
    candidate = f"CC-{elements}-{version}"
    return candidate if candidate in LICENSES else "unknown"


RESTRICTIVENESS: tuple[str, ...] = (
    "CC0-1.0",
    "public-domain",
    "CC-BY-4.0",
    "CC-BY-3.0",
    "CC-BY-SA-4.0",
    "eu-reuse",
    "CC-BY-NC-4.0",
    "CC-BY-NC-SA-4.0",
    "CC-BY-ND-4.0",
    "CC-BY-NC-ND-4.0",
    "all-rights-reserved",
    "unknown",
)


def most_restrictive(*licenses: str) -> str:
    """The most restrictive of the given values; "unknown" when none is given."""
    if not licenses:
        return "unknown"
    return max(licenses, key=RESTRICTIVENESS.index)


def has_version(raw: str | None) -> bool:
    """True if the raw string carries a version number such as 4.0."""
    return bool(raw and re.search(r"\d\.\d", raw))


def is_admissible(license: str) -> bool:
    """True if documents under this licence may enter the corpus."""
    return license in ADMISSIBLE
