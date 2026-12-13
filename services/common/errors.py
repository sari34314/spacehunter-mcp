"""Error type raised by all services."""

from models.schemas import ErrorCode


class ScanError(Exception):
    """Raised by services; the server turns it into an error response."""

    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
