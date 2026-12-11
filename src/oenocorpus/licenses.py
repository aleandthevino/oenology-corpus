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
        if not match:
            return "unknown"
        elements, version = match.group(1), match.group(2) or "4.0"
        if _RESTRICTION.search(text[:match.start()] + " " + text[match.end():]):
            return "unknown"
    elements = re.sub(r"[\s-]+", "-", elements).upper()
    candidate = f"CC-{elements}-{version}"
    return candidate if candidate in LICENSES else "unknown"


def is_admissible(license: str) -> bool:
    """True if documents under this licence may enter the corpus."""
    return license in ADMISSIBLE
