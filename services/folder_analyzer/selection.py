"""Folder selection rules: threshold, fallback and dominant-subfolder collapse."""

import config
from services.folder_analyzer.stats import FolderStats


def select_folders(
    stats: dict[str, FolderStats], min_bytes: float
) -> tuple[list[FolderStats], bool]:
    """Apply the threshold, the fallback and the dominant-subfolder rule."""
    above = [folder for folder in stats.values() if folder.size >= min_bytes]
    fallback = not above
    pool = above if above else list(stats.values())
    pool_paths = {folder.path for folder in pool}
    ratio = config.FOLDER_DOMINANT_SUBFOLDER_RATIO

    def has_dominant_child(folder: FolderStats) -> bool:
        return folder.size > 0 and any(
            child in pool_paths and stats[child].size >= ratio * folder.size
            for child in folder.children
        )

    # A parent whose single subfolder holds about all of its size is replaced
    # by that subfolder. With other heavy subfolders the parent stays.
    selected = [folder for folder in pool if not has_dominant_child(folder)]
    selected.sort(key=lambda folder: (-folder.size, folder.path))
    if fallback:
        selected = selected[: config.FOLDER_FALLBACK_COUNT]
    return selected, fallback and bool(selected)


def note_for(folder: FolderStats) -> str | None:
    ratio = config.FOLDER_DOMINANT_SUBFOLDER_RATIO
    if folder.size > 0 and folder.largest_file_size >= ratio * folder.size:
        return f"Almost all of the size is one file: {folder.largest_file_name}"
    return None
