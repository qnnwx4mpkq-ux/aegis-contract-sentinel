"""Aegis - API Contract Drift Sentinel.

Detect breaking changes in OpenAPI contracts before they reach production.
"""

__version__ = "0.1.0"

from .detector import compare  # noqa: F401
from .models import Change, DiffReport  # noqa: F401

__all__ = ["compare", "Change", "DiffReport", "__version__"]
