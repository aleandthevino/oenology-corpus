"""Raw files and collection state on disk: atomic writes, an append-only event log."""

import hashlib
import json
import os
import tempfile
import urllib.parse
from pathlib import Path

from oenocorpus.collect.listing import Listing

DONE_STATUSES = frozenset({"no-channel", "skipped-license"})


_MAX_NAME_BYTES = 200  # file names are limited to 255 bytes, extension included
_KEPT_NAME_BYTES = 120


def _safe_name(source_id: str) -> str:
    name = urllib.parse.quote(source_id, safe="")
    if len(name.encode()) <= _MAX_NAME_BYTES:
        return name
    # An encoded name is pure ASCII, so cutting at a byte count is safe. The hash keeps long ids distinct.
    return name[:_KEPT_NAME_BYTES] + "-" + sha256_hex(source_id.encode("utf-8"))[:16]


def raw_path(raw_dir: Path, source_id: str) -> Path:
    return raw_dir / "docs" / (_safe_name(source_id) + ".xml")


def page_path(raw_dir: Path, source_id: str) -> Path:
    """The article page, read only for its licence."""
    return raw_dir / "pages" / (_safe_name(source_id) + ".html")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class StateLog:
    """Append-only JSON lines, one event per line; the last event of each source_id wins."""

    def __init__(self, path: Path):
        self.path = path
        self.skipped_lines = 0

    def append(self, event: dict) -> None:
        line = json.dumps(event, ensure_ascii=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "ab+") as f:
            prefix = b""
            if f.tell() > 0:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    prefix = b"\n"  # a line cut short by an interruption must not swallow this one
            f.write(prefix + line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())

    def latest(self) -> dict[str, dict]:
        self.skipped_lines = 0
        events: dict[str, dict] = {}
        if not self.path.exists():
            return events
        with open(self.path, "rb") as f:
            for raw in f:
                if not raw.strip():
                    continue
                try:
                    event = json.loads(raw.decode("utf-8"))
                except ValueError:  # includes UnicodeDecodeError
                    self.skipped_lines += 1
                    continue
                if not isinstance(event, dict) or not isinstance(event.get("source_id"), str):
                    self.skipped_lines += 1
                    continue
                events[event["source_id"]] = event
        return events


def _file_matches(path: Path, sha256: str | None) -> bool:
    return bool(sha256) and path.is_file() and sha256_hex(path.read_bytes()) == sha256


def is_done(event: dict | None, raw_dir: Path) -> bool:
    """True when the source needs no further work; `failed` is never done."""
    if not event:
        return False
    status = event.get("status")
    if status in DONE_STATUSES:
        return True
    if status != "ok":
        return False
    source_id = event["source_id"]
    if not _file_matches(raw_path(raw_dir, source_id), event.get("sha256")):
        return False
    page_sha256 = event.get("page_sha256")
    return not page_sha256 or _file_matches(page_path(raw_dir, source_id), page_sha256)


def _listing_path(raw_dir: Path, collection: str) -> Path:
    return raw_dir / "listing" / (_safe_name(collection) + ".json")


def save_listing(raw_dir: Path, listing: Listing) -> None:
    data = json.dumps(listing.to_dict(), ensure_ascii=False, indent=1).encode("utf-8")
    write_atomic(_listing_path(raw_dir, listing.collection), data)


def load_listing(raw_dir: Path, collection: str) -> Listing | None:
    path = _listing_path(raw_dir, collection)
    if not path.exists():
        return None
    return Listing.from_dict(json.loads(path.read_text(encoding="utf-8")))
