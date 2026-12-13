"""Shared data types of a scan: file information and scan limits/counters."""

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Optional

import config

logger = logging.getLogger("spacehunter.common")


@dataclass
class FileInfo:
    path: str
    size: int  # bytes
    mtime: float  # POSIX timestamp

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


@dataclass
class ScanState:
    """Tracks limits and counters of one scan. Limits are read from config."""

    started: float = field(default_factory=time.monotonic)
    max_files: int = field(default_factory=lambda: config.MAX_FILES_SCANNED)
    max_seconds: float = field(default_factory=lambda: config.MAX_SCAN_SECONDS)
    files_seen: int = 0
    skipped: int = 0
    partial: bool = False
    note: Optional[str] = None

    def mark_partial(self, note: str) -> None:
        self.partial = True
        if self.note is None:
            self.note = note
        logger.warning(note)

    def time_is_up(self) -> bool:
        if time.monotonic() - self.started >= self.max_seconds:
            self.mark_partial(
                f"Scan stopped after {self.max_seconds} seconds; results are partial."
            )
            return True
        return False
