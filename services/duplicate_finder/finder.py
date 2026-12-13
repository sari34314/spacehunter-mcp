"""Duplicate files search: groups by size first, then by SHA-256."""

import logging
import os
from collections import defaultdict

import config
from models.schemas import DuplicateGroup, DuplicatesData, DuplicatesSummary
from services.common import FileInfo, ScanState, validate_root_path, walk_files
from services.duplicate_finder.hashing import hash_file

logger = logging.getLogger("spacehunter.duplicate_finder")


def _path_rank(path: str) -> tuple[int, int, str]:
    """Order the copies of a file: shallowest folder, shortest path, then alphabet.

    The first path of a group is treated as the reference copy (usually the
    original); the other copies are the ones a user may consider removing.
    """
    return (path.count(os.sep), len(path), path)


def _find_groups(
    files: list[FileInfo], state: ScanState
) -> list[tuple[int, str, list[FileInfo]]]:
    """Return (size, hash, files) for every set of identical files."""
    by_size: dict[int, list[FileInfo]] = defaultdict(list)
    for info in files:
        by_size[info.size].append(info)

    groups: list[tuple[int, str, list[FileInfo]]] = []
    # Largest sizes first, so a time limit cuts the least valuable work.
    for size in sorted(by_size, reverse=True):
        candidates = by_size[size]
        if len(candidates) < 2:
            continue  # a unique size cannot have a duplicate
        by_hash: dict[str, list[FileInfo]] = defaultdict(list)
        for info in candidates:
            if state.time_is_up():
                return groups
            try:
                by_hash[hash_file(info.path)].append(info)
            except OSError as exc:
                logger.debug("Cannot hash %s: %s", info.path, exc)
                state.skipped += 1
        for digest, same in by_hash.items():
            if len(same) >= 2:
                groups.append((size, digest, same))
    return groups


def find_duplicate_files(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_DUPLICATES,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> DuplicatesData:
    """Find groups of identical files, sorted by estimated savings."""
    root = validate_root_path(root_path)
    state = ScanState()
    min_bytes = min_size_mb * config.BYTES_PER_MB

    files = [
        info
        for info in walk_files(root, state)
        if info.size > 0 and info.size >= min_bytes
    ]
    raw_groups = _find_groups(files, state)

    def savings(group: tuple[int, str, list[FileInfo]]) -> int:
        size, _, same = group
        return size * (len(same) - 1)

    raw_groups.sort(key=lambda group: (-savings(group), group[1]))
    total_savings = sum(savings(group) for group in raw_groups)

    total = len(raw_groups)
    groups = []
    for size, digest, same in raw_groups[offset : offset + limit]:
        paths = sorted((info.path for info in same), key=_path_rank)
        groups.append(
            DuplicateGroup(
                name=os.path.basename(paths[0]),
                hash=digest,
                size_mb=round(size / config.BYTES_PER_MB, 2),
                copies=len(same),
                paths=paths,
                estimated_savings_mb=round(
                    size * (len(same) - 1) / config.BYTES_PER_MB, 2
                ),
            )
        )
    summary = DuplicatesSummary(
        total_found=total,
        returned=len(groups),
        offset=offset,
        has_more=offset + len(groups) < total,
        partial=state.partial,
        skipped=state.skipped,
        note=state.note,
        total_savings_mb=round(total_savings / config.BYTES_PER_MB, 2),
    )
    return DuplicatesData(summary=summary, groups=groups)