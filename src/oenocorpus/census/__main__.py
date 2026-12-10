"""`python -m oenocorpus.census`: count the candidate sources and write the report."""

import argparse
import dataclasses
import json
import sys
from pathlib import Path

from oenocorpus.census.crossref import count_journal
from oenocorpus.census.europepmc import count_query
from oenocorpus.census.http import CensusError, SourceCount, make_client
from oenocorpus.census.report import render_report

NO_MANUAL_NOTES = "Non ancora eseguite."


def _count(client, entry: dict) -> SourceCount:
    if entry["via"] == "crossref":
        count = count_journal(client, entry["issn"], entry["expected_title"], entry.get("from_year"))
        # the client identifies a journal by ISSN: use the registry's id and label
        return dataclasses.replace(count, source_id=entry["source_id"], label=entry["label"])
    if entry["via"] == "europepmc":
        return count_query(client, entry["source_id"], entry["label"], entry["query"])
    raise CensusError(f"{entry['source_id']}: unknown source type {entry['via']!r}")


def main(argv: list[str] | None = None, root: Path = Path(".")) -> int:
    argparse.ArgumentParser(prog="python -m oenocorpus.census", description=__doc__).parse_args(argv)
    candidates = json.loads((root / "sources" / "candidates.json").read_text(encoding="utf-8"))

    counts: list[SourceCount] = []
    failures: dict[str, str] = {}
    with make_client() as client:
        for entry in candidates:
            try:
                counts.append(_count(client, entry))
            except CensusError as exc:
                failures[entry["source_id"]] = str(exc)

    notes_file = root / "docs" / "census-manual-notes.md"
    manual_notes = notes_file.read_text(encoding="utf-8") if notes_file.exists() else NO_MANUAL_NOTES

    docs = root / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "census-data.json").write_text(
        json.dumps([dataclasses.asdict(c) for c in counts], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (docs / "census.md").write_text(render_report(counts, failures, manual_notes), encoding="utf-8")

    for source_id, error in failures.items():
        print(f"FAILED {source_id}: {error}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
