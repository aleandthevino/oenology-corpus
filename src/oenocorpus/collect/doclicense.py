"""Licence read from the document itself, and the document/API decision.

The licence declared by an API alone never admits a text: the document (JATS)
or the article page must declare it too.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from xml.etree.ElementTree import Element

from oenocorpus.licenses import has_version, most_restrictive, normalize_license

XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
PAGE_SOURCE = "pagina dell'articolo (DC.Rights)"

_LICENSE_URL = re.compile(r"https?://(www\.)?creativecommons\.org/(licenses|publicdomain)/", re.I)


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(element: Element, name: str) -> list[Element]:
    return [c for c in element if _local(c.tag) == name]


def _text(element: Element) -> str:
    return " ".join("".join(element.itertext()).split())


def read_license_element(license: Element) -> str:
    """Raw value of a JATS `license` element, "" if it cannot be read."""
    for node in license.iter():
        if _local(node.tag) == "license_ref" and _text(node):
            return _text(node)
    href = (license.get(XLINK_HREF) or "").strip()
    if href:
        return href
    paragraphs = _children(license, "license-p")
    for paragraph in paragraphs:
        for node in paragraph.iter():
            if _local(node.tag) == "ext-link":
                href = (node.get(XLINK_HREF) or "").strip()
                if href:
                    return href
    for paragraph in paragraphs:
        if _text(paragraph):
            return _text(paragraph)
    return ""


def read_jats_licenses(article: Element) -> list[str]:
    """Raw licences of `article-meta/permissions` (not those of figures).

    `[]` only when there is no `license` element at all.
    """
    values: list[str] = []
    for front in _children(article, "front"):
        for meta in _children(front, "article-meta"):
            for permissions in _children(meta, "permissions"):
                values += [read_license_element(x) for x in _children(permissions, "license")]
    return values


class _RightsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.values: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        found = dict(attrs)
        if (found.get("name") or "").lower() != "dc.rights":
            return
        content = (found.get("content") or "").strip()
        if _LICENSE_URL.match(content) and content not in self.values:
            self.values.append(content)


def read_page_licenses(html: bytes) -> list[str]:
    """Licence URLs in the `DC.Rights` meta tags of an article page."""
    parser = _RightsParser()
    parser.feed(html.decode("utf-8", errors="replace"))
    parser.close()
    return parser.values


@dataclass(frozen=True)
class LicenseDecision:
    license: str
    evidence: str
    mismatch: dict | None


def decide_license(api_raw: str | None, api_source: str,
                   doc_raws: list[str], doc_source: str) -> LicenseDecision:
    """Decide the licence from what the document says and what the API says."""
    doc = most_restrictive(*(normalize_license(r) for r in doc_raws))
    if doc_raws:
        evidence = f"{doc_source}: {doc_raws[0]}"
    elif api_raw:
        evidence = f"{api_source}: {api_raw}"
    else:
        evidence = "nessuna licenza dichiarata"
    if not api_raw:
        return LicenseDecision(doc, evidence, None)
    api = normalize_license(api_raw)
    if api == doc:
        return LicenseDecision(doc, evidence, None)
    if not has_version(api_raw) and api.rsplit("-", 1)[0] == doc.rsplit("-", 1)[0]:
        return LicenseDecision(doc, evidence, None)
    chosen = most_restrictive(api, doc)
    mismatch = {
        "api_license": api,
        "api_raw": api_raw,
        "api_source": api_source,
        "document_license": doc,
        "document_raw": doc_raws,
        "document_source": doc_source,
        "chosen": chosen,
    }
    return LicenseDecision(chosen, evidence, mismatch)
