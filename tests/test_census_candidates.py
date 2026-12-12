import json
from pathlib import Path

import pytest

from oenocorpus.census.candidates import load_candidates
from oenocorpus.census.http import CensusError

GOOD_CROSSREF = {"source_id": "a", "label": "A", "via": "crossref",
                 "issn": "1111-1111", "expected_title": "A"}
GOOD_EPMC = {"source_id": "b", "label": "B", "via": "europepmc", "query": "wine"}


def write(tmp_path, data):
    path = tmp_path / "candidates.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def test_valid_file_loads(tmp_path):
    assert load_candidates(write(tmp_path, [GOOD_CROSSREF, GOOD_EPMC])) == [GOOD_CROSSREF, GOOD_EPMC]


@pytest.mark.parametrize("data, expected", [
    (["x"], ["voce 1"]),
    ([GOOD_CROSSREF, {**GOOD_EPMC, "via": "ftp"}], ["voce 2", "ftp", "b"]),
    ([{k: v for k, v in GOOD_CROSSREF.items() if k != "issn"}], ["voce 1", "issn", "a"]),
    ([{k: v for k, v in GOOD_CROSSREF.items() if k != "expected_title"}], ["expected_title"]),
    ([{k: v for k, v in GOOD_EPMC.items() if k != "query"}], ["voce 1", "query", "b"]),
    ([{k: v for k, v in GOOD_EPMC.items() if k != "source_id"}], ["voce 1", "senza source_id"]),
    ([{**GOOD_EPMC, "label": ""}], ["label", "b"]),
    ([GOOD_CROSSREF, {**GOOD_EPMC, "source_id": "a"}], ["voce 2", "a", "ripetuto"]),
    ({"source_id": "a"}, ["elenco"]),
])
def test_malformed_entry_names_file_position_and_source(tmp_path, data, expected):
    path = write(tmp_path, data)
    with pytest.raises(CensusError) as err:
        load_candidates(path)
    message = str(err.value)
    assert path.name in message
    for fragment in expected:
        assert fragment in message
    assert "\n" not in message


def test_broken_json_names_the_line(tmp_path):
    path = write(tmp_path, '[\n  {"source_id": "a",\n]')
    with pytest.raises(CensusError, match="riga 3") as err:
        load_candidates(path)
    assert path.name in str(err.value)


def test_real_candidates_file_loads():
    assert len(load_candidates(Path("sources/candidates.json"))) == 6
