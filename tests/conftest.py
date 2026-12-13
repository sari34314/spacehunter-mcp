"""Shared pytest fixtures. Tests only touch temporary folders."""

import pytest

import config


@pytest.fixture
def allowed_root(tmp_path, monkeypatch):
    """A temporary folder that is the only allowed folder during the test."""
    root = tmp_path / "allowed"
    root.mkdir()
    root = root.resolve()
    monkeypatch.setattr(config, "ALLOWED_FOLDERS", [root])
    return root


@pytest.fixture
def make_file():
    """Return a function that creates a file of a given size in bytes."""

    def _make(path, size_bytes):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\0" * size_bytes)
        return path

    return _make