"""Token estimation, cost calculation, and file scanning utilities."""

from __future__ import annotations

import fnmatch
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

# Approximate input token prices (USD per 1M input tokens) for common models.
MODEL_INPUT_PRICES_PER_1M: dict[str, float] = {
    "gpt-4o": 2.50,
    "gpt-4o-mini": 0.15,
    "o3-mini": 1.10,
    "claude-3-7-sonnet": 3.00,
    "claude-3-5-haiku": 0.80,
    "gemini-2.5-pro": 1.25,
    "gemini-2.5-flash": 0.15,
}

DEFAULT_EXTENSIONS: tuple[str, ...] = (".md", ".txt", ".prompt", ".jinja", ".j2", ".yaml", ".yml")
DEFAULT_IGNORES: tuple[str, ...] = (
    ".git/*",
    ".venv/*",
    "venv/*",
    "node_modules/*",
    "__pycache__/*",
    "dist/*",
    "build/*",
)

_TOKEN_SPLIT_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


@dataclass(frozen=True)
class FileReport:
    """Token and cost report for a single scanned file."""

    path: Path
    tokens: int
    chars: int
    lines: int
    estimated_cost_usd: float
    exceeds_budget: bool
    method: str


def estimate_tokens(text: str, model: str = "gpt-4o") -> tuple[int, str]:
    """Estimate token count for *text*, using tiktoken when available.

    Returns ``(token_count, method_name)``.
    """
    if not text:
        return 0, "exact"

    try:
        import tiktoken  # type: ignore[import-not-found]

        try:
            encoding = tiktoken.encoding_for_model(model)
        except KeyError:
            encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text)), "tiktoken"
    except ImportError:
        pass

    # Calibrated fallback: subword tokenizers average ~1.3 tokens per regex word/symbol
    # and ~4 chars per token; blending both handles code and prose reliably.
    chunks = _TOKEN_SPLIT_RE.findall(text)
    chunk_estimate = math.ceil(len(chunks) * 1.25)
    char_estimate = math.ceil(len(text) / 4.0)
    return max(1, round((chunk_estimate + char_estimate) / 2)), "heuristic"


def estimate_cost_usd(tokens: int, model: str) -> float:
    """Estimate input cost in USD for *tokens* on *model*."""
    price_per_1m = MODEL_INPUT_PRICES_PER_1M.get(model, 2.50)
    return (tokens / 1_000_000) * price_per_1m


def _is_ignored(rel_path: str, ignore_patterns: Iterable[str]) -> bool:
    normalized = rel_path.replace("\\", "/")
    parts = normalized.split("/")
    for pattern in ignore_patterns:
        if fnmatch.fnmatch(normalized, pattern) or any(
            fnmatch.fnmatch(part, pattern.rstrip("/*")) for part in parts[:-1]
        ):
            return True
    return False


def collect_files(
    targets: Iterable[Path],
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS,
    ignore_patterns: tuple[str, ...] = DEFAULT_IGNORES,
) -> list[Path]:
    """Collect matching files from *targets* (files or directories)."""
    found: list[Path] = []
    seen: set[Path] = set()

    for target in targets:
        if target.is_file():
            resolved = target.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(target)
        elif target.is_dir():
            for path in sorted(target.rglob("*")):
                if not path.is_file():
                    continue
                if extensions and path.suffix.lower() not in extensions:
                    continue
                rel = str(path.relative_to(target))
                if _is_ignored(rel, ignore_patterns):
                    continue
                resolved = path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(path)

    return found


def analyze_files(
    paths: Iterable[Path],
    max_tokens: int | None = None,
    model: str = "gpt-4o",
) -> list[FileReport]:
    """Analyze each file in *paths* and return a list of :class:`FileReport`."""
    reports: list[FileReport] = []
    for path in paths:
        text = path.read_text(encoding="utf-8", errors="replace")
        tokens, method = estimate_tokens(text, model=model)
        cost = estimate_cost_usd(tokens, model=model)
        exceeds = max_tokens is not None and tokens > max_tokens
        reports.append(
            FileReport(
                path=path,
                tokens=tokens,
                chars=len(text),
                lines=text.count("\n") + (1 if text else 0),
                estimated_cost_usd=cost,
                exceeds_budget=exceeds,
                method=method,
            )
        )
    return reports
