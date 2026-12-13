"""Large files search: finds the biggest files under a folder."""

from datetime import datetime

import config
from models.schemas import FileItem, LargeFilesData, ListSummary
from services.common import ScanState, validate_root_path, walk_files


def _format_date(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return "unknown"


def scan_large_files(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_LARGE_FILES,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> LargeFilesData:
    """Find files of at least min_size_mb, largest first, with paging."""
    root = validate_root_path(root_path)
    state = ScanState()
    min_bytes = min_size_mb * config.BYTES_PER_MB

    matches = [info for info in walk_files(root, state) if info.size >= min_bytes]
    # Sort BEFORE cutting the page; path breaks ties so the order is stable.
    matches.sort(key=lambda info: (-info.size, info.path))

    total = len(matches)
    page = matches[offset : offset + limit]
    files = [
        FileItem(
            name=info.name,
            path=info.path,
            size_mb=round(info.size / config.BYTES_PER_MB, 2),
            modified=_format_date(info.mtime),
        )
        for info in page
    ]
    summary = ListSummary(
        total_found=total,
        returned=len(files),
        offset=offset,
        has_more=offset + len(files) < total,
        partial=state.partial,
        skipped=state.skipped,
        note=state.note,
    )
    return LargeFilesData(summary=summary, files=files)
