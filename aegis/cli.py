"""Command-line interface for Aegis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .detector import compare
from .loader import load_spec
from .reporter import RENDERERS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aegis",
        description=(
            "Aegis - API Contract Drift Sentinel. "
            "Detect breaking changes between two OpenAPI specs."
        ),
    )
    parser.add_argument("--version", action="version", version=f"aegis {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    diff = sub.add_parser("diff", help="compare a baseline and a candidate spec")
    diff.add_argument("baseline", help="path to the published/baseline OpenAPI spec")
    diff.add_argument("candidate", help="path to the proposed/new OpenAPI spec")
    diff.add_argument(
        "-f",
        "--format",
        choices=sorted(RENDERERS),
        default="text",
        help="output format (default: text)",
    )
    diff.add_argument("-o", "--output", help="write report to a file instead of stdout")
    diff.add_argument(
        "--fail-on-breaking",
        action="store_true",
        help="exit with status 1 if any breaking change is found (CI gate)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "diff":
        return _run_diff(args)
    parser.error("unknown command")
    return 2  # pragma: no cover


def _run_diff(args: argparse.Namespace) -> int:
    try:
        baseline = load_spec(args.baseline)
        candidate = load_spec(args.candidate)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"aegis: error: {exc}", file=sys.stderr)
        return 2

    report = compare(baseline, candidate)
    output = RENDERERS[args.format](report)

    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
        print(
            f"aegis: wrote {args.format} report to {args.output}",
            file=sys.stderr,
        )
    else:
        print(output)

    if args.fail_on_breaking and report.has_breaking_changes:
        return 1
    return 0
