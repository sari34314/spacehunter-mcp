"""Tests for services.duplicate_finder (temporary folders only)."""

import hashlib

import config
from services.duplicate_finder import finder as duplicate_finder
from services.duplicate_finder import find_duplicate_files

MB = config.BYTES_PER_MB


def write(path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def test_finds_identical_files(allowed_root):
    content = b"A" * (2 * MB)
    first = write(allowed_root / "a" / "x.bin", content)
    second = write(allowed_root / "b" / "y.bin", content)
    write(allowed_root / "c" / "z.bin", b"B" * (2 * MB))  # same size, other content
    write(allowed_root / "w.bin", b"C" * (3 * MB))  # unique

    result = find_duplicate_files(str(allowed_root))

    assert result.summary.total_found == 1
    group = result.groups[0]
    assert group.name == "x.bin"
    assert group.hash == hashlib.sha256(content).hexdigest()
    assert group.size_mb == 2.0
    assert group.copies == 2
    assert group.paths == sorted([str(first), str(second)])
    assert group.estimated_savings_mb == 2.0
    assert result.summary.total_savings_mb == 2.0


def test_same_size_different_content_is_not_duplicate(allowed_root):
    write(allowed_root / "a.bin", b"A" * (2 * MB))
    write(allowed_root / "b.bin", b"B" * (2 * MB))

    result = find_duplicate_files(str(allowed_root))

    assert result.groups == []
    assert result.summary.total_found == 0


def test_groups_sorted_by_savings(allowed_root):
    for index in range(4):  # 4 copies of 1 MB -> savings 3 MB
        write(allowed_root / f"a{index}.bin", b"A" * MB)
    for index in range(2):  # 2 copies of 2 MB -> savings 2 MB
        write(allowed_root / f"b{index}.bin", b"B" * (2 * MB))

    result = find_duplicate_files(str(allowed_root))

    first, second = result.groups
    assert (first.size_mb, first.copies, first.estimated_savings_mb) == (1.0, 4, 3.0)
    assert (second.size_mb, second.copies) == (2.0, 2)
    assert result.summary.total_savings_mb == 5.0


def test_min_size_filters_small_duplicates(allowed_root):
    for index in range(2):
        write(allowed_root / f"s{index}.bin", b"S" * (MB // 2))

    default = find_duplicate_files(str(allowed_root))  # default minimum is 1 MB
    everything = find_duplicate_files(str(allowed_root), min_size_mb=0)

    assert default.summary.total_found == 0
    assert everything.summary.total_found == 1


def test_paging_and_total_savings_cover_all_groups(allowed_root):
    for size_mb, fill in ((1, b"A"), (2, b"B"), (3, b"C")):
        for index in range(2):
            write(allowed_root / f"{size_mb}_{index}.bin", fill * (size_mb * MB))

    result = find_duplicate_files(str(allowed_root), limit=1, offset=1)

    assert result.summary.total_found == 3
    assert result.summary.returned == 1
    assert result.summary.has_more is True
    assert result.groups[0].size_mb == 2.0
    assert result.summary.total_savings_mb == 6.0


def test_unreadable_file_is_skipped(allowed_root, monkeypatch):
    for folder in ("a", "b", "c"):
        name = "locked.bin" if folder == "c" else "d.bin"
        write(allowed_root / folder / name, b"A" * MB)

    real_hash = duplicate_finder.hash_file

    def fake_hash(path):
        if path.endswith("locked.bin"):
            raise PermissionError("denied")
        return real_hash(path)

    monkeypatch.setattr(duplicate_finder, "hash_file", fake_hash)

    result = find_duplicate_files(str(allowed_root))

    assert result.summary.total_found == 1
    assert result.groups[0].copies == 2
    assert result.summary.skipped == 1


def test_hash_is_sha256_of_content(allowed_root):
    path = write(allowed_root / "f.bin", b"hello world")

    assert duplicate_finder.hash_file(str(path)) == hashlib.sha256(
        b"hello world"
    ).hexdigest()


def test_time_limit_gives_partial_result(allowed_root, monkeypatch):
    for index in range(2):
        write(allowed_root / f"d{index}.bin", b"A" * MB)
    monkeypatch.setattr(config, "MAX_SCAN_SECONDS", 0)

    result = find_duplicate_files(str(allowed_root))

    assert result.summary.partial is True
    assert "seconds" in result.summary.note
    assert result.summary.total_found == 0