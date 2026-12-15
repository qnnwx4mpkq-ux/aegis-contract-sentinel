"""Spec loading helpers.

Supports JSON out of the box (standard library only). If PyYAML is installed,
YAML specs are supported too; otherwise a clear error is raised.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_spec(path: str | Path) -> dict[str, Any]:
    """Load an OpenAPI spec from a JSON or YAML file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"spec file not found: {p}")
    text = p.read_text(encoding="utf-8")
    suffix = p.suffix.lower()
    if suffix == ".json":
        data = json.loads(text)
    elif suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on env
            raise RuntimeError(
                "YAML support requires PyYAML (pip install pyyaml). "
                "Alternatively, convert the spec to JSON."
            ) from exc
        data = yaml.safe_load(text)
    else:
        # Fall back to auto-detection so stdin-like/plain files still work.
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise ValueError(
                f"unsupported spec format for {p.name}; use .json or .yaml"
            )
    if not isinstance(data, dict):
        raise ValueError(f"spec root must be a mapping/object: {p}")
    return data
