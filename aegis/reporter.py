"""Output formatters for a DiffReport."""

from __future__ import annotations

import json

from .models import DiffReport

_ICON = {"error": "x", "warning": "!", "info": "i"}


def render_text(report: DiffReport) -> str:
    """Human-friendly plain text report."""
    counts = report.counts()
    lines = [
        "Aegis API Contract Report",
        "=" * 46,
        (
            f"{counts['error']} breaking / {counts['warning']} warning / "
            f"{counts['info']} info  ({len(report.changes)} total)"
        ),
        "",
    ]
    if not report.changes:
        lines.append("No contract differences detected.")
        return "\n".join(lines)

    for change in report.sorted_changes():
        lines.append(f"[{_ICON.get(change.severity, '?')}] {change.code}  {change.location}")
        lines.append(f"      {change.message}")
        if change.detail:
            lines.append(f"      -> {change.detail}")
    return "\n".join(lines)


def render_json(report: DiffReport) -> str:
    """Machine-readable JSON report for CI ingestion."""
    payload = {
        "summary": {
            "total": len(report.changes),
            "counts": report.counts(),
            "has_breaking_changes": report.has_breaking_changes,
        },
        "changes": [c.as_dict() for c in report.sorted_changes()],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def render_markdown(report: DiffReport) -> str:
    """Markdown report suitable for PR comments or CI artifacts."""
    counts = report.counts()
    lines = [
        "## Aegis API Contract Report",
        "",
        f"- Breaking: **{counts['error']}**",
        f"- Warnings: {counts['warning']}",
        f"- Info: {counts['info']}",
        "",
    ]
    if not report.changes:
        lines.append("No contract differences detected.")
        return "\n".join(lines)

    lines += ["| Severity | Code | Location | Message |", "|---|---|---|---|"]
    for change in report.sorted_changes():
        msg = change.message.replace("|", "\\|")
        lines.append(
            f"| {change.severity} | `{change.code}` | `{change.location}` | {msg} |"
        )
    return "\n".join(lines)


RENDERERS = {
    "text": render_text,
    "json": render_json,
    "markdown": render_markdown,
}
