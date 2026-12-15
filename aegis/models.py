"""Core data structures for Aegis.

A ``Change`` is a single observed difference between two API contracts.
A ``DiffReport`` aggregates all changes and exposes convenient queries used by
both the reporters and the CLI exit-code logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

# Severity levels, ordered from most to least severe.
SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"

_SEVERITY_ORDER = {SEVERITY_ERROR: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}


@dataclass(frozen=True)
class Change:
    """A single difference found between a baseline and a candidate spec."""

    code: str
    severity: str
    location: str
    message: str
    detail: str = ""

    def __post_init__(self) -> None:
        if self.severity not in _SEVERITY_ORDER:
            raise ValueError(
                f"unknown severity {self.severity!r}; "
                f"expected one of {sorted(_SEVERITY_ORDER)}"
            )

    @property
    def is_breaking(self) -> bool:
        return self.severity == SEVERITY_ERROR

    def as_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "location": self.location,
            "message": self.message,
            "detail": self.detail,
        }


@dataclass
class DiffReport:
    """Aggregated result of comparing two API contracts."""

    changes: list[Change] = field(default_factory=list)

    def add(self, change: Change) -> None:
        self.changes.append(change)

    def extend(self, changes: Iterable[Change]) -> None:
        self.changes.extend(changes)

    @property
    def breaking(self) -> list[Change]:
        return [c for c in self.changes if c.is_breaking]

    @property
    def has_breaking_changes(self) -> bool:
        return any(c.is_breaking for c in self.changes)

    def sorted_changes(self) -> list[Change]:
        """Return changes ordered by severity, then location, then code."""
        return sorted(
            self.changes,
            key=lambda c: (_SEVERITY_ORDER[c.severity], c.location, c.code),
        )

    def counts(self) -> dict[str, int]:
        return {
            severity: sum(1 for c in self.changes if c.severity == severity)
            for severity in _SEVERITY_ORDER
        }
