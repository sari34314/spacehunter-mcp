"""Cleanup report: combines the three scans into one report.

Findings (what was found), estimates (what could be saved) and suggestions
(what the user may consider) are kept strictly separate. The system never
decides that a file is unnecessary.
"""

import config
from models.schemas import CleanupReportData, ReportEstimates, ReportFindings
from services.duplicate_finder import find_duplicate_files
from services.file_scanner import scan_large_files
from services.folder_analyzer import analyze_folders
from services.report_generator.suggestions import build_suggestions, build_warnings

DISCLAIMER = (
    "This report is based on a read-only scan. SpaceHunter does not decide that "
    "any file is unnecessary and never deletes, moves or changes anything. "
    "Estimates are approximate, files may change between scans, and the "
    "suggestions are for you to review and decide on."
)


def generate_cleanup_report(root_path: str) -> CleanupReportData:
    """Run the three scans on root_path and build one cleanup report."""
    limit = config.REPORT_ITEMS_PER_SECTION
    large_files = scan_large_files(root_path, limit=limit)
    duplicates = find_duplicate_files(root_path, limit=limit)
    folders = analyze_folders(root_path, limit=limit)

    warnings = (
        build_warnings("Large files", large_files.summary)
        + build_warnings("Duplicate files", duplicates.summary)
        + build_warnings("Large folders", folders.summary)
    )
    basis = (
        "Sum of (file size x (copies - 1)) over all "
        f"{duplicates.summary.total_found} groups of identical files found: the "
        "space freed if only one copy of each group were kept. Large files and "
        "large folders are not counted, because only you know whether they "
        "are needed."
    )
    return CleanupReportData(
        findings=ReportFindings(
            large_files=large_files.files,
            duplicate_groups=duplicates.groups,
            large_folders=folders.folders,
        ),
        estimates=ReportEstimates(
            potential_savings_mb=duplicates.summary.total_savings_mb,
            basis=basis,
        ),
        suggestions=build_suggestions(duplicates.groups),
        warnings=warnings,
        disclaimer=DISCLAIMER,
    )