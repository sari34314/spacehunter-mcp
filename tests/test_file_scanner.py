"""Tests for services.file_scanner (temporary folders only)."""

import os
from pathlib import Path

import pytest

import config
from models.schemas import ErrorCode
from services.common import walker as common
from services.common import ScanError
from services.file_scanner import scan_large_files

MB = config.BYTES_PER_MB


# ---------- Finding and sorting ----------


def test_files_sorted_largest_first(allowed_root, make_file):
    make_file(allowed_root / "small.bin", 1 * MB)
    make_file(allowed_root / "big.bin", 3 * MB)
    make_file(allowed_root / "medium.bin", 2 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["big.bin", "medium.bin", "small.bin"]
    assert result.files[0].size_mb == 3.0
    assert result.summary.total_found == 3
    assert result.summary.partial is False


def test_item_fields(allowed_root, make_file):
    path = make_file(allowed_root / "data.bin", 2 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    item = result.files[0]
    assert item.name == "data.bin"
    assert item.path == str(path)
    assert len(item.modified) == 10 and item.modified[4] == "-"  # YYYY-MM-DD


def test_min_size_filters_small_files(allowed_root, make_file):
    make_file(allowed_root / "a.bin", 1 * MB)
    make_file(allowed_root / "b.bin", 2 * MB)
    make_file(allowed_root / "c.bin", 3 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=1.5)

    assert [f.name for f in result.files] == ["c.bin", "b.bin"]
    assert result.summary.total_found == 2


def test_nested_folders_are_scanned(allowed_root, make_file):
    make_file(allowed_root / "a" / "b" / "c" / "deep.bin", 2 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["deep.bin"]


def test_hebrew_names(allowed_root, make_file):
    # Hebrew folder and file names, written as escapes.
    folder = "\u05ea\u05d9\u05e7\u05d9\u05d4"
    name = "\u05e1\u05e8\u05d8.mkv"
    make_file(allowed_root / folder / name, 2 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert result.files[0].name == name


# ---------- Limits and paging ----------


def test_limit_one_returns_biggest(allowed_root, make_file):
    for index in range(1, 4):
        make_file(allowed_root / f"f{index}.bin", index * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0, limit=1)

    assert [f.name for f in result.files] == ["f3.bin"]
    assert result.summary.total_found == 3
    assert result.summary.has_more is True


def test_paging_with_offset(allowed_root, make_file):
    for index in range(1, 6):
        make_file(allowed_root / f"f{index}.bin", index * MB)

    first = scan_large_files(str(allowed_root), min_size_mb=0, limit=2, offset=0)
    last = scan_large_files(str(allowed_root), min_size_mb=0, limit=2, offset=4)
    beyond = scan_large_files(str(allowed_root), min_size_mb=0, limit=2, offset=10)

    assert [f.name for f in first.files] == ["f5.bin", "f4.bin"]
    assert first.summary.has_more is True
    assert [f.name for f in last.files] == ["f1.bin"]
    assert last.summary.has_more is False
    assert beyond.files == []
    assert beyond.summary.total_found == 5


# ---------- Path validation ----------


def test_missing_folder(allowed_root):
    with pytest.raises(ScanError) as error:
        scan_large_files(str(allowed_root / "nope"))
    assert error.value.code == ErrorCode.INVALID_PATH


def test_file_instead_of_folder(allowed_root, make_file):
    path = make_file(allowed_root / "file.bin", 10)
    with pytest.raises(ScanError) as error:
        scan_large_files(str(path))
    assert error.value.code == ErrorCode.INVALID_PATH


def test_relative_path_rejected(allowed_root):
    with pytest.raises(ScanError) as error:
        scan_large_files("Downloads")
    assert error.value.code == ErrorCode.INVALID_PATH


def test_dotdot_rejected(allowed_root):
    with pytest.raises(ScanError) as error:
        scan_large_files(str(allowed_root / "sub" / ".."))
    assert error.value.code == ErrorCode.INVALID_PATH


def test_folder_outside_allowed_list(allowed_root):
    other = allowed_root.parent / "other"
    other.mkdir()
    with pytest.raises(ScanError) as error:
        scan_large_files(str(other))
    assert error.value.code == ErrorCode.PATH_NOT_ALLOWED


def test_drive_root_rejected(allowed_root, monkeypatch):
    anchor = Path(allowed_root.anchor)
    monkeypatch.setattr(config, "ALLOWED_FOLDERS", [anchor])
    with pytest.raises(ScanError) as error:
        scan_large_files(str(anchor))
    assert error.value.code == ErrorCode.PATH_NOT_ALLOWED


def test_blocked_folder_name_as_start_rejected(allowed_root):
    blocked = allowed_root / "AppData"
    blocked.mkdir()
    with pytest.raises(ScanError) as error:
        scan_large_files(str(blocked))
    assert error.value.code == ErrorCode.PATH_NOT_ALLOWED


def test_blocked_absolute_path_rejected(allowed_root, monkeypatch):
    secret = allowed_root / "secret"
    secret.mkdir()
    monkeypatch.setattr(config, "BLOCKED_PATHS", [secret])
    with pytest.raises(ScanError) as error:
        scan_large_files(str(secret))
    assert error.value.code == ErrorCode.PATH_NOT_ALLOWED


# ---------- Skipping and robustness ----------


def test_blocked_folder_inside_scan_is_skipped(allowed_root, make_file):
    make_file(allowed_root / "AppData" / "hidden.bin", 5 * MB)
    make_file(allowed_root / "ok.bin", 1 * MB)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["ok.bin"]
    assert result.summary.skipped == 1


def test_unreadable_subfolder_is_skipped(allowed_root, make_file, monkeypatch):
    make_file(allowed_root / "no_access_dir" / "secret.bin", 5 * MB)
    make_file(allowed_root / "ok.bin", 1 * MB)

    real_scandir = os.scandir

    def fake_scandir(path):
        if "no_access_dir" in str(path):
            raise PermissionError("denied")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", fake_scandir)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["ok.bin"]
    assert result.summary.skipped == 1


def test_file_vanishing_during_scan(allowed_root, make_file, monkeypatch):
    make_file(allowed_root / "vanishing.bin", 2 * MB)
    make_file(allowed_root / "stays.bin", 1 * MB)

    real_stat = common._entry_stat

    def fake_stat(entry):
        if entry.name == "vanishing.bin":
            raise FileNotFoundError("gone")
        return real_stat(entry)

    monkeypatch.setattr(common, "_entry_stat", fake_stat)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["stays.bin"]
    assert result.summary.skipped == 1


def test_symlink_is_skipped(allowed_root, make_file):
    target = make_file(allowed_root / "real.bin", 1 * MB)
    try:
        os.symlink(target, allowed_root / "link.bin")
    except (OSError, NotImplementedError):
        pytest.skip("Creating symbolic links is not permitted on this system")

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert [f.name for f in result.files] == ["real.bin"]
    assert result.summary.skipped == 1


def test_file_limit_gives_partial_result(allowed_root, make_file, monkeypatch):
    for index in range(5):
        make_file(allowed_root / f"f{index}.bin", MB)
    monkeypatch.setattr(config, "MAX_FILES_SCANNED", 3)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert result.summary.partial is True
    assert result.summary.note is not None
    assert result.summary.total_found == 3


def test_time_limit_gives_partial_result(allowed_root, make_file, monkeypatch):
    make_file(allowed_root / "a.bin", MB)
    monkeypatch.setattr(config, "MAX_SCAN_SECONDS", 0)

    result = scan_large_files(str(allowed_root), min_size_mb=0)

    assert result.summary.partial is True
    assert "seconds" in result.summary.note