# tokenguard

A lightweight, zero-dependency Python CLI linter for LLM prompt files, context documents, and token budgets.

`tokenguard` helps teams catch bloated system prompts, skill files, and context docs in CI before they silently inflate API costs or overflow model context windows.

## Features

- **Zero required dependencies:** Works out of the box on Python 3.10+ (uses `tiktoken` automatically if installed, or a calibrated built-in estimator).
- **Per-file & total token budgets:** Enforce `--max-tokens` and `--max-total-tokens` with CI-friendly exit codes (`0` pass, `1` budget exceeded).
- **Cost estimation:** Estimates per-run input cost across models (`gpt-4o`, `gpt-4o-mini`, `o3-mini`, `claude-3-7-sonnet`, `gemini-2.5-pro`, `gemini-2.5-flash`).
- **JSON & text output:** Human-readable tables locally or structured JSON for CI pipelines.
- **Zero-config `pyproject.toml` support:** Configure defaults under `[tool.tokenguard]`.

## Installation

```bash
pip install -e .
# Optional: install tiktoken for exact OpenAI BPE token counts
pip install -e ".[tiktoken]"
```

## Usage

Check all prompt/markdown/YAML files in the current directory:

```bash
tokenguard check . --max-tokens 2000 --max-total-tokens 10000 --model gpt-4o
```

Output structured JSON:

```bash
tokenguard check prompts/ --max-tokens 1500 --format json
```

### Configuration (`pyproject.toml`)

```toml
[tool.tokenguard]
max_tokens = 2000
max_total_tokens = 10000
extensions = [".md", ".prompt", ".txt"]
```

### GitHub Actions Example

```yaml
- name: Lint LLM context budgets
  run: |
    pip install .
    tokenguard check prompts/ --max-tokens 2000 --max-total-tokens 8000
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
