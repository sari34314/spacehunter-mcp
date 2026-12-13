"""Folder statistics: size, file and subfolder counts for every folder."""

import os
from dataclasses import dataclass, field
from typing import Iterable

from services.common import FileInfo


@dataclass
class FolderStats:
    path: str
    size: int = 0  # bytes, all levels
    file_count: int = 0  # all levels
    subfolder_count: int = 0  # folders that contain files, all levels
    largest_file_name: str = ""
    largest_file_size: int = 0
    children: set[str] = field(default_factory=set)  # direct subfolders


def collect_stats(root: str, files: Iterable[FileInfo]) -> dict[str, FolderStats]:
    """Add every file to all of its parent folders, up to (not including) root."""
    stats: dict[str, FolderStats] = {}
    for info in files:
        directory = os.path.dirname(info.path)
        while directory != root:
            parent = os.path.dirname(directory)
            if parent == directory:  # safety: reached a drive root
                break
            folder = stats.get(directory)
            if folder is None:
                folder = stats[directory] = FolderStats(directory)
            folder.size += info.size
            folder.file_count += 1
            if info.size > folder.largest_file_size:
                folder.largest_file_size = info.size
                folder.largest_file_name = info.name
            if parent != root:
                parent_folder = stats.get(parent)
                if parent_folder is None:
                    parent_folder = stats[parent] = FolderStats(parent)
                parent_folder.children.add(directory)
            directory = parent

    for path in list(stats):
        parent = os.path.dirname(path)
        while parent in stats:
            stats[parent].subfolder_count += 1
            parent = os.path.dirname(parent)
    return stats
