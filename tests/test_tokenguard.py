"""Unit tests for tokenguard."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tokenguard.cli import main
from tokenguard.estimator import analyze_files, collect_files, estimate_cost_usd, estimate_tokens


class TokenGuardTests(unittest.TestCase):
    def test_estimate_tokens_empty_and_non_empty(self) -> None:
        empty_count, _ = estimate_tokens("")
        self.assertEqual(empty_count, 0)

        count, method = estimate_tokens("You are a helpful coding assistant.")
        self.assertGreater(count, 0)
        self.assertIn(method, {"tiktoken", "heuristic"})

    def test_estimate_cost_usd(self) -> None:
        cost = estimate_cost_usd(1_000_000, model="gpt-4o")
        self.assertAlmostEqual(cost, 2.50, places=6)

    def test_collect_and_analyze_files_respects_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small = root / "small.md"
            large = root / "large.prompt"
            ignored = root / ".venv" / "ignored.md"
            ignored.parent.mkdir(parents=True)

            small.write_text("Hello world", encoding="utf-8")
            large.write_text(" ".join(["token"] * 120), encoding="utf-8")
            ignored.write_text("Should not be scanned", encoding="utf-8")

            files = collect_files([root])
            self.assertEqual({f.name for f in files}, {"small.md", "large.prompt"})

            reports = analyze_files(files, max_tokens=20, model="gpt-4o-mini")
            by_name = {r.path.name: r for r in reports}
            self.assertFalse(by_name["small.md"].exceeds_budget)
            self.assertTrue(by_name["large.prompt"].exceeds_budget)

    def test_cli_json_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "system.md"
            prompt_file.write_text(" ".join(["context"] * 50), encoding="utf-8")

            code_ok = main(["check", str(prompt_file), "--max-tokens", "500", "--format", "json"])
            self.assertEqual(code_ok, 0)

            code_fail = main(["check", str(prompt_file), "--max-tokens", "5", "--format", "json"])
            self.assertEqual(code_fail, 1)

    def test_cli_missing_path_returns_2(self) -> None:
        code = main(["check", "nonexistent_file_12345.md"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
