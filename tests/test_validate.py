import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from oenocorpus.licenses import LICENSES
from oenocorpus.units import UNITS
from oenocorpus.validate import normalize_doi, validate_repo

FIXTURE = Path(__file__).parent / "fixtures" / "ok"
SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"

REGISTRY = "sources/registry.jsonl"
DOC = "corpus/ok/10.1234-ab.1.jsonl"
FACTS = "facts/alcoholic-fermentation.jsonl"


@pytest.fixture
def ok_repo(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    return root


def read(root, rel):
    lines = (root / rel).read_text(encoding="utf-8").split("\n")
    return [json.loads(line) for line in lines if line.strip()]


def write(root, rel, records):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


def edit(root, rel, index, **changes):
    records = read(root, rel)
    for key, value in changes.items():
        if value is None:
            records[index].pop(key, None)
        else:
            records[index][key] = value
    write(root, rel, records)


def assert_error(errors, *needles):
    assert any(all(n in e for n in needles) for e in errors), errors


def test_valid_repo_has_no_errors(ok_repo):
    assert validate_repo(ok_repo) == []


def test_empty_repo_is_valid(tmp_path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "registry.jsonl").write_text("")
    assert validate_repo(tmp_path) == []


def test_schema_violation(ok_repo):
    edit(ok_repo, REGISTRY, 0, title=None)
    assert_error(validate_repo(ok_repo), "registry.jsonl", "10.1234/ab.1", "title")


def test_source_needs_doi_or_url(ok_repo):
    edit(ok_repo, REGISTRY, 1, doi=None)
    assert_error(validate_repo(ok_repo), "registry.jsonl", "ref-only-1")


def test_unknown_field_is_rejected(ok_repo):
    edit(ok_repo, FACTS, 0, surprise="x")
    assert_error(validate_repo(ok_repo), "alcoholic-fermentation.jsonl", "f-0001", "surprise")


def test_in_corpus_requires_admissible_license(ok_repo):
    edit(ok_repo, REGISTRY, 0, license="CC-BY-NC-4.0")
    assert_error(validate_repo(ok_repo), "registry.jsonl", "10.1234/ab.1", "CC-BY-NC-4.0")


def test_eu_reuse_is_rejected_for_in_corpus(ok_repo):
    edit(ok_repo, REGISTRY, 0, license="eu-reuse")
    assert_error(validate_repo(ok_repo), "registry.jsonl", "10.1234/ab.1", "eu-reuse")


def test_in_corpus_requires_license_evidence(ok_repo):
    edit(ok_repo, REGISTRY, 0, license_evidence=None)
    assert_error(validate_repo(ok_repo), "registry.jsonl", "10.1234/ab.1", "license_evidence")


def test_corpus_doc_must_be_in_registry_with_in_corpus_true(ok_repo):
    edit(ok_repo, REGISTRY, 0, in_corpus=False)
    assert_error(validate_repo(ok_repo), "10.1234-ab.1.jsonl", "10.1234/ab.1", "in_corpus")
    edit(ok_repo, DOC, 0, source_id="not-in-registry")
    assert_error(validate_repo(ok_repo), "10.1234-ab.1.jsonl", "not-in-registry")


def test_corpus_doc_license_must_be_admissible(ok_repo):
    edit(ok_repo, DOC, 0, license="CC-BY-NC-4.0")
    assert_error(validate_repo(ok_repo), "10.1234-ab.1.jsonl", "10.1234/ab.1", "CC-BY-NC-4.0")


def test_duplicate_doi(ok_repo):
    edit(ok_repo, REGISTRY, 0, doi="10.1234/AB.1")
    edit(ok_repo, REGISTRY, 1, doi="https://doi.org/10.1234/ab.1 ")
    assert_error(validate_repo(ok_repo), "registry.jsonl", "ref-only-1", "10.1234/ab.1")


def test_fact_points_to_missing_source(ok_repo):
    edit(ok_repo, FACTS, 1, source_id="missing")
    assert_error(validate_repo(ok_repo), "alcoholic-fermentation.jsonl", "f-0002", "missing")


def test_quote_matches_ignoring_whitespace(ok_repo):
    edit(ok_repo, DOC, 0, sections=[{"heading": "Results", "text": "Dose: 25 g/hL\n  of DAP"}])
    edit(ok_repo, FACTS, 0, quote="25 g/hL of DAP")
    assert validate_repo(ok_repo) == []


def test_quote_is_searched_in_tables(ok_repo):
    edit(ok_repo, FACTS, 0, quote="| 25 g/hL | complete |")
    assert validate_repo(ok_repo) == []


def test_quote_with_changed_digit_fails(ok_repo):
    edit(ok_repo, DOC, 0, sections=[{"heading": "Results", "text": "Dose: 25 g/hL\n  of DAP"}])
    edit(ok_repo, FACTS, 0, quote="35 g/hL of DAP")
    assert_error(validate_repo(ok_repo), "alcoholic-fermentation.jsonl", "f-0001", "quote")


def test_quote_forbidden_for_reference_only_source(ok_repo):
    edit(ok_repo, FACTS, 1, quote="some words")
    assert_error(validate_repo(ok_repo), "alcoholic-fermentation.jsonl", "f-0002", "quote")


def test_quote_over_300_characters_fails(ok_repo):
    text = "x" * 400
    edit(ok_repo, DOC, 0, sections=[{"heading": "Results", "text": text}])
    edit(ok_repo, FACTS, 0, quote=text)
    assert_error(validate_repo(ok_repo), "f-0001", "quote")


def test_unit_not_in_closed_list(ok_repo):
    edit(ok_repo, FACTS, 0, quantity={"parameter": "DAP dose", "value": 25, "unit": "gr/q.le"})
    assert_error(validate_repo(ok_repo), "alcoholic-fermentation.jsonl", "f-0001", "gr/q.le")


def test_file_over_50mb(ok_repo):
    big = ok_repo / "corpus" / "ok" / "big.jsonl"
    with big.open("wb") as f:
        f.truncate(50 * 1024 * 1024 + 1)  # sparse: no real disk use
    assert_error(validate_repo(ok_repo), "big.jsonl", "50 MB")


def test_blank_lines_and_trailing_newline_are_ignored(ok_repo):
    path = ok_repo / REGISTRY
    path.write_text("\n" + path.read_text().replace("\n", "\n\n") + "\n\n")
    assert validate_repo(ok_repo) == []


def test_invalid_json_line_reports_line_number(ok_repo):
    path = ok_repo / REGISTRY
    path.write_text(path.read_text() + "{not json\n")
    assert_error(validate_repo(ok_repo), "registry.jsonl", "3")


@pytest.mark.parametrize("raw", [
    "10.1234/AB.1",
    " https://doi.org/10.1234/ab.1 ",
    "http://dx.doi.org/10.1234/AB.1",
    "doi:10.1234/Ab.1",
])
def test_normalize_doi(raw):
    assert normalize_doi(raw) == "10.1234/ab.1"


def test_schema_license_enum_matches_module():
    for name in ("source", "document"):
        schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text())
        assert set(schema["properties"]["license"]["enum"]) == LICENSES


def test_units_list():
    assert "g/hL" in UNITS and "°C" in UNITS and len(UNITS) == 21


def test_cli_exit_codes(ok_repo):
    cmd = [sys.executable, "-m", "oenocorpus.validate", str(ok_repo)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode == 0
    edit(ok_repo, REGISTRY, 0, title=None)
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 1
    assert "registry.jsonl" in result.stdout
