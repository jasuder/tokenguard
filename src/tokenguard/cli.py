"""Command-line interface for tokenguard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from tokenguard import __version__
from tokenguard.estimator import (
    DEFAULT_EXTENSIONS,
    MODEL_INPUT_PRICES_PER_1M,
    FileReport,
    analyze_files,
    collect_files,
)


def _load_pyproject_config(cwd: Path) -> dict[str, object]:
    """Load optional [tool.tokenguard] settings from pyproject.toml."""
    pyproject = cwd / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        return {}

    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    tool_section = data.get("tool", {})
    if isinstance(tool_section, dict):
        cfg = tool_section.get("tokenguard", {})
        if isinstance(cfg, dict):
            return cfg
    return {}


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="tokenguard",
        description="Lint LLM prompt files, context docs, and token budgets in CI.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser(
        "check",
        help="Scan files or directories and enforce token budgets.",
    )
    check_parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Files or directories to scan (default: current directory).",
    )
    check_parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Fail if any single file exceeds this token count.",
    )
    check_parser.add_argument(
        "--max-total-tokens",
        type=int,
        default=None,
        help="Fail if the combined token count across all files exceeds this limit.",
    )
    check_parser.add_argument(
        "--model",
        default="gpt-4o",
        choices=sorted(MODEL_INPUT_PRICES_PER_1M.keys()),
        help="Model pricing profile for cost estimation (default: gpt-4o).",
    )
    check_parser.add_argument(
        "--ext",
        action="append",
        default=None,
        help="File extension to include when scanning directories (repeatable, e.g. --ext .md).",
    )
    check_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    return parser


def _format_text(
    reports: list[FileReport],
    total_tokens: int,
    total_cost: float,
    model: str,
    max_total_tokens: int | None,
) -> str:
    if not reports:
        return "No matching files found."

    lines = [f"{'STATUS':<8} {'TOKENS':>8} {'COST (USD)':>12}  FILE"]
    lines.append("-" * 60)
    for r in reports:
        status = "FAIL" if r.exceeds_budget else "OK"
        lines.append(f"{status:<8} {r.tokens:>8} ${r.estimated_cost_usd:>10.6f}  {r.path}")

    lines.append("-" * 60)
    total_status = (
        "FAIL" if (max_total_tokens is not None and total_tokens > max_total_tokens) else "OK"
    )
    lines.append(
        f"TOTAL ({model}, {reports[0].method}): {total_tokens} tokens | "
        f"${total_cost:.6f} per run | status={total_status}"
    )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the tokenguard CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command != "check":
        parser.print_help()
        return 2

    cfg = _load_pyproject_config(Path.cwd())
    max_tokens = args.max_tokens if args.max_tokens is not None else cfg.get("max_tokens")
    max_total = (
        args.max_total_tokens
        if args.max_total_tokens is not None
        else cfg.get("max_total_tokens")
    )
    extensions = tuple(args.ext) if args.ext else tuple(cfg.get("extensions", DEFAULT_EXTENSIONS))

    targets = [Path(p) for p in args.paths]
    missing = [str(p) for p in targets if not p.exists()]
    if missing:
        print(f"Error: path(s) not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    files = collect_files(targets, extensions=extensions)
    reports = analyze_files(
        files,
        max_tokens=int(max_tokens) if max_tokens is not None else None,
        model=args.model,
    )

    total_tokens = sum(r.tokens for r in reports)
    total_cost = sum(r.estimated_cost_usd for r in reports)
    any_file_failed = any(r.exceeds_budget for r in reports)
    total_failed = max_total is not None and total_tokens > int(max_total)
    failed = any_file_failed or total_failed

    if args.format == "json":
        payload = {
            "model": args.model,
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost, 8),
            "passed": not failed,
            "files": [
                {
                    "path": str(r.path),
                    "tokens": r.tokens,
                    "chars": r.chars,
                    "lines": r.lines,
                    "estimated_cost_usd": round(r.estimated_cost_usd, 8),
                    "exceeds_budget": r.exceeds_budget,
                    "method": r.method,
                }
                for r in reports
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(_format_text(reports, total_tokens, total_cost, args.model, max_total))

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
