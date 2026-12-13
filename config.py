"""Central configuration for SpaceHunter: allowed/blocked folders, limits and defaults."""

import os
from pathlib import Path

HOME = Path.home()

# ---------- Security: folders ----------

# Only folders inside this list may be scanned. Remove the '#' before
# Documents to allow it.
ALLOWED_FOLDERS: list[Path] = [
    HOME / "Downloads",
    HOME / "Desktop",
    HOME / "Videos",
    HOME / "Pictures",
    HOME / "Music",
    HOME / "SpaceHunterDemo",  # demo test folder
    # HOME / "Documents",
]

# Always blocked (even when inside an allowed folder): absolute locations.
BLOCKED_PATHS: list[Path] = [
    Path(os.environ.get("SystemRoot", r"C:\Windows")),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    Path(os.environ.get("ProgramData", r"C:\ProgramData")),
]

# Always blocked: any folder with one of these names, at any depth (lowercase).
BLOCKED_FOLDER_NAMES: set[str] = {
    "appdata",
    ".ssh",
    "$recycle.bin",
    "system volume information",
}

# A drive root (for example C:\) is never accepted as a starting point.
# This rule is enforced in the path validation code, not by a list here.

# ---------- Scan limits ----------

MAX_FILES_SCANNED: int = 200_000
MAX_SCAN_SECONDS: int = 60

# Duplicate detection reads files in pieces of this size (bytes), never whole.
HASH_CHUNK_SIZE: int = 1024 * 1024

# ---------- Results and paging ----------

MAX_RESULTS_PER_CALL: int = 50
DEFAULT_LIMIT: int = 50
REPORT_ITEMS_PER_SECTION: int = 10

# ---------- Default thresholds ----------

DEFAULT_MIN_SIZE_MB_LARGE_FILES: float = 100
DEFAULT_MIN_SIZE_MB_DUPLICATES: float = 1
DEFAULT_MIN_SIZE_MB_FOLDERS: float = 500

# When no folder passes the threshold, return this many largest folders.
FOLDER_FALLBACK_COUNT: int = 5

# If one subfolder holds at least this share of its parent's size, show the
# subfolder instead of the whole chain of parents.
FOLDER_DOMINANT_SUBFOLDER_RATIO: float = 0.9

# ---------- Units ----------

BYTES_PER_MB: int = 1024 * 1024