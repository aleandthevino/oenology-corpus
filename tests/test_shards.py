import json

from oenocorpus.collect.shards import write_shards


def rec(i, pad=60):
    return {"source_id": f"s{i:02d}", "text": "x" * pad}


def size(record):
    return len((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))


def test_rollover_before_limit(tmp_path):
    records = [rec(i) for i in range(10)]
    line = size(records[0])
    assert 90 <= line <= 110
    paths, too_big = write_shards(tmp_path / "c", records, max_bytes=350)
    assert too_big == []
    assert [p.name for p in paths] == [f"part-{n:04d}.jsonl" for n in range(1, 5)]
    assert all(p.stat().st_size <= 350 for p in paths)
    lines = [json.loads(x) for p in paths for x in p.read_text(encoding="utf-8").splitlines()]
    assert lines == records


def test_size_is_measured_in_utf8_bytes(tmp_path):
    records = [{"source_id": f"s{i}", "text": "è" * 40} for i in range(3)]
    line = size(records[0])
    assert line > len(json.dumps(records[0], ensure_ascii=False)) + 1  # accents cost two bytes
    paths, _ = write_shards(tmp_path, records, max_bytes=line * 2)
    assert len(paths) == 2
    assert all(p.stat().st_size <= line * 2 for p in paths)
    assert "è" in paths[0].read_text(encoding="utf-8")  # not escaped


def test_oversized_record_returned(tmp_path):
    records = [rec(1), {"source_id": "big", "text": "y" * 1000}, rec(2)]
    paths, too_big = write_shards(tmp_path, records, max_bytes=500)
    assert too_big == ["big"]
    written = [json.loads(x)["source_id"] for p in paths for x in p.read_text().splitlines()]
    assert written == ["s01", "s02"]


def test_old_parts_removed(tmp_path):
    for n in (1, 2, 3, 7):
        (tmp_path / f"part-{n:04d}.jsonl").write_text("old\n")
    (tmp_path / "notes.txt").write_text("keep")
    paths, _ = write_shards(tmp_path, [rec(1)])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt", "part-0001.jsonl"]
    assert json.loads(paths[0].read_text())["source_id"] == "s01"


def test_no_empty_part(tmp_path):
    (tmp_path / "part-0001.jsonl").write_text("old\n")
    paths, too_big = write_shards(tmp_path, [])
    assert (paths, too_big) == ([], [])
    assert list(tmp_path.glob("part-*.jsonl")) == []
    paths, too_big = write_shards(tmp_path, [{"source_id": "big", "text": "y" * 1000}], max_bytes=100)
    assert (paths, too_big) == ([], ["big"])
    assert list(tmp_path.glob("part-*.jsonl")) == []


def test_missing_directory_with_nothing_to_write_is_not_created(tmp_path):
    write_shards(tmp_path / "nope", [])
    assert not (tmp_path / "nope").exists()
