from pathlib import Path

from oenocorpus.collect.doclicense import (
    PAGE_SOURCE, decide_license, read_jats_licenses, read_license_element, read_page_licenses,
)
from oenocorpus.licenses import normalize_license
from oenocorpus.xmlsafe import parse_xml

FIX = Path(__file__).parent / "fixtures"
BY4 = "https://creativecommons.org/licenses/by/4.0/"
BY3 = "https://creativecommons.org/licenses/by/3.0/"
NC4 = "https://creativecommons.org/licenses/by-nc/4.0/"
PAGE_URL = "https://example.org/article/view/1"


def jats(name):
    return parse_xml((FIX / "jats" / name).read_bytes())


def page(name):
    return read_page_licenses((FIX / "html" / name).read_bytes())


def test_reads_article_licenses_in_order_ignoring_figures():
    assert read_jats_licenses(jats("license_variants.xml")) == [
        BY4, NC4, "Creative Commons Attribution 4.0 International"]


def test_no_license_element_gives_empty_list():
    root = parse_xml(b"<article><front><article-meta><permissions/></article-meta></front></article>")
    assert read_jats_licenses(root) == []


def test_default_namespace_and_ns2_prefix():
    assert read_jats_licenses(jats("license_namespaced.xml")) == [BY4]


def test_unreadable_license_element_is_empty_string():
    root = parse_xml(
        b"<article><front><article-meta><permissions><license><license-p/></license>"
        b"</permissions></article-meta></front></article>")
    assert read_jats_licenses(root) == [""]


def test_license_p_ext_link_and_text():
    root = parse_xml(
        b'<article xmlns:xlink="http://www.w3.org/1999/xlink"><license>'
        b'<license-p>Open: <ext-link xlink:href="https://creativecommons.org/licenses/by/4.0/">x</ext-link>'
        b"</license-p></license></article>")
    assert read_license_element(root[0]) == BY4


def test_figure_license_read_by_element():
    root = jats("license_variants.xml")
    figure = root.find("body/fig/permissions/license")
    assert read_license_element(figure) == "https://example.com/all-rights"


def test_page_takes_only_licence_url_dc_rights():
    assert page("article_page.html") == ["https://creativecommons.org/licenses/by/4.0"]


def test_page_without_dc_rights_is_empty():
    assert page("page_no_rights.html") == []


def test_page_nc_lowercase_name_unclosed_tag():
    values = page("page_nc.html")
    assert values == [NC4]
    assert normalize_license(values[0]) == "CC-BY-NC-4.0"


def test_page_garbage_does_not_raise():
    html = b"\xff<html><meta name=DC.Rights content=https://creativecommons.org/licenses/by/4.0><p>"
    assert read_page_licenses(html) == ["https://creativecommons.org/licenses/by/4.0"]


def test_page_licence_decides_with_crossref():
    d = decide_license(BY4, "Crossref", page("article_page.html"), f"{PAGE_SOURCE} ({PAGE_URL})")
    assert d.license == "CC-BY-4.0"
    assert d.mismatch is None
    assert d.evidence.startswith(PAGE_SOURCE) and PAGE_URL in d.evidence


def test_api_silent_document_decides():
    d = decide_license(None, "Crossref", [BY4], "JATS")
    assert (d.license, d.mismatch) == ("CC-BY-4.0", None)


def test_api_silent_page_decides():
    d = decide_license(None, "Crossref", page("article_page.html"), f"{PAGE_SOURCE} ({PAGE_URL})")
    assert (d.license, d.mismatch) == ("CC-BY-4.0", None)


def test_versionless_api_same_family_document_wins():
    d = decide_license("cc by", "Europe PMC", [BY3], "JATS")
    assert (d.license, d.mismatch) == ("CC-BY-3.0", None)


def test_api_nc_document_by_most_restrictive():
    d = decide_license(NC4, "Crossref", [BY4], "JATS")
    assert d.license == "CC-BY-NC-4.0"
    assert d.mismatch == {
        "api_license": "CC-BY-NC-4.0", "api_raw": NC4, "api_source": "Crossref",
        "document_license": "CC-BY-4.0", "document_raw": [BY4], "document_source": "JATS",
        "chosen": "CC-BY-NC-4.0",
    }


def test_document_nc_api_by():
    d = decide_license(BY4, "Crossref", [NC4], "JATS")
    assert d.license == "CC-BY-NC-4.0"
    assert d.mismatch["chosen"] == "CC-BY-NC-4.0"


def test_document_unreadable_api_by():
    d = decide_license(BY4, "Crossref", [], "JATS")
    assert d.license == "unknown"
    assert d.mismatch["document_license"] == "unknown"


def test_versioned_api_different_version_is_mismatch():
    d = decide_license(BY4, "Crossref", [BY3], "JATS")
    assert d.license == "CC-BY-3.0"
    assert d.mismatch is not None


def test_two_document_licenses_take_most_restrictive():
    d = decide_license(None, "Crossref", [BY4, NC4], "JATS")
    assert (d.license, d.mismatch) == ("CC-BY-NC-4.0", None)


def test_evidence_prefers_document():
    assert decide_license(BY4, "Crossref", [BY3], "JATS").evidence == f"JATS: {BY3}"
    assert decide_license(BY4, "Crossref", [], "JATS").evidence == f"Crossref: {BY4}"
    assert decide_license(None, "Crossref", [], "JATS").evidence == "nessuna licenza dichiarata"
