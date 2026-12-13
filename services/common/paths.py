"""Path validation: allowed folders, blocked folders and safe starting points."""

import os
import sys
from pathlib import Path
from typing import Optional

import config
from models.schemas import ErrorCode
from services.common.errors import ScanError


def extended_path(path: str) -> str:
    """Add the Windows extended-length prefix to very long paths."""
    if sys.platform == "win32" and len(path) >= 240 and not path.startswith("\\\\"):
        return "\\\\?\\" + path
    return path


def _is_blocked_absolute(path: Path) -> bool:
    return any(path.is_relative_to(blocked) for blocked in config.BLOCKED_PATHS)


def is_blocked_dir(name: str, path: str) -> bool:
    return name.lower() in config.BLOCKED_FOLDER_NAMES or _is_blocked_absolute(
        Path(path)
    )


def _find_allowed_base(path: Path) -> Optional[Path]:
    """Return the allowed folder that contains path, or None."""
    for folder in config.ALLOWED_FOLDERS:
        base = Path(folder).resolve()
        if path.is_relative_to(base):
            return base
    return None


def validate_root_path(root_path: str) -> Path:
    """Validate a user supplied folder and return its resolved path.

    Raises ScanError with INVALID_PATH, PATH_NOT_ALLOWED or PERMISSION_DENIED.
    """
    raw = Path(root_path)

    if not raw.is_absolute():
        raise ScanError(
            ErrorCode.INVALID_PATH,
            f"The path must be absolute: {root_path}",
            "Provide a full path such as C:\\Users\\<name>\\Downloads.",
        )
    if ".." in raw.parts:
        raise ScanError(
            ErrorCode.INVALID_PATH,
            "The path must not contain '..'.",
            "Provide a normal full path without '..'.",
        )
    try:
        exists = raw.exists()
        is_folder = raw.is_dir()
    except OSError:
        exists = is_folder = False
    if not exists:
        raise ScanError(
            ErrorCode.INVALID_PATH,
            f"The path does not exist: {root_path}",
            "Check the spelling of the path.",
        )
    if not is_folder:
        raise ScanError(
            ErrorCode.INVALID_PATH,
            f"The path is not a folder: {root_path}",
            "Provide a folder path, not a file path.",
        )
    if os.path.islink(raw) or os.path.isjunction(raw):
        raise ScanError(
            ErrorCode.PATH_NOT_ALLOWED,
            "The path is a symbolic link or junction.",
            "Use the real folder path instead.",
        )

    resolved = raw.resolve()

    if resolved == Path(resolved.anchor):
        raise ScanError(
            ErrorCode.PATH_NOT_ALLOWED,
            "A drive root cannot be used as a starting point.",
            "Choose a specific folder, for example Downloads.",
        )
    if _is_blocked_absolute(resolved):
        raise ScanError(
            ErrorCode.PATH_NOT_ALLOWED,
            "This folder is a protected system location.",
            "Choose one of the allowed folders.",
        )
    base = _find_allowed_base(resolved)
    if base is None:
        allowed = ", ".join(str(folder) for folder in config.ALLOWED_FOLDERS)
        raise ScanError(
            ErrorCode.PATH_NOT_ALLOWED,
            "This folder is not in the allowed folders list.",
            f"Allowed folders: {allowed}",
        )
    if any(
        part.lower() in config.BLOCKED_FOLDER_NAMES
        for part in resolved.relative_to(base).parts
    ):
        raise ScanError(
            ErrorCode.PATH_NOT_ALLOWED,
            "This folder is inside a protected folder.",
            "Choose a different folder.",
        )
    try:
        with os.scandir(extended_path(str(resolved))) as iterator:
            next(iterator, None)
    except PermissionError:
        raise ScanError(
            ErrorCode.PERMISSION_DENIED,
            "Permission denied for this folder.",
            "Choose a folder your Windows account can read.",
        )
    except OSError:
        raise ScanError(
            ErrorCode.INVALID_PATH,
            "The folder cannot be read.",
            "Check that the folder exists and is accessible.",
        )
    return resolved
