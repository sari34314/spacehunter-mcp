"""Tests for services.folder_analyzer (temporary folders only)."""

import os

import config
from services.folder_analyzer import analyze_folders

MB = config.BYTES_PER_MB


def names(result):
    return [os.path.basename(folder.path) for folder in result.folders]


def test_large_folders_above_threshold(allowed_root, make_file):
    make_file(allowed_root / "big" / "a.bin", 3 * MB)
    make_file(allowed_root / "big" / "sub" / "b.bin", 1 * MB)
    make_file(allowed_root / "small" / "c.bin", 1 * MB)

    result = analyze_folders(str(allowed_root), min_size_mb=2)

    assert names(result) == ["big"]
    folder = result.folders[0]
    assert folder.size_mb == 4.0
    assert folder.file_count == 2
    assert folder.subfolder_count == 1
    assert result.summary.fallback_used is False


def test_fallback_returns_five_largest_when_none_above_threshold(
    allowed_root, make_file
):
    for index in range(7):
        make_file(allowed_root / f"f{index}" / "a.bin", MB)

    result = analyze_folders(str(allowed_root), min_size_mb=100)

    assert result.summary.fallback_used is True
    assert result.summary.total_found == 5
    assert len(result.folders) == 5


def test_dominant_subfolder_replaces_parent(allowed_root, make_file):
    make_file(allowed_root / "parent" / "child" / "big.bin", 5 * MB)
    make_file(allowed_root / "parent" / "tiny.bin", MB // 10)

    result = analyze_folders(str(allowed_root), min_size_mb=1)

    assert names(result) == ["child"]
    assert "big.bin" in result.folders[0].note


def test_parent_kept_when_other_subfolder_is_heavy(allowed_root, make_file):
    make_file(allowed_root / "parent" / "c1" / "a.bin", 3 * MB)
    make_file(allowed_root / "parent" / "c2" / "b.bin", 3 * MB)

    result = analyze_folders(str(allowed_root), min_size_mb=1)

    assert names(result) == ["parent", "c1", "c2"]


def test_sorted_largest_first_with_paging(allowed_root, make_file):
    for index in range(1, 6):
        make_file(allowed_root / f"f{index}" / "a.bin", index * MB)

    first = analyze_folders(str(allowed_root), min_size_mb=0, limit=2)
    last = analyze_folders(str(allowed_root), min_size_mb=0, limit=2, offset=4)

    assert names(first) == ["f5", "f4"]
    assert first.summary.total_found == 5
    assert first.summary.has_more is True
    assert names(last) == ["f1"]
    assert last.summary.has_more is False


def test_root_with_only_files_returns_no_folders(allowed_root, make_file):
    make_file(allowed_root / "a.bin", MB)

    result = analyze_folders(str(allowed_root), min_size_mb=0)

    assert result.folders == []
    assert result.summary.total_found == 0


def test_file_limit_gives_partial_result(allowed_root, make_file, monkeypatch):
    for index in range(5):
        make_file(allowed_root / f"f{index}" / "a.bin", MB)
    monkeypatch.setattr(config, "MAX_FILES_SCANNED", 2)

    result = analyze_folders(str(allowed_root), min_size_mb=0)

    assert result.summary.partial is True
    assert result.summary.note is not None