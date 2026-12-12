import dataclasses
import json

import pytest

from oenocorpus.census import __main__ as cli
from oenocorpus.census.http import CensusError, SourceCount
from oenocorpus.census.report import UPPER_BOUND_SENTENCE, render_report

MIXED = {"CC-BY-4.0": 10, "CC-BY-NC-4.0": 3, "CC-BY-NC-ND-4.0": 2, "unknown": 1}


def make(source_id="s1", by_license=None, words=None, query="issn:1234", retrieved="2026-01-02"):
    by_license = MIXED if by_license is None else by_license
    return SourceCount(
        source_id=source_id,
        label=f"Fonte {source_id}",
        query=query,
        retrieved=retrieved,
        total=sum(by_license.values()),
        by_license=by_license,
        words_sampled=words,
        sample_size=30 if words else 0,
    )


def row_of(report: str, label: str) -> str:
    return next(line for line in report.splitlines() if line.startswith("|") and label in line)


def test_report_splits_admissible_nc_nd_other():
    row = row_of(render_report([make()], {}, "x"), "Fonte s1")
    assert "| 16 | 10 | 3 | 2 | 1 |" in row


def test_words_not_measured_is_written_not_estimated():
    row = row_of(render_report([make(words=None)], {}, "x"), "Fonte s1")
    assert "non misurato" in row
    assert "50.000" not in row
    assert "| — |" in row  # no estimate of admissible words


def test_estimated_words_only_from_measured():
    row = row_of(render_report([make(words=5000)], {}, "x"), "Fonte s1")
    assert "50.000" in row  # 10 admissible x 5000
    assert "5.000" in row  # mean words per document
    assert "non misurato" not in row


def test_totals_row_sums_sources_and_estimates_only_measured():
    a = make("a", words=5000)
    b = make("b", by_license={"CC-BY-4.0": 4, "all-rights-reserved": 6}, words=None)
    report = render_report([a, b], {}, "x")
    total = row_of(report, "Totale")
    assert "| 26 | 14 | 3 | 2 | 7 |" in total
    assert "50.000" in total  # b contributes no estimate


def test_failures_listed():
    report = render_report([make()], {"oeno-one": "ISSN 2494-1271: HTTP 503 after 4 attempts"}, "x")
    section = report.split("## Fonti fallite")[1].split("## ")[0]
    assert "oeno-one" in section
    assert "HTTP 503" in section
    assert "Fonte s1" in report  # the other sources are still reported


def test_no_failures_says_so():
    section = render_report([make()], {}, "x").split("## Fonti fallite")[1].split("## ")[0]
    assert "Nessuna" in section


def test_upper_bound_sentence_present():
    assert UPPER_BOUND_SENTENCE == (
        "I conteggi per rivista includono tutti gli articoli, non solo quelli di enologia; "
        "la query Europe PMC è per parole chiave e può sovrapporsi alle riviste elencate. "
        "I totali sono un limite superiore."
    )
    assert UPPER_BOUND_SENTENCE in render_report([make()], {}, "x")


def test_every_row_shows_query_and_date():
    a = make("a", query="issn:1111-1111", retrieved="2026-03-04")
    b = make("b", query="TITLE_ABS:(wine) AND OPEN_ACCESS:y", retrieved="2026-03-05")
    report = render_report([a, b], {}, "x")
    assert "issn:1111-1111" in row_of(report, "Fonte a")
    assert "2026-03-04" in row_of(report, "Fonte a")
    assert "TITLE_ABS:(wine) AND OPEN_ACCESS:y" in row_of(report, "Fonte b")
    assert "2026-03-05" in row_of(report, "Fonte b")


def test_query_with_pipe_does_not_break_the_table():
    row = row_of(render_report([make(query="a | b")], {}, "x"), "Fonte s1")
    assert "a \\| b" in row


def test_manual_notes_and_decisions_sections():
    report = render_report([make()], {}, "Nota di prova.")
    manual = report.split("## Verifiche manuali")[1].split("## ")[0]
    assert "Nota di prova." in manual
    decisions = report.split("## Decisioni per Ale")[1]
    assert "NC" in decisions and "ND" in decisions
    assert "1 GB" in decisions


# --- CLI -------------------------------------------------------------------

CANDIDATES = [
    {"source_id": "journal-a", "label": "Rivista A", "via": "crossref",
     "issn": "1111-1111", "expected_title": "Rivista A"},
    {"source_id": "epmc", "label": "Europe PMC test", "via": "europepmc", "query": "wine"},
]


@pytest.fixture
def root(tmp_path, monkeypatch):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "candidates.json").write_text(json.dumps(CANDIDATES))
    monkeypatch.setenv("OENOCORPUS_MAILTO", "tester@example.com")
    return tmp_path


def fake_journal(client, issn, expected_title, from_year=None, **kw):
    # like the real client: source_id is the ISSN, label is the title found
    return SourceCount(issn, "Titolo da Crossref", f"issn:{issn}", "2026-01-02", 4,
                       {"CC-BY-4.0": 4})


def fake_query(client, source_id, label, query, **kw):
    return SourceCount(source_id, label, query, "2026-01-02", 2, {"CC-BY-4.0": 2},
                       words_sampled=1000, sample_size=2)


def test_cli_writes_files_and_exits_zero(root, monkeypatch):
    monkeypatch.setattr(cli, "count_journal", fake_journal)
    monkeypatch.setattr(cli, "count_query", fake_query)
    assert cli.main([], root=root) == 0
    data = json.loads((root / "docs" / "census-data.json").read_text())
    assert [d["source_id"] for d in data] == ["journal-a", "epmc"]  # reassigned from candidates
    assert data[0]["label"] == "Rivista A"
    report = (root / "docs" / "census.md").read_text()
    assert "Rivista A" in report
    assert "Non ancora eseguite." in report


def test_cli_exits_one_but_writes_report_when_a_source_fails(root, monkeypatch):
    def failing(client, issn, expected_title, from_year=None, **kw):
        raise CensusError("ISSN 1111-1111: HTTP 503 after 4 attempts")

    monkeypatch.setattr(cli, "count_journal", failing)
    monkeypatch.setattr(cli, "count_query", fake_query)
    assert cli.main([], root=root) == 1
    report = (root / "docs" / "census.md").read_text()
    section = report.split("## Fonti fallite")[1].split("## ")[0]
    assert "journal-a" in section and "HTTP 503" in section
    assert "Europe PMC test" in report
    data = json.loads((root / "docs" / "census-data.json").read_text())
    assert [d["source_id"] for d in data] == ["epmc"]


def test_warnings_section_sits_between_title_and_sources():
    report = render_report([make()], {}, "x", warnings="Attenzione: BIO Web.")
    assert "## Avvertenze" in report
    assert report.index("# Censimento") < report.index("## Avvertenze") < report.index("## Fonti\n")
    assert "Attenzione: BIO Web." in report.split("## Avvertenze")[1].split("## Fonti")[0]


def test_no_warnings_no_section():
    assert "## Avvertenze" not in render_report([make()], {}, "x")
    assert "## Avvertenze" not in render_report([make()], {}, "x", warnings="  \n")


def test_sample_size_shown_next_to_word_average():
    row = row_of(render_report([make(words=7812)], {}, "x"), "Fonte s1")
    assert "7.812 (campione: 30)" in row


def test_cli_renders_warnings_file(root, monkeypatch):
    monkeypatch.setattr(cli, "count_journal", fake_journal)
    monkeypatch.setattr(cli, "count_query", fake_query)
    (root / "docs").mkdir()
    (root / "docs" / "census-warnings.md").write_text("Avviso di prova.")
    assert cli.main([], root=root) == 0
    assert "Avviso di prova." in (root / "docs" / "census.md").read_text().split("## Fonti\n")[0]


def test_cli_from_data_rerenders_without_network(root, monkeypatch):
    def no_network(*a, **kw):
        raise AssertionError("network used")

    monkeypatch.setattr(cli, "make_client", no_network)
    monkeypatch.setattr(cli, "count_journal", no_network)
    monkeypatch.setattr(cli, "count_query", no_network)
    monkeypatch.delenv("OENOCORPUS_MAILTO")
    (root / "docs").mkdir()
    data = [dataclasses.asdict(make("saved", words=1000))]
    (root / "docs" / "census-data.json").write_text(json.dumps(data))
    (root / "docs" / "census-manual-notes.md").write_text("Nota salvata.")
    (root / "docs" / "census-warnings.md").write_text("Avviso salvato.")
    assert cli.main(["--from-data"], root=root) == 0
    report = (root / "docs" / "census.md").read_text()
    assert "Fonte saved" in report and "Nota salvata." in report and "Avviso salvato." in report
    assert json.loads((root / "docs" / "census-data.json").read_text()) == data


def test_cli_from_data_without_saved_data_exits_two(root, capsys):
    assert cli.main(["--from-data"], root=root) == 2
    assert "census-data.json" in capsys.readouterr().err


def test_cli_missing_mailto_is_one_line_exit_two(root, monkeypatch, capsys):
    monkeypatch.delenv("OENOCORPUS_MAILTO")
    assert cli.main([], root=root) == 2
    err = capsys.readouterr().err.strip()
    assert "OENOCORPUS_MAILTO" in err and "\n" not in err


def test_cli_reads_manual_notes_file_if_present(root, monkeypatch):
    monkeypatch.setattr(cli, "count_journal", fake_journal)
    monkeypatch.setattr(cli, "count_query", fake_query)
    (root / "docs").mkdir()
    (root / "docs" / "census-manual-notes.md").write_text("EUR-Lex: FATTO.")
    assert cli.main([], root=root) == 0
    report = (root / "docs" / "census.md").read_text()
    assert "EUR-Lex: FATTO." in report
    assert "Non ancora eseguite." not in report


def test_render_report_none_failures():
    section = render_report([make()], None, "x").split("## Fonti fallite")[1].split("## ")[0]
    assert "Non registrate nei dati salvati: per saperlo va rieseguito il censimento." in section
    assert "Nessuna." not in section


def saved_data(root):
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "census-data.json").write_text(
        json.dumps([dataclasses.asdict(make("saved", words=1000))]))


def test_from_data_without_failures_file_does_not_claim_none(root):
    saved_data(root)
    assert cli.main(["--from-data"], root=root) == 0
    section = (root / "docs" / "census.md").read_text().split("## Fonti fallite")[1].split("## ")[0]
    assert "Non registrate nei dati salvati" in section
    assert "Nessuna." not in section


def test_from_data_with_failures_file_lists_them(root):
    saved_data(root)
    (root / "docs" / "census-failures.json").write_text(json.dumps({"journal-a": "HTTP 503"}))
    assert cli.main(["--from-data"], root=root) == 0
    section = (root / "docs" / "census.md").read_text().split("## Fonti fallite")[1].split("## ")[0]
    assert "- `journal-a`: HTTP 503" in section


def test_network_run_writes_failures_file(root, monkeypatch):
    def failing(client, issn, expected_title, from_year=None, **kw):
        raise CensusError("HTTP 503")

    monkeypatch.setattr(cli, "count_journal", failing)
    monkeypatch.setattr(cli, "count_query", fake_query)
    assert cli.main([], root=root) == 1
    assert json.loads((root / "docs" / "census-failures.json").read_text()) == {
        "journal-a": "HTTP 503"}


def test_network_run_without_failures_writes_empty_object(root, monkeypatch):
    monkeypatch.setattr(cli, "count_journal", fake_journal)
    monkeypatch.setattr(cli, "count_query", fake_query)
    assert cli.main([], root=root) == 0
    assert json.loads((root / "docs" / "census-failures.json").read_text()) == {}


def test_cli_malformed_candidate_exits_two_naming_it(root, monkeypatch, capsys):
    bad = [CANDIDATES[0], {"source_id": "epmc", "label": "E", "via": "europepmc"}]
    (root / "sources" / "candidates.json").write_text(json.dumps(bad))

    def no_client(*a, **kw):
        raise AssertionError("client built before validating")

    monkeypatch.setattr(cli, "make_client", no_client)
    assert cli.main([], root=root) == 2
    err = capsys.readouterr().err.strip()
    assert "voce 2" in err and "epmc" in err and "query" in err
    assert "\n" not in err
    assert not (root / "docs").exists()
