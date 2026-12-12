"""Safe XML parsing for documents from the network: size cap, no entities, no external references."""

import xml.etree.ElementTree as ET

import defusedxml
from defusedxml import ElementTree as SafeET

MAX_XML_BYTES = 20 * 1024 * 1024


class XmlError(Exception):
    """The XML cannot be read safely."""


def parse_xml(data: bytes, max_bytes: int = MAX_XML_BYTES) -> ET.Element:
    if len(data) > max_bytes:
        raise XmlError(f"XML oltre {max_bytes} byte")
    try:
        return SafeET.fromstring(data, forbid_dtd=False, forbid_entities=True, forbid_external=True)
    except defusedxml.DefusedXmlException as exc:
        raise XmlError(f"XML rifiutato: {exc}") from exc
    except ET.ParseError as exc:
        raise XmlError(f"XML malformato: {exc}") from exc
