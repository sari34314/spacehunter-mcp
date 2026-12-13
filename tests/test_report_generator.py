"""Tests for services.report_generator (temporary folders only)."""

import os

import pytest

import config
from models.schemas import ErrorCode
from services.common import ScanError
from services.report_generator import generate_cleanup_report

MB = config.BYTES_PER_MB


def write(path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def make_sparse(path, size_bytes):
    """Create a big file quickly without writing its content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.truncate(size_bytes)


def test_report_has_separate_sections(allowed_root):
    make_sparse(allowed_root / "big" / "big.bin", 101 * MB)  # above the 100 MB default
    content = b"A" * (2 * MB)
    write(allowed_root / "a" / "x.bin", content)
    write(allowed_root / "b" / "y.bin", content)

    report = generate_cleanup_report(str(allowed_root))

    assert [f.name for f in report.findings.large_files] == ["big.bin"]
    assert len(report.findings.duplicate_groups) == 1
    assert len(report.findings.large_folders) >= 1
    assert report.estimates.potential_savings_mb == 2.0
    assert report.estimates.basis
    assert len(report.suggestions) == 1
    assert report.suggestions[0].estimated_savings_mb == 2.0
    assert os.path.basename(report.suggestions[0].path) == "y.bin"
    assert report.disclaimer
    assert report.warnings == []


def test_each_section_is_limited_to_ten_items(allowed_root):
    for index in range(12):  # 12 groups of 2 identical 1 MB files
        content = bytes([65 + index]) * MB
        write(allowed_root / f"g{index}_a.bin", content)
        write(allowed_root / f"g{index}_b.bin", content)

    report = generate_cleanup_report(str(allowed_root))

    assert len(report.findings.duplicate_groups) == 10
    assert len(report.suggestions) == 10
    assert any("10 of 12" in warning for warning in report.warnings)


def test_report_warns_about_partial_scan(allowed_root, monkeypatch):
    for index in range(5):
        write(allowed_root / f"f{index}.bin", b"X" * MB)
    monkeypatch.setattr(config, "MAX_FILES_SCANNED", 2)

    report = generate_cleanup_report(str(allowed_root))

    assert any("partial" in warning.lower() for warning in report.warnings)


def test_report_rejects_invalid_path(allowed_root):
    with pytest.raises(ScanError) as error:
        generate_cleanup_report(str(allowed_root / "missing"))
    assert error.value.code == ErrorCode.INVALID_PATH