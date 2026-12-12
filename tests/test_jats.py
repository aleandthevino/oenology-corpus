from pathlib import Path

import pytest

from oenocorpus.collect.jats import parse_jats
from oenocorpus.xmlsafe import XmlError

FIX = Path(__file__).parent / "fixtures" / "jats"


def read(name):
    return (FIX / name).read_bytes()


def test_sections_in_order():
    doc = parse_jats(read("article.xml"))
    assert [s["heading"] for s in doc.sections] == ["Abstract", "", "Introduction", "Results > Kinetics"]
    assert doc.sections[0]["text"] == "Short abstract about yeast assimilable nitrogen."
    assert doc.sections[2]["text"] == "First paragraph with a citation [1]."
    assert doc.sections[3]["text"] == "Fermentation ended after 12 d at 18 °C.\n\nFigure 1. CO2 release over time."


def test_bibliography_and_back_removed():
    doc = parse_jats(read("article.xml"))
    everything = [s["text"] for s in doc.sections] + doc.tables
    assert not any("must not appear" in text for text in everything)


def test_table_extracted():
    doc = parse_jats(read("article.xml"))
    assert doc.tables == ["Table 1. Doses tested.\n\n| Dose | Outcome |\n|---|---|\n| 25 g/hL | complete |"]
    assert not any("Doses tested" in s["text"] for s in doc.sections)


def test_third_party_figure_dropped():
    doc = parse_jats(read("article.xml"))
    assert not any("Borrowed picture" in s["text"] for s in doc.sections)
    assert any("f2" in d and "CC-BY-NC-4.0" in d for d in doc.dropped)


def test_metadata():
    doc = parse_jats(read("article.xml"))
    assert doc.title == "Test article on must nitrogen"
    assert doc.language == "en"
    assert doc.article_type == "research-article"
    assert doc.keywords == ["winemaking", "nitrogen"]
    assert doc.license_raws == ["https://creativecommons.org/licenses/by/4.0/"]
    assert doc.has_body is True


def test_no_body():
    doc = parse_jats(read("no_body.xml"))
    assert doc.has_body is False
    assert [s["heading"] for s in doc.sections] == ["Abstract"]


def test_abstract_only_body_empty():
    doc = parse_jats(read("abstract_only.xml"))
    assert doc.has_body is False
    assert [s["heading"] for s in doc.sections] == ["Abstract"]


def test_default_namespace():
    doc = parse_jats(read("namespaced.xml"))
    assert doc.title == "Essai sur l'azote des mouts"
    assert [s["heading"] for s in doc.sections] == ["Abstract", "Introduction", "Resultats"]
    assert doc.keywords == ["vinification"] and doc.has_body is True
    assert not any("ne doit pas" in s["text"] for s in doc.sections)


def test_language_from_root_xml_lang():
    assert parse_jats(read("namespaced.xml")).language == "fr"
    assert parse_jats(read("no_body.xml")).language is None


def test_no_license_element_gives_empty_raws():
    assert parse_jats(read("namespaced.xml")).license_raws == []


def test_figure_license_via_ns2_prefix():
    doc = parse_jats(read("namespaced.xml"))
    assert not any("Image empruntee" in s["text"] for s in doc.sections)
    assert any("f9" in d and "CC-BY-NC-4.0" in d for d in doc.dropped)


def test_not_jats_root():
    with pytest.raises(XmlError, match="non JATS"):
        parse_jats(b"<html/>")


def test_text_not_rewritten():
    doc = parse_jats(read("article.xml"))
    words = "Fermentation ended after 12 d at 18 °C.".split()
    text = doc.sections[3]["text"].split()
    positions = [text.index(w) for w in words]
    assert positions == sorted(positions)


def test_formula_uses_tex_math_and_list_items_are_blocks():
    doc = parse_jats(
        b"<article><front><article-meta/></front><body><sec><title>M</title>"
        b"<p>Value <inline-formula><alternatives><tex-math>x^2</tex-math><mml>junk</mml>"
        b"</alternatives></inline-formula> here.</p>"
        b"<list><list-item><p>one</p></list-item><list-item><p>two</p></list-item></list>"
        b"</sec></body></article>"
    )
    assert doc.sections[0]["text"] == "Value x^2 here.\n\none\n\ntwo"


def test_image_only_table_is_dropped_with_id():
    doc = parse_jats(
        b"<article><front><article-meta/></front><body><sec><title>T</title><p>text</p>"
        b'<table-wrap id="t9"><graphic/></table-wrap></sec></body></article>'
    )
    assert doc.tables == []
    assert doc.dropped == ["tabella solo immagine: t9"]


def test_deeply_nested_xml_is_refused_not_crashed():
    depth = 5000
    data = b"<article><body>" + b"<sec>" * depth + b"<p>x</p>" + b"</sec>" * depth + b"</body></article>"
    try:
        doc = parse_jats(data)
    except XmlError:
        return
    assert doc.has_body
