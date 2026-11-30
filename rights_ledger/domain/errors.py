"""Domain-level errors shared by the web and CLI entry points."""

from __future__ import annotations


class DomainError(ValueError):
    """Input is incomplete, inconsistent, or outside the product rules."""

    def __init__(self, message: str, code: str = "invalid") -> None:
        super().__init__(message)
        self.code = code


class NotFound(DomainError):
    """A business object was requested but does not exist."""

    def __init__(self, message: str = "对象不存在") -> None:
        super().__init__(message, code="not_found")


class RevisionConflict(DomainError):
    """The page was based on an older revision than the server has."""

    def __init__(self, message: str, current_revision: int) -> None:
        super().__init__(message, code="revision_conflict")
        self.current_revision = current_revision


__all__ = ["DomainError", "NotFound", "RevisionConflict"]
