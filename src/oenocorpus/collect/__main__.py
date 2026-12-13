"""Command line of the collection: probe, fetch, build, report, sample.

    uv run python -m oenocorpus.collect <command> ...

The contact address is read from OENOCORPUS_MAILTO by `make_client` and is never printed.
Exit codes: 0 done; 2 configuration, missing contact address or unknown collection; 1 listing, build or report failed.
"""

import argparse
import json
import os
import random
import sys
from collections import Counter
from pathlib import Path

from oenocorpus.census.http import MAILTO_ENV, CensusError, make_client
from oenocorpus.collect.build import BuildError, build
from oenocorpus.collect.config import ConfigError, get_config, load_collection_config, load_terms
from oenocorpus.collect.fetch import AGENT, PROBE_SEED, fetch_collection, probe_collection
from oenocorpus.collect.report import write_report
from oenocorpus.collect.store import load_listing, write_atomic

SAMPLE_CHARS = 400
NOTHING = "nessun documento"
PROBES_DIR = "docs/probes"


def _error(message: str) -> None:
    print(" ".join(message.split()), file=sys.stderr)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m oenocorpus.collect", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    probe = sub.add_parser("probe", help="fetch a few documents for real and write docs/probes/<collection>.json")
    probe.add_argument("collection")
    probe.add_argument("--n", type=int, default=5)

    fetch = sub.add_parser("fetch", help="list and fetch the full texts of a collection")
    fetch.add_argument("collection")
    fetch.add_argument("--limit", type=int, default=None)
    fetch.add_argument("--retry-failed", action="store_true")
    fetch.add_argument("--retry-no-channel", action="store_true")
    fetch.add_argument("--relist", action="store_true")

    sub.add_parser("build", help="build registry, corpus, excluded and mismatches from raw/")
    sub.add_parser("report", help="write docs/collection.md")

    sample = sub.add_parser("sample", help="print a few documents for the spot checks (no network)")
    sample.add_argument("collection")
    sample.add_argument("--n", type=int, default=5)
    sample.add_argument("--seed", type=int, default=PROBE_SEED)
    sample.add_argument("--status", default=None,
                        help="a text_status of the registry (for example no-channel), or excluded")
    return parser


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [row for row in rows if isinstance(row, dict)]


def _pick(items: list, n: int, seed: int) -> list:
    return random.Random(seed).sample(items, min(max(n, 0), len(items)))


def _cmd_probe(args, root: Path) -> int:
    configs = load_collection_config(root / "sources" / "collection.json")
    cfg = get_config(configs, args.collection)
    terms = load_terms(root / "sources" / "enology-terms.txt")
    with make_client(agent=AGENT) as client:
        result = probe_collection(client, cfg, root / "raw", terms, n=args.n)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    write_atomic(root / PROBES_DIR / f"{cfg.collection}.json", text.encode("utf-8"))
    for doc in result["documents"]:
        print(f"{doc['source_id']}\t{doc['status']}\t{doc['channel'] or '-'}\t{doc['note'] or ''}")
    return 0


def _cmd_fetch(args, root: Path) -> int:
    configs = load_collection_config(root / "sources" / "collection.json")
    cfg = get_config(configs, args.collection)
    terms = load_terms(root / "sources" / "enology-terms.txt")

    def progress(counts: Counter) -> None:
        print(f"{cfg.collection}: {sum(counts.values())} documenti, " + _counts(counts), file=sys.stderr)

    with make_client(agent=AGENT) as client:
        counts =fetch_collection(client, cfg, root / "raw", terms, limit=args.limit,
                                  retry_failed=args.retry_failed, retry_no_channel=args.retry_no_channel,
                                  relist=args.relist, progress=progress)
    print(f"{cfg.collection}: " + (_counts(counts) or "niente da fare"))
    return 0


def _counts(counts: Counter) -> str:
    return ", ".join(f"{key}={value}" for key, value in sorted(counts.items()))


def _cmd_build(args, root: Path) -> int:
    configs = load_collection_config(root / "sources" / "collection.json")
    terms = load_terms(root / "sources" / "enology-terms.txt")
    for name, counts in build(root, root / "raw", configs, terms).items():
        print(f"{name}: " + (_counts(counts) or "vuota"))
    return 0


def _cmd_report(args, root: Path) -> int:
    code = write_report(root)
    if code:
        _error("rapporto incoerente: vedere la sezione «Incoerenze» di docs/collection.md")
    return code


def _first_text(record: dict) -> str:
    for section in record.get("sections") or []:
        if section.get("heading") != "Abstract":
            return (section.get("text") or "")[:SAMPLE_CHARS]
    return ""


def _sample_corpus(args, root: Path) -> list[str]:
    records = {}
    for path in sorted((root / "corpus" / args.collection).glob("*.jsonl")):
        for record in _jsonl(path):
            records[record["source_id"]] = record
    registry = {r.get("source_id"): r for r in _jsonl(root / "sources" / "registry.jsonl")
                if r.get("collection") == args.collection}
    lines = []
    for sid in _pick(sorted(records), args.n, args.seed):
        row = registry.get(sid, {})
        lines += [f"== {sid}", f"url: {row.get('url', '')}",
                  f"license_evidence: {row.get('license_evidence', '')}",
                  f"licenza: {records[sid].get('license', '')}", _first_text(records[sid]), ""]
    return lines


def _sample_status(args, root: Path) -> list[str]:
    rows = sorted((r for r in _jsonl(root / "sources" / "registry.jsonl")
                   if r.get("collection") == args.collection and r.get("text_status") == args.status),
                  key=lambda r: r["source_id"])
    lines = []
    for row in _pick(rows, args.n, args.seed):
        lines += [f"== {row['source_id']}", f"url: {row.get('url', '')}", f"text_note: {row.get('text_note', '')}", ""]
    return lines


def _sample_excluded(args, root: Path) -> list[str]:
    rows = sorted((r for r in _jsonl(root / "sources" / "excluded.jsonl")
                   if r.get("collection") == args.collection and r.get("code") == "relevance"),
                  key=lambda r: r["source_id"])
    listing = load_listing(root / "raw", args.collection)
    titles = {c.source_id: c.title for c in listing.candidates} if listing else {}
    lines = []
    for row in _pick(rows, args.n, args.seed):
        lines += [f"== {row['source_id']}", f"titolo: {titles.get(row['source_id']) or '(titolo non disponibile)'}",
                  f"motivo: {row.get('reason', '')}", ""]
    return lines


def _cmd_sample(args, root: Path) -> int:
    get_config(load_collection_config(root / "sources" / "collection.json"), args.collection)
    if args.status is None:
        lines = _sample_corpus(args, root)
    elif args.status == "excluded":
        lines = _sample_excluded(args, root)
    else:
        lines = _sample_status(args, root)
    print("\n".join(lines).rstrip() if lines else NOTHING)
    return 0


COMMANDS = {"probe": _cmd_probe, "fetch": _cmd_fetch, "build": _cmd_build, "report": _cmd_report,
            "sample": _cmd_sample}
NETWORK = {"probe", "fetch"}


def main(argv: list[str] | None = None, root: Path = Path(".")) -> int:
    args = _parser().parse_args(argv)
    root = Path(root)
    mailto = os.environ.get(MAILTO_ENV, "").strip()
    try:
        # Configuration problems come first, so an unknown collection is reported even without a contact address.
        if args.command in NETWORK:
            get_config(load_collection_config(root / "sources" / "collection.json"), args.collection)
            if not mailto:
                _error(f"{MAILTO_ENV} non impostata: serve un indirizzo di contatto")
                return 2
        return COMMANDS[args.command](args, root)
    except (ConfigError, FileNotFoundError) as exc:
        _error(f"configurazione: {exc}")
        return 2
    except (CensusError, BuildError) as exc:
        message = " ".join(str(exc).split())
        _error(message.replace(mailto, "***") if mailto else message)
        return 1


if __name__ == "__main__":
    sys.exit(main())
