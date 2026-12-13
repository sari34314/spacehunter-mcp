"""SpaceHunter MCP server: read-only disk space tools for Claude Desktop.

This module only registers the tools and calls the services. All scanning
logic lives in the services package.
"""

import logging
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ValidationError

import config
from models.schemas import (
    DuplicateFilesParams,
    ErrorCode,
    FolderParams,
    LargeFilesParams,
    ReportParams,
    error_response,
    success_response,
    validation_error_response,
)
from services.common import ScanError
from services.duplicate_finder import (
    find_duplicate_files as find_duplicate_files_service,
)
from services.file_scanner import scan_large_files as scan_large_files_service
from services.folder_analyzer import analyze_folders as analyze_folders_service
from services.report_generator import (
    generate_cleanup_report as generate_cleanup_report_service,
)

logger = logging.getLogger("spacehunter.server")

mcp = FastMCP("SpaceHunter")


def _run(
    params_class: type[BaseModel], service: Callable[..., Any], **arguments: Any
) -> dict[str, Any]:
    """Validate the arguments, run a service and wrap the result in the envelope."""
    try:
        params = params_class(**arguments)
    except ValidationError as exc:
        return validation_error_response(exc)

    try:
        return success_response(service(**params.model_dump()))
    except ScanError as exc:
        return error_response(exc.code, exc.message, exc.hint)
    except Exception:
        # Details go to stderr only; the caller never sees a stack trace.
        logger.exception("Unexpected error in %s", service.__name__)
        return error_response(
            ErrorCode.SCAN_INTERRUPTED,
            "The scan was interrupted by an unexpected error.",
            "Try again, or try a smaller folder.",
        )


@mcp.tool()
def scan_large_files(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_LARGE_FILES,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Find the largest files inside one folder (read-only).

    WHAT IT DOES: Scans root_path and all of its subfolders and returns the
    files whose size is at least min_size_mb, sorted from the largest to the
    smallest. Each file has: name, full path, size in MB and last modified
    date. Nothing is ever changed, moved or deleted.

    WHEN TO USE: The user asks about big files, for example "what are my
    biggest files", "which files are above 30 MB", "give me the biggest file"
    (use limit=1) or "the 20 largest files" (use limit=20 and min_size_mb=0).

    WHEN NOT TO USE: Not for duplicate files (use find_duplicate_files), not
    for folder sizes (use analyze_folders), and not for a broad question such
    as "my Downloads folder is full, what should I delete?" (use
    generate_cleanup_report). Answer only what was asked: return only files,
    do not add folders or duplicates.

    PARAMETERS:
    - root_path: full absolute Windows path of the folder, for example
      C:\\Users\\<name>\\Downloads. Only folders from the allowed list can be
      scanned (usually Downloads, Desktop, Videos, Pictures, Music and a demo
      folder); a drive root or the whole computer never can. For "the biggest
      file on my computer" call this tool once per allowed folder and combine
      the answers yourself. If the path is rejected, the error hint lists the
      allowed folders.
    - min_size_mb: minimum file size in MB (default 100). If the user asks for
      a number of files without giving a size, use 0.
    - limit: how many files to return, 1 to 50 (default 50).
    - offset: how many files to skip, for paging (see PAGING).

    PAGING: Each call returns at most 50 items. If summary.has_more is true
    there are more. When the user asks for "more" or "N more", call again with
    offset equal to the number of items already shown (and limit=N). When the
    user asks for "all" the results, first call with limit=50. If
    summary.has_more is true, do NOT fetch everything yet: warn the user that
    summary.total_found items exist, that getting all of them takes about
    total_found / 50 calls (rounded up) and may be slow, and ask whether to
    continue. Only if the user confirms, call repeatedly with limit=50 and
    offset increased by the number of items returned each time, until
    summary.has_more is false, then present everything together. If
    summary.has_more is false after the first call, simply show everything
    without asking. Each call scans the folder again, so results may shift
    slightly if files change in between.

    RETURNS: {"ok": true, "data": {"summary": {total_found, returned, offset,
    has_more, partial, skipped, note}, "files": [{name, path, size_mb,
    modified}]}, "error": null}. On failure: {"ok": false, "data": null,
    "error": {code, message, hint}} where code is one of INVALID_PATH,
    PATH_NOT_ALLOWED, PERMISSION_DENIED, INVALID_PARAMETER, SCAN_INTERRUPTED.
    If summary.partial is true the scan reached its file or time limit and the
    results are incomplete: tell the user. summary.skipped counts items that
    could not be scanned (links, protected folders, unreadable items).
    """
    return _run(
        LargeFilesParams,
        scan_large_files_service,
        root_path=root_path,
        min_size_mb=min_size_mb,
        limit=limit,
        offset=offset,
    )


@mcp.tool()
def find_duplicate_files(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_DUPLICATES,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Find duplicate files (identical content) inside one folder (read-only).

    WHAT IT DOES: Finds groups of files with exactly the same content, even if
    their names differ. Files are grouped by size first, and a SHA-256 hash is
    computed only for files of the same size, reading them in small chunks.
    Each group has: name, hash, file size in MB, number of copies, all paths
    and the estimated savings (size x (copies - 1)). Groups are sorted by
    savings, largest first. It searches duplicate FILES, not duplicate
    folders. Nothing is ever changed, moved or deleted.

    WHEN TO USE: The user asks whether they have duplicates, copies or
    identical files, or how much space duplicates waste.

    WHEN NOT TO USE: Not for simply large files (use scan_large_files), not
    for folder sizes (use analyze_folders), and not for a broad question such
    as "what can I delete?" (use generate_cleanup_report). Answer only what
    was asked: return only duplicates. Never claim that a copy is unnecessary;
    which copy to keep is the user's decision.

    PARAMETERS:
    - root_path: full absolute Windows path of an allowed folder, for example
      C:\\Users\\<name>\\Downloads. The whole computer or a drive root can
      never be scanned. If the path is rejected, the error hint lists the
      allowed folders.
    - min_size_mb: ignore files smaller than this many MB (default 1). Empty
      files are always ignored.
    - limit: how many groups to return, 1 to 50 (default 50).
    - offset: how many groups to skip, for paging (see PAGING).

    PAGING: Each call returns at most 50 groups. If summary.has_more is true
    there are more. When the user asks for "more" or "N more", call again with
    offset equal to the number of groups already shown (and limit=N). When the
    user asks for "all" the results, first call with limit=50. If
    summary.has_more is true, do NOT fetch everything yet: warn the user that
    summary.total_found groups exist, that getting all of them takes about
    total_found / 50 calls (rounded up) and may be slow, and ask whether to
    continue. Only if the user confirms, call repeatedly with limit=50 and
    offset increased by the number of groups returned each time, until
    summary.has_more is false, then present everything together. If
    summary.has_more is false after the first call, simply show everything
    without asking. Each call scans the folder again, so results may shift
    slightly if files change in between.

    RETURNS: {"ok": true, "data": {"summary": {total_found, returned, offset,
    has_more, partial, skipped, note, total_savings_mb}, "groups": [{name,
    hash, size_mb, copies, paths, estimated_savings_mb}]}, "error": null}.
    summary.total_savings_mb covers ALL groups found, not only the returned
    page. On failure: {"ok": false, "data": null, "error": {code, message,
    hint}} with code INVALID_PATH, PATH_NOT_ALLOWED, PERMISSION_DENIED,
    INVALID_PARAMETER or SCAN_INTERRUPTED. If summary.partial is true the scan
    reached its file or time limit and the results are incomplete: tell the
    user. Hashing large files can take a while.
    """
    return _run(
        DuplicateFilesParams,
        find_duplicate_files_service,
        root_path=root_path,
        min_size_mb=min_size_mb,
        limit=limit,
        offset=offset,
    )


@mcp.tool()
def analyze_folders(
    root_path: str,
    min_size_mb: float = config.DEFAULT_MIN_SIZE_MB_FOLDERS,
    limit: int = config.DEFAULT_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Find the large folders inside one folder (read-only).

    WHAT IT DOES: Calculates the total size of every folder under root_path
    (including everything inside it) and returns the large folders, sorted
    from the largest to the smallest. Each folder has: path, total size in MB,
    number of files, number of subfolders (all levels) and an optional note.
    The starting folder itself is not listed. Only folders at or above
    min_size_mb are returned; if no folder reaches it, the 5 largest folders
    are returned and summary.fallback_used is true. If one subfolder holds
    about 90% or more of its parent's size, only the subfolder is shown (not
    the whole chain of parents); if there are other heavy subfolders, the
    parent is shown too. The note may say that almost all of the size is one
    file. Refer to the results as "large folders". Nothing is ever changed,
    moved or deleted.

    WHEN TO USE: The user asks which folders are large or take the most space,
    for example "which folders are large", "folders above 5000 MB" or "the 8
    largest folders".

    WHEN NOT TO USE: Not for individual large files (use scan_large_files),
    not for duplicates (use find_duplicate_files), and not for a broad
    question such as "what should I delete?" (use generate_cleanup_report).
    Answer only what was asked: return only folders.

    PARAMETERS:
    - root_path: full absolute Windows path of an allowed folder, for example
      C:\\Users\\<name>\\Downloads. The whole computer or a drive root can
      never be scanned. If the path is rejected, the error hint lists the
      allowed folders.
    - min_size_mb: minimum folder size in MB (default 500). There is no
      maximum-size parameter. If the user asks for a number of folders without
      giving a size ("the 8 largest folders"), use min_size_mb=0 and set limit
      to that number. If fewer folders match than requested, only the existing
      ones are returned.
    - limit: how many folders to return, 1 to 50 (default 50).
    - offset: how many folders to skip, for paging (see PAGING).

    PAGING: Each call returns at most 50 folders. If summary.has_more is true
    there are more. When the user asks for "more" or "N more", call again with
    offset equal to the number of folders already shown (and limit=N). When
    the user asks for "all" the results, first call with limit=50. If
    summary.has_more is true, do NOT fetch everything yet: warn the user that
    summary.total_found folders exist, that getting all of them takes about
    total_found / 50 calls (rounded up) and may be slow, and ask whether to
    continue. Only if the user confirms, call repeatedly with limit=50 and
    offset increased by the number of folders returned each time, until
    summary.has_more is false, then present everything together. If
    summary.has_more is false after the first call, simply show everything
    without asking. Each call scans the folder again, so results may shift
    slightly if files change in between.

    RETURNS: {"ok": true, "data": {"summary": {total_found, returned, offset,
    has_more, partial, skipped, note, fallback_used}, "folders": [{path,
    size_mb, file_count, subfolder_count, note}]}, "error": null}. On failure:
    {"ok": false, "data": null, "error": {code, message, hint}} with code
    INVALID_PATH, PATH_NOT_ALLOWED, PERMISSION_DENIED, INVALID_PARAMETER or
    SCAN_INTERRUPTED. If summary.partial is true the scan reached its file or
    time limit and the results are incomplete: tell the user. If
    summary.fallback_used is true, tell the user that no folder reached the
    size threshold and these are simply the largest ones.
    """
    return _run(
        FolderParams,
        analyze_folders_service,
        root_path=root_path,
        min_size_mb=min_size_mb,
        limit=limit,
        offset=offset,
    )


@mcp.tool()
def generate_cleanup_report(root_path: str) -> dict[str, Any]:
    """Create a cleanup report for one folder (read-only).

    WHAT IT DOES: Runs the large files, duplicate files and large folders
    scans by itself (it does not rely on earlier calls) and combines them into
    one report with at most 10 items per section. The report keeps these parts
    strictly separate: findings (large files, duplicate groups, large
    folders), estimates (potential savings from duplicates, with the basis of
    the calculation), suggestions (extra copies of duplicate files, each with a
    reason and estimated savings), warnings (skipped items, partial results)
    and a disclaimer. Nothing is ever changed, moved or deleted.

    WHEN TO USE: ONLY for broad questions about a folder, for example "my
    Downloads folder is full, what should I delete?", "what is taking up space
    in this folder?" or "what can I clean up?". Use it on that folder only.

    WHEN NOT TO USE: Not for specific questions. For "the biggest file" use
    scan_large_files, for "do I have duplicates" use find_duplicate_files, for
    "which folders are large" use analyze_folders. This tool is slower because
    it runs three scans.

    HOW TO PRESENT THE RESULT: Keep findings, estimates and suggestions
    clearly separate. Suggestions are only for the user to review: never state
    that a file is unnecessary or that it should be deleted, and remind the
    user that the decision is theirs (see the disclaimer).

    PARAMETERS:
    - root_path: full absolute Windows path of an allowed folder, for example
      C:\\Users\\<name>\\Downloads. The whole computer or a drive root can
      never be scanned. If the path is rejected, the error hint lists the
      allowed folders. This is the only parameter.

    RETURNS: {"ok": true, "data": {"findings": {large_files,
    duplicate_groups, large_folders}, "estimates": {potential_savings_mb,
    basis}, "suggestions": [{path, reason, estimated_savings_mb}], "warnings":
    [...], "disclaimer": "..."}, "error": null}. On failure: {"ok": false,
    "data": null, "error": {code, message, hint}} with code INVALID_PATH,
    PATH_NOT_ALLOWED, PERMISSION_DENIED, INVALID_PARAMETER or
    SCAN_INTERRUPTED. Mention any warnings to the user, especially partial
    results.
    """
    return _run(
        ReportParams,
        generate_cleanup_report_service,
        root_path=root_path,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")