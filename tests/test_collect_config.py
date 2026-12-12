import json
from pathlib import Path

import pytest

from oenocorpus.census.europepmc import ENOLOGY_QUERY
from oenocorpus.collect.config import (
    EXCLUDED_COLLECTIONS,
    CollectionConfig,
    ConfigError,
    get_config,
    load_collection_config,
    load_terms,
)

REAL = Path("sources/collection.json")


def _write(tmp_path: Path, entries: list) -> Path:
    path = tmp_path / "collection.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def _journal(collection: str = "a-journal", **over) -> dict:
    entry = {
        "collection": collection,
        "label": "A journal",
        "via": "crossref",
        "issn": "1234-5678",
        "expected_title": "A journal",
        "relevance": "enology-terms",
    }
    entry.update(over)
    return entry


def _epmc(**over) -> dict:
    entry = {
        "collection": "epmc",
        "label": "Europe PMC",
        "via": "europepmc",
        "query": "wine",
        "relevance": "query",
    }
    entry.update(over)
    return entry


def test_real_config_loads_in_order():
    configs = load_collection_config(REAL)
    assert [c.collection for c in configs] == [
        "oeno-one",
        "ives-technical-reviews",
        "mdpi-fermentation",
        "mdpi-beverages",
        "europepmc-oa-enology",
    ]
    assert isinstance(configs[0], CollectionConfig)


def test_bio_web_is_never_collected(tmp_path):
    path = _write(tmp_path, [_journal("bio-web-of-conferences")])
    with pytest.raises(ConfigError, match="bio-web-of-conferences"):
        load_collection_config(path)
    assert "bio-web-of-conferences" in EXCLUDED_COLLECTIONS


def test_real_config_has_no_bio_web():
    collections = {c.collection for c in load_collection_config(REAL)}
    assert not collections & EXCLUDED_COLLECTIONS


def test_europepmc_query_equals_census_query():
    cfg = get_config(load_collection_config(REAL), "europepmc-oa-enology")
    assert cfg.query == ENOLOGY_QUERY


def test_europepmc_must_be_last(tmp_path):
    path = _write(tmp_path, [_epmc(), _journal()])
    with pytest.raises(ConfigError, match="ultima"):
        load_collection_config(path)


def test_missing_issn_named(tmp_path):
    entry = _journal()
    del entry["issn"]
    with pytest.raises(ConfigError) as err:
        load_collection_config(_write(tmp_path, [entry]))
    assert "voce 1" in str(err.value)
    assert "issn" in str(err.value)
    assert "a-journal" in str(err.value)


def test_unknown_relevance_named(tmp_path):
    path = _write(tmp_path, [_journal(), _journal("second", relevance="vibes")])
    with pytest.raises(ConfigError) as err:
        load_collection_config(path)
    assert "voce 2" in str(err.value)
    assert "vibes" in str(err.value)


def test_unknown_via_named(tmp_path):
    with pytest.raises(ConfigError, match="via"):
        load_collection_config(_write(tmp_path, [_journal(via="scraping")]))


def test_duplicate_collection_named(tmp_path):
    path = _write(tmp_path, [_journal(), _journal()])
    with pytest.raises(ConfigError, match="ripetuto"):
        load_collection_config(path)


def test_get_config_missing():
    configs = load_collection_config(REAL)
    with pytest.raises(ConfigError, match="nope"):
        get_config(configs, "nope")


def test_real_terms_file():
    terms = load_terms(Path("sources/enology-terms.txt"))
    for term in (
        "winemaking",
        "oenology",
        "enology",
        "wine fermentation",
        "grape must",
        "malolactic fermentation",
        "wine yeast",
        "wine stabilization",
        "wine fining",
        "wine",
    ):
        assert term in terms


def test_terms_reject_uppercase_and_empty(tmp_path):
    bad = tmp_path / "t.txt"
    bad.write_text("# c\n\nWine\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Wine"):
        load_terms(bad)
    empty = tmp_path / "e.txt"
    empty.write_text("# solo commenti\n\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="vuoto"):
        load_terms(empty)
