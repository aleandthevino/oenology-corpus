from pathlib import Path

from oenocorpus.collect.config import CollectionConfig, load_terms
from oenocorpus.collect.relevance import (
    decidable_before_fetch,
    find_terms,
    is_editorial_notice,
    judge,
)

TERMS = load_terms(Path("sources/enology-terms.txt"))

FERMENTATION = CollectionConfig(
    collection="mdpi-fermentation",
    label="F",
    via="crossref",
    relevance="enology-terms",
    issn="2311-5637",
    expected_title="Fermentation",
)
OENO = CollectionConfig(
    collection="oeno-one",
    label="O",
    via="crossref",
    relevance="not-viticulture-only",
    issn="2494-1271",
    expected_title="OENO One",
)
EPMC = CollectionConfig(
    collection="epmc", label="E", via="europepmc", relevance="query", query="wine"
)


def _judge(cfg, **over):
    args = dict(
        title="T",
        abstract="",
        keywords=[],
        language="en",
        is_preprint=False,
        work_type="journal-article",
        terms=TERMS,
    )
    args.update(over)
    return judge(cfg, **args)


def test_word_boundary_phenology_is_not_enology():
    assert find_terms("Grapevine phenology under drought", TERMS) == []


def test_winemaking_does_not_count_as_wine():
    assert find_terms("winemaking", ["wine"]) == []


def test_hyphen_and_spaces():
    assert find_terms("malolactic-fermentation  of musts", TERMS) == ["malolactic fermentation"]


def test_case_insensitive():
    assert "oenology" in find_terms("OENOLOGY today", TERMS)


def test_terms_returned_in_list_order():
    assert find_terms("wines and winemaking", TERMS) == ["winemaking", "wines"]


def test_fermentation_kimchi_excluded():
    v = _judge(FERMENTATION, title="Lactic bacteria in kimchi", abstract="Cabbage and salt.")
    assert (v.keep, v.code) == (False, "relevance")


def test_fermentation_wine_kept():
    v = _judge(FERMENTATION, title="Yeast in wine fermentation", abstract="x")
    assert (v.keep, v.code) == (True, "keep")
    assert "wine fermentation" in v.matched


def test_oeno_one_viticulture_only_excluded():
    v = _judge(OENO, title="Leaf removal and berry sunburn", abstract="Canopy trials.")
    assert (v.keep, v.code) == (False, "relevance")
    assert "sola viticoltura" in v.reason


def test_oeno_one_keyword_saves_it():
    v = _judge(
        OENO, title="Leaf removal and berry sunburn", abstract="Canopy.", keywords=["vinification"]
    )
    assert (v.keep, v.code) == (True, "keep")


def test_keyword_not_glued_to_abstract():
    assert _judge(OENO, abstract="about win", keywords=["e"]).keep is False
    assert _judge(OENO, abstract="about the", keywords=["wine"]).keep is True


def test_oeno_one_french_title_kept():
    v = _judge(OENO, title="Taille de la vigne", language="fr")
    assert (v.keep, v.code) == (True, "keep-non-english")


def test_preprint_excluded_first():
    v = _judge(EPMC, title="Correction: wine", is_preprint=True, work_type="posted-content")
    assert (v.keep, v.code) == (False, "preprint")


def test_editorial_notice():
    v = _judge(FERMENTATION, title="Correction: Wine yeast strains", abstract="wine")
    assert (v.keep, v.code) == (False, "notice")
    assert is_editorial_notice("  ERRATUM to something")
    assert not is_editorial_notice("A correction factor for wine")


def test_crossref_non_article_type():
    v = _judge(OENO, title="Wine", work_type="book-chapter")
    assert (v.keep, v.code) == (False, "type")
    assert "book-chapter" in v.reason


def test_query_rule_keeps():
    v = _judge(EPMC, title="Anything", work_type="research-article")
    assert (v.keep, v.code) == (True, "keep")


def test_decidable_before_fetch():
    assert decidable_before_fetch(FERMENTATION, "") is False
    assert decidable_before_fetch(FERMENTATION, "abstract") is True
    assert decidable_before_fetch(EPMC, "") is True
    assert decidable_before_fetch(OENO, "abstract") is False


def test_notice_prefix_must_be_followed_by_notice_marker():
    for title in (
        "Correction: X",
        "Correction to: X",
        "Erratum",
        "Corrigendum to X",
        "Retraction notice: X",
        "Retracted: X",
        "Expression of Concern: X",
        "Erratum - X",
    ):
        assert is_editorial_notice(title), title
    for title in (
        "Correction of wine faults by fining",
        "Corrections in must acidity",
        "Retraction of grape skins during pressing",
    ):
        assert not is_editorial_notice(title), title
