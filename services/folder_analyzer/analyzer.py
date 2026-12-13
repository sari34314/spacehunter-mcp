"""Large folders search: finds the heaviest folders under a root folder."""

import config
from models.schemas import FolderItem, FoldersData, FoldersSummary
from services.common import ScanState, validate_root_path, walk_files
from services.folder_analyzer.selection import note_for, select_folders
from services.folder_analyzer.stats import collect_stats


def analyze_folders(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_FOLDERS,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> FoldersData:
    """Find large folders under root_path, largest first, with paging."""
    root = validate_root_path(root_path)
    state = ScanState()

    stats = collect_stats(str(root), walk_files(root, state))
    selected, fallback_used = select_folders(
        stats, min_size_mb * config.BYTES_PER_MB
    )

    total = len(selected)
    page = selected[offset : offset + limit]
    folders = [
        FolderItem(
            path=folder.path,
            size_mb=round(folder.size / config.BYTES_PER_MB, 2),
            file_count=folder.file_count,
            subfolder_count=folder.subfolder_count,
            note=note_for(folder),
        )
        for folder in page
    ]
    summary = FoldersSummary(
        total_found=total,
        returned=len(folders),
        offset=offset,
        has_more=offset + len(folders) < total,
        partial=state.partial,
        skipped=state.skipped,
        note=state.note,
        fallback_used=fallback_used,
    )
    return FoldersData(summary=summary, folders=folders)
