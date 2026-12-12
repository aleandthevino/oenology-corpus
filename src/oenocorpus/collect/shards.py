"""Corpus records split into JSON-lines parts, none above the size the validator accepts."""

import json
from pathlib import Path

from oenocorpus.collect.store import write_atomic
from oenocorpus.validate import MAX_BYTES


def _part_name(number: int) -> str:
    return f"part-{number:04d}.jsonl"


def write_shards(directory: Path, records: list[dict], max_bytes: int = MAX_BYTES
                 ) -> tuple[list[Path], list[str]]:
    """Write `records` in order as part-0001.jsonl, part-0002.jsonl, ...; drop the parts of an earlier run.

    A part never exceeds `max_bytes` (UTF-8 bytes). A record whose line alone exceeds it is not written and
    its `source_id` is returned. No part is empty.
    """
    parts: list[list[bytes]] = []
    size = 0
    too_big: list[str] = []
    for record in records:
        line = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
        if len(line) > max_bytes:
            too_big.append(record["source_id"])
            continue
        if not parts or size + len(line) > max_bytes:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line)
    paths = []
    for number, lines in enumerate(parts, start=1):
        path = directory / _part_name(number)
        write_atomic(path, b"".join(lines))
        paths.append(path)
    if directory.is_dir():
        for old in directory.glob("part-*.jsonl"):
            if old not in paths:
                old.unlink()
    return paths, too_big
