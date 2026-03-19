# LLM Coding Evaluation Infrastructure

Production-oriented evaluation infrastructure for benchmarking LLM code generation across HumanEval-style function synthesis, MBPP-style task suites, and SWE-bench-inspired execution workflows.

## Architecture

```text
+-------------------+      +---------------------+      +----------------------+
| Benchmark Dataset | ---> | Generation Service  | ---> | Execution Workers    |
| JSON / JSONL      |      | OpenAI / local LLMs |      | Docker sandbox       |
+-------------------+      +---------------------+      +----------------------+
          |                           |                             |
          v                           v                             v
+-------------------+      +---------------------+      +----------------------+
| Dataset Filters   |      | Result Cache        |      | Test Harness         |
| Sampling / Tags   |      | Retry / batching    |      | Error classification |
+-------------------+      +---------------------+      +----------------------+
                                                                  |
                                                                  v
                                                   +----------------------------+
                                                   | Result DB + Experiment Log |
                                                   | SQLite/Postgres compatible |
                                                   +----------------------------+
                                                                  |
                                                                  v
                                                   +----------------------------+
                                                   | Metrics + Leaderboard      |
                                                   | pass@k / runtime / errors  |
                                                   +----------------------------+
```

## Project Structure

```text
llm-coding-eval/
  docker/
    Dockerfile.python-numpy
  datasets/
    real/
    samples/
      humaneval_style.jsonl
  docs/
    architecture.md
  scripts/
    run_sample_eval.py
  src/llm_eval/
    dataset/
    generation/
    harness/
    leaderboard/
    metrics/
    runner/
    sandbox/
    storage/
    utils/
  tests/
```

## Modules

- `benchmarks`: benchmark registry and prompt plugins for HumanEval, MBPP, EvalPlus, and SWE-bench-style tasks.
- `dataset`: task schema, JSON/JSONL loaders, filters, deterministic sampling.
- `generation`: pluggable model adapters for OpenAI-style APIs and local models.
- `sandbox`: Docker-first isolated execution with resource limits and timeouts.
- `harness`: assembles generated code plus tests and classifies execution outcomes.
- `metrics`: pass@k and aggregate benchmark metrics.
- `runner`: end-to-end evaluation pipeline with parallelism, retries, and caching.
- `storage`: result persistence and experiment tracking.
- `leaderboard`: model comparison queries and markdown output for `model | pass@1 | pass@5 | runtime | error_rate`.

## Quick Start

```bash
cd /Users/hedyliang/Desktop/llm-coding-eval
python3 scripts/run_sample_eval.py
```

The sample script uses a deterministic local generator so the flow runs without external credentials.

## CLI

Run a local smoke benchmark:

```bash
PYTHONPATH=src python3 -m llm_eval.cli run \
  --benchmark humaneval \
  --dataset-name sample_humaneval \
  --provider local \
  --model echo-local \
  --num-samples 2 \
  --no-docker
```

Run against OpenAI-compatible APIs:

```bash
export OPENAI_API_KEY=...
PYTHONPATH=src python3 -m llm_eval.cli run \
  --benchmark humaneval \
  --dataset-name sample_humaneval \
  --provider openai \
  --model gpt-4.1-mini \
  --num-samples 1
```

Run a batch comparison across multiple models:

```json
[
  {"model_id": "gpt-4.1-mini", "provider": "openai", "model_name": "gpt-4.1-mini"},
  {"model_id": "local-echo", "provider": "local", "model_name": "echo-local"}
]
```

```bash
PYTHONPATH=src python3 -m llm_eval.cli run-matrix \
  --benchmark humaneval \
  --dataset-name sample_humaneval \
  --dataset datasets/samples/humaneval_style.jsonl \
  --models-config models.json \
  --num-samples 1 \
  --no-docker
```

Notes:

- Use temporary shell variables or a project-local `.env`; do not append provider settings to `~/.zshrc`.
- `swebench` now has a minimal repository harness. Model outputs can be either JSON of the form `{"files": {"relative/path.py": "updated file contents"}}` or a unified diff patch.
- `swebench` tasks can now be prepared from official-style exported records if you provide `--input` and a local `--snapshot-root`. The preparer maps fields such as `instance_id`, `repo`, `base_commit`, `patch`, and `test_patch` into the internal repo task format.

Run against a vLLM endpoint:

```bash
PYTHONPATH=src python3 -m llm_eval.cli run \
  --benchmark humaneval \
  --dataset-name sample_humaneval_vllm \
  --provider vllm \
  --base-url http://localhost:8000/v1 \
  --model Qwen/Qwen2.5-Coder-7B-Instruct \
  --num-samples 1
```

Custom benchmark datasets remain supported:

```bash
PYTHONPATH=src python3 -m llm_eval.cli run \
  --benchmark mbpp \
  --dataset path/to/mbpp.jsonl \
  --dataset-name mbpp_eval \
  --provider openai \
  --model gpt-4.1-mini
```

Prepare real benchmark datasets:

```bash
PYTHONPATH=src python3 -m llm_eval.cli prepare-dataset \
  --benchmark humaneval \
  --output datasets/real/humaneval.jsonl
```

Prepare official-style SWE-bench exports after you have local repository snapshots:

```bash
PYTHONPATH=src python3 -m llm_eval.cli prepare-dataset \
  --benchmark swebench \
  --input path/to/swebench_export.jsonl \
  --snapshot-root path/to/repo_snapshots \
  --output datasets/real/swebench.jsonl
```

Build the NumPy-enabled runtime image required by `evalplus`:

```bash
docker build -f docker/Dockerfile.python-numpy -t llm-eval-python-numpy:py310 .
```

Run the dashboard:

```bash
PYTHONPATH=src python3 -m llm_eval.cli dashboard --database-path results/eval.sqlite
```
