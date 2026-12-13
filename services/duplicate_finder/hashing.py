"""File hashing: SHA-256 computed in chunks, never loading a file whole."""

import hashlib

import config
from services.common.paths import extended_path


def hash_file(path: str) -> str:
    """Return the SHA-256 of a file, reading it in chunks."""
    digest = hashlib.sha256()
    with open(extended_path(path), "rb") as handle:
        while chunk := handle.read(config.HASH_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()
