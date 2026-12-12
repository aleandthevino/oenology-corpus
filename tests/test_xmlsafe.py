from pathlib import Path

import pytest

from oenocorpus.xmlsafe import XmlError, parse_xml

FIXTURES = Path(__file__).parent / "fixtures" / "xml"


def test_parses_jats_with_doctype():
    root = parse_xml((FIXTURES / "doctype.xml").read_bytes())
    assert root.tag == "article"


def test_malformed_raises_xml_error():
    with pytest.raises(XmlError):
        parse_xml((FIXTURES / "malformed.xml").read_bytes())


def test_entity_declarations_rejected():
    with pytest.raises(XmlError):
        parse_xml((FIXTURES / "entities.xml").read_bytes())


def test_oversized_rejected_before_parsing():
    with pytest.raises(XmlError, match="oltre"):
        parse_xml(b"<a>" + b"x" * 100 + b"</a>", max_bytes=50)
