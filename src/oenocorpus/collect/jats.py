"""JATS article to the pieces of a corpus record: sections, tables, metadata.

Elements are matched on their local name, so JATS with or without a default
namespace reads the same. The text is never reworded: only whitespace is squeezed.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from oenocorpus.collect.doclicense import read_jats_licenses, read_license_element
from oenocorpus.collect.tables import table_to_markdown
from oenocorpus.licenses import is_admissible, normalize_license
from oenocorpus.xmlsafe import XmlError, parse_xml

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

_SKIPPED = {"back", "front", "ref-list", "supplementary-material", "fn-group", "ack", "title", "label"}
_BLOCKS = {"p", "disp-quote", "def-item", "statement"}
_FORMULAS = {"inline-formula", "disp-formula"}
# Inside running text, what is skipped as a block is also kept out of the text. Labels and
# titles stay (they can be part of a sentence); figures and tables go back to the reader.
_EXCLUDED_IN_TEXT = (_SKIPPED - {"title", "label"}) | {"fn", "fig", "table-wrap"}


@dataclass
class JatsDocument:
    title: str
    language: str | None
    article_type: str | None
    abstract: str
    keywords: list[str]
    license_raws: list[str]
    sections: list[dict]
    tables: list[str]
    dropped: list[str]
    has_body: bool


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _children(element: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in element if _name(c) == name]


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _raw(element: ET.Element, found: list[ET.Element] | None = None) -> str:
    """Text of an element; formulas give their TeX when they have it.

    Excluded descendants (figures, tables, notes, ...) add no text; they are appended to
    `found`, in document order, when given. Their tail text stays.
    """
    if _name(element) in _FORMULAS:
        tex = next((e for e in element.iter() if _name(e) == "tex-math"), None)
        if tex is not None:
            return "".join(tex.itertext())
        return "".join(element.itertext())
    parts = [element.text or ""]
    for child in element:
        if _name(child) in _EXCLUDED_IN_TEXT:
            if found is not None:
                found.append(child)
        else:
            parts.append(_raw(child, found))
        parts.append(child.tail or "")
    return "".join(parts)


def _text(element: ET.Element, found: list[ET.Element] | None = None) -> str:
    return _squeeze(_raw(element, found))


def _joined_children(element: ET.Element) -> str:
    """Children's text joined by a space; the element's own text if it has no children."""
    parts = [t for t in (_text(c) for c in element) if t]
    return " ".join(parts) if parts else _text(element)


def _foreign_license(element: ET.Element) -> str | None:
    """Normalized licence of the element's own `permissions`, if not admissible."""
    for permissions in _children(element, "permissions"):
        for lic in _children(permissions, "license"):
            normalized = normalize_license(read_license_element(lic))
            if not is_admissible(normalized):
                return normalized
    return None


class _Reader:
    def __init__(self) -> None:
        self.sections: list[dict] = []
        self.tables: list[str] = []
        self.dropped: list[str] = []

    def figure(self, fig: ET.Element) -> str | None:
        foreign = _foreign_license(fig)
        if foreign:
            self.dropped.append(f"figura con licenza propria {foreign}: {fig.get('id') or '?'}")
            return None
        label = next((_text(e) for e in _children(fig, "label")), "")
        caption = next((_joined_children(e) for e in _children(fig, "caption")), "")
        return ". ".join(p for p in (label, caption) if p) or None

    def table(self, wrap: ET.Element) -> None:
        identifier = wrap.get("id") or "?"
        foreign = _foreign_license(wrap)
        if foreign:
            self.dropped.append(f"tabella con licenza propria {foreign}: {identifier}")
            return
        markdown = table_to_markdown(wrap)
        if markdown is None:
            self.dropped.append(f"tabella solo immagine: {identifier}")
        else:
            self.tables.append(markdown)

    def special(self, element: ET.Element, blocks: list[str]) -> None:
        """A figure or a table: same treatment wherever it sits."""
        if _name(element) == "table-wrap":
            self.table(element)
        elif _name(element) == "fig" and (text := self.figure(element)) is not None:
            blocks.append(text)

    def walk(self, container: ET.Element, blocks: list[str], nested: list[ET.Element]) -> None:
        """Collect the blocks directly in `container`; `sec` children are queued in `nested`."""
        for child in container:
            name = _name(child)
            if name == "sec":
                nested.append(child)
            elif name in _SKIPPED:
                continue
            elif name in ("table-wrap", "fig"):
                self.special(child, blocks)
            elif name == "list-item" or name in _BLOCKS or name in _FORMULAS:
                found: list[ET.Element] = []
                if text := _text(child, found):
                    blocks.append(text)
                for element in found:  # figures and tables met inside the running text
                    self.special(element, blocks)
            else:
                self.walk(child, blocks, nested)

    def section(self, container: ET.Element, path: list[str]) -> None:
        title = next((_text(t) for t in _children(container, "title")), "")
        if title and _name(container) == "sec":
            path = [*path, title]
        blocks: list[str] = []
        nested: list[ET.Element] = []
        self.walk(container, blocks, nested)
        if blocks:
            self.sections.append({"heading": " > ".join(path), "text": "\n\n".join(blocks)})
        for sec in nested:
            self.section(sec, path)


def _abstract(meta: ET.Element) -> str:
    paragraphs: list[str] = []
    for abstract in _children(meta, "abstract"):
        found = [t for t in (_text(p) for p in abstract.iter() if _name(p) == "p") if t]
        paragraphs += found or ([_text(abstract)] if _text(abstract) else [])
    return "\n\n".join(paragraphs)


def parse_jats(data: bytes) -> JatsDocument:
    root = parse_xml(data)
    if _name(root) != "article":
        raise XmlError(f"XML non JATS: radice <{_name(root)}>")
    try:
        return _parse(root)
    except RecursionError as exc:
        raise XmlError("XML troppo annidato") from exc


def _parse(article: ET.Element) -> JatsDocument:
    meta = next((m for f in _children(article, "front") for m in _children(f, "article-meta")), None)
    title, abstract, keywords = "", "", []
    if meta is not None:
        title = next(
            (_text(t) for g in _children(meta, "title-group") for t in _children(g, "article-title")), ""
        )
        abstract = _abstract(meta)
        # every language (the relevance filter needs them), once each, in document order
        keywords = list(dict.fromkeys(k for k in (_text(e) for e in meta.iter() if _name(e) == "kwd") if k))

    reader = _Reader()
    if abstract:
        reader.sections.append({"heading": "Abstract", "text": abstract})
    body = next(iter(_children(article, "body")), None)
    if body is not None:
        reader.section(body, [])
    body_sections = reader.sections[1 if abstract else 0:]  # only sections with text are emitted
    has_body = body is not None and bool(body_sections or reader.tables)
    return JatsDocument(
        title=title,
        language=article.get(XML_LANG),
        article_type=article.get("article-type"),
        abstract=abstract,
        keywords=keywords,
        license_raws=read_jats_licenses(article),
        sections=reader.sections,
        tables=reader.tables,
        dropped=reader.dropped,
        has_body=has_body,
    )
