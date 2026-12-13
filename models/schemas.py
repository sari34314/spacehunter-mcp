"""Response models, error codes and input validation for SpaceHunter."""

from enum import Enum
from typing import Annotated, Any, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

import config

# ---------- Error codes and response envelope ----------


class ErrorCode(str, Enum):
    INVALID_PATH = "INVALID_PATH"
    PATH_NOT_ALLOWED = "PATH_NOT_ALLOWED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INVALID_PARAMETER = "INVALID_PARAMETER"
    SCAN_INTERRUPTED = "SCAN_INTERRUPTED"


class ErrorInfo(BaseModel):
    code: ErrorCode
    message: str
    hint: str


class ToolResponse(BaseModel):
    """Envelope returned by every tool."""

    ok: bool
    data: Optional[dict[str, Any]] = None
    error: Optional[ErrorInfo] = None


def success_response(data: BaseModel) -> dict[str, Any]:
    """Build {"ok": true, "data": {...}, "error": null}."""
    response = ToolResponse(ok=True, data=data.model_dump(mode="json"))
    return response.model_dump(mode="json")


def error_response(code: ErrorCode, message: str, hint: str) -> dict[str, Any]:
    """Build {"ok": false, "data": null, "error": {...}}."""
    response = ToolResponse(
        ok=False,
        error=ErrorInfo(code=code, message=message, hint=hint),
    )
    return response.model_dump(mode="json")


def validation_error_response(exc: ValidationError) -> dict[str, Any]:
    """Convert a Pydantic validation error into an INVALID_PARAMETER response."""
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"]) or "input"
    return error_response(
        ErrorCode.INVALID_PARAMETER,
        f"Invalid value for '{field}': {first['msg']}",
        "Check the parameter types and allowed ranges in the tool description.",
    )


# ---------- Input parameters (validation) ----------

RootPath = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ListParams(BaseModel):
    """Common parameters of the three list tools."""

    model_config = ConfigDict(extra="forbid")

    root_path: RootPath
    min_size_mb: float = Field(default=0, ge=0, allow_inf_nan=False)
    limit: int = Field(
        default=config.DEFAULT_LIMIT, ge=1, le=config.MAX_RESULTS_PER_CALL
    )
    offset: int = Field(default=0, ge=0)


class LargeFilesParams(ListParams):
    min_size_mb: float = Field(
        default=config.DEFAULT_MIN_SIZE_MB_LARGE_FILES, ge=0, allow_inf_nan=False
    )


class DuplicateFilesParams(ListParams):
    min_size_mb: float = Field(
        default=config.DEFAULT_MIN_SIZE_MB_DUPLICATES, ge=0, allow_inf_nan=False
    )


class FolderParams(ListParams):
    min_size_mb: float = Field(
        default=config.DEFAULT_MIN_SIZE_MB_FOLDERS, ge=0, allow_inf_nan=False
    )


class ReportParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_path: RootPath


# ---------- Result items ----------


class FileItem(BaseModel):
    name: str
    path: str
    size_mb: float
    modified: str  # ISO date, for example "2026-12-06"


class DuplicateGroup(BaseModel):
    name: str
    hash: str
    size_mb: float
    copies: int
    paths: list[str]
    estimated_savings_mb: float  # size x (copies - 1)


class FolderItem(BaseModel):
    path: str
    size_mb: float
    file_count: int  # all levels
    subfolder_count: int  # all levels
    note: Optional[str] = None


# ---------- Summaries ----------


class ListSummary(BaseModel):
    total_found: int
    returned: int
    offset: int
    has_more: bool
    partial: bool
    skipped: int
    note: Optional[str] = None  # explains partial results


class DuplicatesSummary(ListSummary):
    total_savings_mb: float


class FoldersSummary(ListSummary):
    fallback_used: bool


# ---------- Data returned by each list tool ----------


class LargeFilesData(BaseModel):
    summary: ListSummary
    files: list[FileItem]


class DuplicatesData(BaseModel):
    summary: DuplicatesSummary
    groups: list[DuplicateGroup]


class FoldersData(BaseModel):
    summary: FoldersSummary
    folders: list[FolderItem]


# ---------- Cleanup report ----------


class Suggestion(BaseModel):
    path: str
    reason: str
    estimated_savings_mb: float


class ReportFindings(BaseModel):
    large_files: list[FileItem]
    duplicate_groups: list[DuplicateGroup]
    large_folders: list[FolderItem]


class ReportEstimates(BaseModel):
    potential_savings_mb: float
    basis: str  # how the estimate was calculated


class CleanupReportData(BaseModel):
    findings: ReportFindings
    estimates: ReportEstimates
    suggestions: list[Suggestion]
    warnings: list[str]
    disclaimer: str