"""Safe folder walking: yields regular files, skips risky or unreadable items."""

import logging
import os
import stat
from pathlib import Path
from typing import Iterator

from services.common.paths import extended_path, is_blocked_dir
from services.common.state import FileInfo, ScanState

logger = logging.getLogger("spacehunter.common")


def _entry_stat(entry: os.DirEntry) -> os.stat_result:
    return entry.stat(follow_symlinks=False)


def _is_reparse_point(entry: os.DirEntry) -> bool:
    """True for Windows reparse points on folders (mount points and similar)."""
    attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def walk_files(root: Path, state: ScanState) -> Iterator[FileInfo]:
    """Yield every regular file under root.

    Skips (and counts in state.skipped): symbolic links, junctions, reparse-point
    folders, blocked folders, unreadable folders and files that vanish.
    Stops early and sets state.partial when a scan limit is reached.
    """
    stack = [str(root)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(extended_path(current)) as iterator:
                entries = list(iterator)
        except OSError as exc:
            logger.debug("Skipping unreadable folder %s: %s", current, exc)
            state.skipped += 1
            continue

        for entry in entries:
            if state.time_is_up():
                return
            path = os.path.join(current, entry.name)
            try:
                if entry.is_symlink() or entry.is_junction():
                    state.skipped += 1
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if is_blocked_dir(entry.name, path) or _is_reparse_point(entry):
                        state.skipped += 1
                    else:
                        stack.append(path)
                elif entry.is_file(follow_symlinks=False):
                    if state.files_seen >= state.max_files:
                        state.mark_partial(
                            f"Scan stopped after {state.max_files} files; "
                            "results are partial."
                        )
                        return
                    info = _entry_stat(entry)
                    state.files_seen += 1
                    yield FileInfo(path, info.st_size, info.st_mtime)
            except OSError as exc:
                logger.debug("Skipping %s: %s", path, exc)
                state.skipped += 1
