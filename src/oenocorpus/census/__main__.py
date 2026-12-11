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
    parser = argparse.ArgumentParser(prog="python -m oenocorpus.census", description=__doc__)
    parser.add_argument("--from-data", action="store_true",
                        help="re-render docs/census.md from docs/census-data.json, without network calls")
    args = parser.parse_args(argv)
    docs = root / "docs"
    data_file = docs / "census-data.json"

    counts: list[SourceCount] = []
    failures: dict[str, str] = {}
    if args.from_data:
        if not data_file.exists():
            print(f"ERROR: {data_file.name} not found: run the census first", file=sys.stderr)
            return 2
        counts = [SourceCount(**d) for d in json.loads(data_file.read_text(encoding="utf-8"))]
    else:
        candidates = json.loads((root / "sources" / "candidates.json").read_text(encoding="utf-8"))
        try:
            client = make_client()
        except CensusError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        with client:
            for entry in candidates:
                try:
                    counts.append(_count(client, entry))
                except CensusError as exc:
                    failures[entry["source_id"]] = str(exc)

    notes_file = docs / "census-manual-notes.md"
    manual_notes = notes_file.read_text(encoding="utf-8") if notes_file.exists() else NO_MANUAL_NOTES
    warnings_file = docs / "census-warnings.md"
    warnings = warnings_file.read_text(encoding="utf-8") if warnings_file.exists() else None

    docs.mkdir(exist_ok=True)
    if not args.from_data:
        data_file.write_text(
            json.dumps([dataclasses.asdict(c) for c in counts], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    (docs / "census.md").write_text(render_report(counts, failures, manual_notes, warnings),
                                    encoding="utf-8")

    for source_id, error in failures.items():
        print(f"FAILED {source_id}: {error}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
