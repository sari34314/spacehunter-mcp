"""Report helpers: warnings about the scans and suggestions for the user."""

import config
from models.schemas import DuplicateGroup, ListSummary, Suggestion


def build_warnings(label: str, summary: ListSummary) -> list[str]:
    warnings = []
    if summary.partial:
        warnings.append(f"{label}: partial result. {summary.note}")
    if summary.skipped:
        warnings.append(
            f"{label}: {summary.skipped} items were skipped (links, protected, "
            "unreadable or changed during the scan)."
        )
    if summary.has_more:
        warnings.append(
            f"{label}: showing {summary.returned} of {summary.total_found} found."
        )
    return warnings


def build_suggestions(groups: list[DuplicateGroup]) -> list[Suggestion]:
    """Suggest the extra copies of each duplicate group (the first copy is kept)."""
    suggestions: list[Suggestion] = []
    for group in groups:
        keep = group.paths[0]
        for path in group.paths[1:]:
            suggestions.append(
                Suggestion(
                    path=path,
                    reason=(
                        f"Identical content to {keep} ({group.copies} identical "
                        "copies in total). Keeping one copy is enough; "
                        "you decide which one."
                    ),
                    estimated_savings_mb=group.size_mb,
                )
            )
            if len(suggestions) >= config.REPORT_ITEMS_PER_SECTION:
                return suggestions
    return suggestions